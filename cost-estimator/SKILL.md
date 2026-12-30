---
name: cost-estimator
description: "Use when the user asks for retrospective Claude Code cost or active-time analysis over a date range, including spend, top sessions, cache discipline, subscription leverage, waiting, or slash commands such as /wrap. Reports transcript costs and measured active time."
---

# cost-estimator (retrospective)

Analyze local transcripts for spend and measured active time across a date range. `/cost` covers only the current session; `ccusage` lacks per-machine grouping and waste flags.

## When to invoke

Use for retrospective Claude Code cost or active time, including top sessions, cache discipline, subscription leverage, time spent waiting or on slash commands such as /wrap.

Examples: "what did I spend last month", "/cost estimate April", "audit my Claude usage", "where did my budget go", "show me my top sessions", "break down my spending". For "how much will THIS cost" before a run, say prediction isn't built yet.

## Inputs to gather from the user

Ask only when unclear:

1. **Date range:** a YYYY-MM month ("April 2026", "2026-04", "last month") or YYYY-MM-DD start/end pair. Resolve relative dates before running the script.
2. **Project roots:** default `~/.claude/projects` on this host. For multiple machines consult AGENTS.md before guessing and ask whether to include other roots (typically network-mounted `~/.claude/projects`). With no positional roots, analyze-month.py reads `AGENTS_COST_ROOTS` (`"label1:path1,label2:path2"`); CLI arguments win.
3. **Actually paid (optional):** for proration ask what the user paid that period (Max plan tier + extra usage). Otherwise report raw API-equivalent value only.

## Steps

1. Pass `--month YYYY-MM` for a whole month or `--start YYYY-MM-DD --end YYYY-MM-DD` for an arbitrary range (inclusive end).
2. Run the analyzer:

   Whole month:

   ```bash
   python3 <skill-root>/scripts/analyze-month.py \
       <root-1> [<root-2> ...] \
       --month <YYYY-MM> \
       --label <name-1> [--label <name-2> ...]
   ```

   Date range (inclusive end):

   ```bash
   python3 <skill-root>/scripts/analyze-month.py \
       <root-1> [<root-2> ...] \
       --start <YYYY-MM-DD> --end <YYYY-MM-DD> \
       --label <name-1> [--label <name-2> ...]
   ```

   Outputs: `sessions.csv` (parent active time and separate subagent time), `daily.csv`, `commands.csv` (measured turns by slash command such as `/wrap`) and a brief stderr summary. CSVs go to `~/.agents/cost-estimator/reports/` outside the skill to survive reinstalls (override: `AGENTS_COST_REPORTS_DIR`). Check both guardrails:

   - **"UNPRICED MODELS"**: `pricing.py` prices unrecognized model ids at $0.00, omitting the listed tokens' cost. Add the family to `model_family()` before trusting totals.
   - **"COVERAGE vs /stats"**: surviving transcripts undercount cache-cleared days (old 30-day retention).

   If either warns, label the dollar total a **floor** in step 4 and run `stats_cache.py` in step 8 for daily coverage.
3. Run the deeper summary:

   ```bash
   python3 <skill-root>/scripts/summarize.py [--paid <usd>] [--command /wrap]
   ```

   Pass `--paid` only for a supplied actual payment and `--command` for a single requested slash command. Output: parent active time, separate subagent time, slash-command totals and detail, subagent-vs-parent cost reconciliation, top tool calls, first-turn input bloat, top-N sessions, daily totals and, with `--paid`, leverage and prorated columns.
4. **Write a markdown report** following `REPORT_TEMPLATE.md`. Include every cost-report section: headline, coverage/confidence, leverage, top sessions, top tool calls, first-turn bloat, daily totals, things-to-avoid walkthrough and methodology. Use summarize.py stdout except for coverage, which comes from analyze-month.py's "UNPRICED MODELS" and "COVERAGE vs /stats". Label raw vs prorated explicitly and mark the total a floor on either warning. For time-only questions lead with active time and requested slash-command detail; keep only relevant cost sections.
5. **Plot top spike sessions on demand.** When the user wants to investigate a flagged top-N session, render its per-turn trajectory:

   ```bash
   python3 <skill-root>/scripts/plot-session.py <session-id-prefix> --open
   ```

   `~/.agents/cost-estimator/reports/session-<prefix>.html` shows per-turn bars, cumulative line and hover tooltips. Use `--inline-js` for offline viewing and `--x time` for wall-clock rather than turn number (long idle gaps). Only parent JSONL is plotted; subagent cost appears in the caption.
6. **Plot aggregate trend** after analyze-month.py creates the CSV:

   ```bash
   python3 <skill-root>/scripts/plot-trend.py \
       (--month YYYY-MM | --start YYYY-MM-DD --end YYYY-MM-DD) \
       [--bucket {day,week,month}] [--inline-js] [--open]
   ```

   `~/.agents/cost-estimator/reports/trend-<range>.html` stacks machine costs per bucket with a cumulative right-axis line. Defaults: <=14d->day, <=90d->week, >90d->month. Override with `--bucket`.
7. **Compare two windows** for "is my spend trending up/down?" or "how does this week compare to last?":

   ```bash
   python3 <skill-root>/scripts/plot-compare.py \
       (--month YYYY-MM | --start YYYY-MM-DD --end YYYY-MM-DD | --last <Nh|Nd>) \
       [--bucket {day,week,month}] [--inline-js] [--open]
   ```

   `~/.agents/cost-estimator/reports/compare-<range>.html` pairs bars with the immediately preceding equal-length window by relative wall-clock bucket (Day/Week/Month N), not calendar dates.
8. **Reconcile against /stats** on a coverage warning or "why doesn't this match /stats?":

   ```bash
   python3 <skill-root>/scripts/stats_cache.py \
       <root-1> [<root-2> ...] \
       (--month YYYY-MM | --start YYYY-MM-DD --end YYYY-MM-DD) \
       [--label <name-1> ...] [--threshold 0.90]
   ```

   Same roots as analyze-month.py (`AGENTS_COST_ROOTS` or positional); `stats-cache.json` sits beside each projects root. Per machine: `modelUsage` inventory, daily `/stats`-vs-transcript table (match / partial / cleared) and coverage %. Both sides use raw, non-deduped tokens, compared within a tolerance; exact agreement was observed on intact days in the original validation (~100% for intact ranges). For `cleared` days only `/stats` `dailyModelTokens` survives. Explain the gap; don't adjust dollars.
9. **Probe cache TTL** for 1h vs 5m questions or high cache-write costs:

   ```bash
   python3 <skill-root>/scripts/cache_ttl.py <root-1> [<root-2> ...]
   ```

   Check `ephemeral_5m` vs `ephemeral_1h` write tokens and the inter-turn-gap table. High "miss%" in 5-60m buckets suggests prefixes expiring at 5m. Subscriptions default to 1h-TTL writes.
10. **Offer to save.** For substantive analysis save `~/.agents/cost-estimator/reports/<range>.md` and redirect summary.txt alongside it:

   ```bash
   python3 <skill-root>/scripts/summarize.py [--paid <usd>] \
       > ~/.agents/cost-estimator/reports/summary.txt
   ```

## Interpreting time totals

- **User wait = parent active time.** Sum only parent `turn_duration` wall clock. Never infer time from timestamp gaps; exclude idle time between prompts.
- **Report subagent time separately.** Subagents may overlap one another and the parent. Never add them to parent time as elapsed time.
- **Slash commands:** `commands.csv` pairs `system/local_command` (or older `<command-name>` wrapper) with the following `turn_duration`. Don't estimate missing durations.
- **Coverage:** report timed-turn count. Older transcripts may lack timing; describe totals as covering surviving `turn_duration` records, not a complete estimate when records are missing.

## What "things to avoid" looks like in this skill's output

Walk through all four classes. For each identify culprits or explicitly say "no problem here":

- **Cache discipline:** in `sessions.csv` find `cost_usd >= 5` AND `cache_hit_pct < 70`. Say if none qualify.
- **Skill / MCP loader bloat:** the summary ranks `first_turn_input_tokens`, a proxy for system prompt + tool schemas paid on every fresh session. Flag slugs above ~50K for investigation.
- **Subagent fan-out:** compare `subagent_count` and `subagent_cost` per session. High counts with many turns are healthy; high cost in short sessions indicates unproductive fan-out.
- **Repeat tools:** "tools called in >50% of sessions and >1000 calls" suggests skill or memory wrapping. An empty list indicates existing skills/memory work.

## Cross-validation discipline

Show why the number is defensible, using the summary's subagent-vs-parent breakdown. For a single specific number also report `ccusage monthly` for the same range. Bracket the answer between both values: subagent handling and the $0.01/web-search charge can cause a few percent divergence. Only Haiku 5.5 varies by context length (see below).

## Pricing table (canonical, inlined)

Rates per million tokens, verified 2026-12-22 against <https://platform.claude.com/docs/en/about-claude/pricing>. Keep this canonical table and `scripts/pricing.py` in sync.

| Model | Input | Output | Cache read |
|---|---|---|---|
| Fable 5.2 / Mythos 5.2 | $8 | $40 | 0.025x ($0.20) |
| Fable 5.1 / Mythos 5.1 | $10 | $50 | 0.025x ($0.25) |
| Fable 5 / Mythos | $10 | $50 | 0.1x |
| Opus 5.6, 5.5 | $4 | $20 | 0.05x ($0.20) |
| Opus 5, 4.8, 4.7, 4.6, 4.5 | $5 | $25 | 0.1x |
| Opus 4.1, Opus 4 (retired) | $15 | $75 | 0.1x |
| Sonnet 5.6, 5.5 | $2 | $10 | 0.05x ($0.10) |
| Sonnet 5 | $2 | $10 | 0.1x |
| Sonnet 4.6, 4.5, 4 | $3 | $15 | 0.1x |
| Haiku 5.5, prompt up to 100,000 tokens | $0.10 | $0.50 | 0.1x ($0.01) |
| Haiku 5.5, prompt over 100,000 tokens | $0.50 | $2.50 | 0.1x ($0.05) |
| Haiku 4.5 | $1 | $5 | 0.1x |
| Haiku 3.5 (retired) | $0.80 | $4 | 0.1x |

Rates never vary by date (Sonnet 5's 2026-09-01 step to $3/$15 was cancelled). Bare `opus`, `sonnet`, `haiku` use Opus 5, Sonnet 4.x, Haiku 4.5 respectively, not the newest rows.

Relative to base input, 5-minute writes cost **1.25x**, 1-hour writes **2x**. Use `usage.cache_creation.ephemeral_1h_input_tokens` for the split; unsplit writes cost 1.25x. Reads cost **0.1x** unless noted. Excludes fast mode, batch discounts, data residency multiplier and $0.01/web-search.

For Haiku 5.5 sum each request's input, cache read and cache write tokens. Over 100,000, charge the higher row for **all** its tokens.

Other models' 1M-context tier (`model.id` contains `[1m]`) stays flat above 200K, no 2x surcharge (verified 2026-06 against `~/.claude.json` billing across 28 Opus[1m] sessions and Anthropic docs).

## What this skill does not do (yet)

- Predict future cost or duration. Planned cost companion: `count_tokens` API, heuristics and historical `sessions.csv`.
- Overlay subagent timelines in `plot-session.py` (spawn/finish anchoring planned for Phase 2).
- Group by project slug rather than machine label. A follow-up summary could bucket `parent_path` by containing directory.
- Backfill cleared days' dollars. `stats_cache.py` quantifies coverage % and cleared in+out tokens. `/stats` `dailyModelTokens` would require three approximations: raw non-deduped counts (~3.2x hot), per-model sums without input/output split and no cache. Until a deliberate estimate exists, report the floor plus cleared-token count.

## Files in this skill

Installed: `SKILL.md`, `REPORT_TEMPLATE.md` (step 4), `references/` and `scripts/`. Invoke step scripts as `python3 <skill-root>/scripts/<name>.py`.

`scripts/hours_walltime.py` counts parallel sessions once for active wall-clock hours (`--since`/`--until` window). `references/cost-time-breakdown-prompt.md` pairs it with cost analysis.

Never invoke these four shared `scripts/` helpers directly:

- `pricing.py`: canonical rates, cache multipliers, flat 1M-tier pricing and JSONL turn iterator.
- `roots.py`: root resolution, date bounds, `stats_file_for()` and `reports_directory()`.
- `trend_data.py`: bucket math, CSV reading and range parsing for both trend charts.
- `chart_runtime.py`: Chart.js version constants and download cache.

See source `README.md` for unshipped screenshot regeneration tools and test fixtures.
