---
name: cost-estimator
description: "Use when the user asks for retrospective Claude Code cost or active-time analysis over a date range, including spend, top sessions, cache discipline, subscription leverage, waiting, or slash commands such as /wrap. Reports transcript-based cost and measured active time."
---

# cost-estimator (retrospective)

Answers "what did I spend on Claude Code over [date range]?" and "how much
active time did it spend?" from the local session transcripts. It goes beyond
`/cost` (current session only) and `ccusage` (no per-machine grouping, no
waste-pattern flags). Active time is measured `turn_duration` wall clock, not
inferred from gaps between timestamps, so idle time between prompts is excluded.

## When to invoke

Use when the user asks for retrospective Claude Code cost or active-time analysis over a date range, including spend, top sessions, cache discipline, subscription leverage, time spent waiting, or time spent on slash commands such as /wrap.

Retrospective intent sounds like "what did I spend last month", "/cost estimate
April", "audit my Claude usage", "where did my budget go", "show me my top
sessions", "break down my spending". "How much will THIS cost" about something
not yet run is the predictive case, which is not yet built - say so.

## Inputs to gather from the user

Ask only when not obvious:

1. **Date range.** A month ("April 2026", "2026-04", "last month") as YYYY-MM,
   or an explicit YYYY-MM-DD start/end pair. Convert relative phrases to
   absolute dates before calling the script.
2. **Projects roots.** Default `~/.claude/projects` on this host. If the user
   works across machines, ask whether to include other roots (typically a
   network path to another host's `~/.claude/projects`); consult the user's
   AGENTS.md for the convention before guessing. `AGENTS_COST_ROOTS`
   (`"label1:path1,label2:path2"`) is used when no positional roots are given;
   CLI args always win.
3. **Actually paid (optional).** For prorated cost alongside raw, ask what they
   paid that period (Max plan tier + any extra usage). Without it the script
   reports raw only, which is fine for API-equivalent value.

## Steps

1. Resolve the date range: `--month YYYY-MM`, or `--start YYYY-MM-DD --end
   YYYY-MM-DD` (end is inclusive).
2. Run the analyzer:

   ```bash
   python3 <skill-root>/scripts/analyze-month.py \
       <root-1> [<root-2> ...] \
       --month <YYYY-MM>           # OR --start ... --end ...
       --label <name-1> [--label <name-2> ...]
   ```

   It prints a brief stderr summary and writes `sessions.csv` (parent active
   time, subagent time separate), `daily.csv` and `commands.csv` (measured
   turns attributed to slash commands) to `~/.agents/cost-estimator/reports/`,
   outside the installed skill so a reinstall never deletes them (override:
   `AGENTS_COST_REPORTS_DIR`). Two guardrail sections:

   - **"UNPRICED MODELS"**: model ids `pricing.py` doesn't recognize price at
     $0.00, so the total is a **floor**; add the family to `pricing.py`'s
     `model_family()` before trusting it.
   - **"COVERAGE vs /stats"**: surviving transcripts undercount the range
     because old days were cache-cleared (garbage-collected under the old
     30-day retention).

   When either warns, the total is a **floor**: carry that into the report
   (step 4) and drill in with `stats_cache.py` (step 8) for per-day coverage.
3. Run the deeper summary:

   ```bash
   python3 <skill-root>/scripts/summarize.py [--paid <usd>] [--command /wrap]
   ```

   Pass `--paid` only if the user supplied an actually-paid amount, `--command`
   for a question about one slash command. It prints parent active time,
   subagent time, slash-command totals and detail, subagent-vs-parent cost
   reconciliation, top tool calls, first-turn input bloat, top-N sessions,
   daily totals, and (with `--paid`) leverage and prorated columns.
4. **Synthesize a markdown report** following `REPORT_TEMPLATE.md`, which
   specifies every section (headline, coverage/confidence, leverage, top
   sessions, top tool calls, first-turn bloat, daily totals, things-to-avoid
   walkthrough, methodology). Don't drop sections to save space: the report's
   value is surfacing patterns a one-line summary hides. Fill each from
   summarize.py's stdout, except coverage, which comes from analyze-month.py's
   "UNPRICED MODELS" and "COVERAGE vs /stats". Always label raw vs prorated,
   and label the total a floor if either guardrail warned. A time-only report
   leads with active time and the requested slash-command detail, keeping cost
   sections only where they help.
5. **Plot top spike sessions on demand**, to show *where* in a flagged session
   the spike happened:

   ```bash
   python3 <skill-root>/scripts/plot-session.py <session-id-prefix> --open
   ```

   Writes `~/.agents/cost-estimator/reports/session-<prefix>.html` (per-turn
   bars, cumulative line, tooltips). `--inline-js` for offline viewing;
   `--x time` for a wall-clock x-axis (sessions with long idle gaps). Plots the
   parent JSONL only; subagent cost appears in the caption.
6. **Plot the aggregate trend** (after analyze-month.py, so the CSV exists):

   ```bash
   python3 <skill-root>/scripts/plot-trend.py \
       (--month YYYY-MM | --start YYYY-MM-DD --end YYYY-MM-DD) \
       [--bucket {day,week,month}] [--inline-js] [--open]
   ```

   Writes `~/.agents/cost-estimator/reports/trend-<range>.html`: stacked
   per-machine bars plus a cumulative line. Bucket auto-picks from range length
   (<=14d day, <=90d week, >90d month); override with `--bucket`.
7. **Compare two windows** ("is my spend trending up/down?", "this week vs
   last?"):

   ```bash
   python3 <skill-root>/scripts/plot-compare.py \
       (--month YYYY-MM | --start YYYY-MM-DD --end YYYY-MM-DD | --last <Nh|Nd>) \
       [--bucket {day,week,month}] [--inline-js] [--open]
   ```

   The prior window is the same-length window immediately before. Bars pair by
   bucket index (Day/Week/Month N), not calendar alignment. Writes
   `~/.agents/cost-estimator/reports/compare-<range>.html`.
8. **Reconcile against /stats on demand** (coverage warning, or "why doesn't
   this match /stats?"):

   ```bash
   python3 <skill-root>/scripts/stats_cache.py \
       <root-1> [<root-2> ...] \
       (--month YYYY-MM | --start YYYY-MM-DD --end YYYY-MM-DD) \
       [--label <name-1> ...] [--threshold 0.90]
   ```

   Per machine: the `stats-cache.json` `modelUsage` inventory, a per-day
   `/stats`-vs-transcript table (match / partial / cleared) and coverage %.
   For `cleared` (garbage-collected) days, `/stats` `dailyModelTokens` is the
   only surviving record (in+out only, no cache, no dollars). The comparison is
   raw-vs-raw (both non-deduped), so a fully present range reads ~100%. Use it
   to *explain* the gap, not to "fix" the total: cleared days cannot be priced.
   Roots resolve as in analyze-month.py; the stats file is each projects root's
   sibling `stats-cache.json`.
9. **Probe cache TTL on demand** (1h vs 5m TTL, or high cache-write cost):

   ```bash
   python3 <skill-root>/scripts/cache_ttl.py <root-1> [<root-2> ...]
   ```

   Reports the `ephemeral_5m` vs `ephemeral_1h` split of cache-write tokens and
   an inter-turn-gap table (high "miss%" in the 5-60m buckets would betray a 5m
   TTL). Subscription accounts write 1h-TTL by default.
10. **Offer to save** a substantive analysis to
    `~/.agents/cost-estimator/reports/<range>.md`, with summary.txt alongside:

    ```bash
    python3 <skill-root>/scripts/summarize.py [--paid <usd>] \
        > ~/.agents/cost-estimator/reports/summary.txt
    ```

## Interpreting time totals

- **Parent active time is user wait time.** Sum `turn_duration` from the parent
  transcript only.
- **Subagent time is separate.** Subagents run concurrently, so never add
  subagent time to parent time and call it elapsed time.
- **Slash-command time is measured turn time.** `commands.csv` associates a
  `system/local_command` record (or older `<command-name>` wrapper) with the
  following `turn_duration`. Invocations without one are not estimated.
- **Older transcripts may lack timing.** Report the number of timed turns and
  describe the total as coverage of surviving `turn_duration` records, not a
  complete estimate.

## What "things to avoid" looks like in this skill's output

Walk through all four waste classes in the report, naming culprits or saying
"no problem here":

- **Cache discipline.** Sessions in `sessions.csv` with `cost_usd >= 5` and
  `cache_hit_pct < 70`. An empty list is itself a finding: say so.
- **Skill / MCP loader bloat.** `first_turn_input_tokens` proxies the system
  prompt + tool schemas paid on every fresh session; the summary ranks the
  worst. Above ~50K, flag the slug for the user to investigate.
- **Subagent fan-out.** `subagent_count` and `subagent_cost` per session. High
  counts are healthy with high turn counts; high subagent cost in short
  sessions indicates unproductive fan-out.
- **Repeat tool patterns.** "Tools called in >50% of sessions and >1000 calls"
  are candidates for a skill or memory wrapper; an empty list means existing
  ones are doing their job.

## Cross-validation discipline

Always show the number is defensible (the summary prints subagent-vs-parent
breakdowns). For a single specific number, also report `ccusage monthly` for
the same range: they may diverge a few percent (subagent handling and the
$0.01/web-search charge). Bracket the truth between the two rather than
asserting one.

## Pricing table (canonical, inlined)

Rates per million tokens, verified 2026-12-22 against
<https://platform.claude.com/docs/en/about-claude/pricing>. This table and
`scripts/pricing.py` are the source of truth; keep the two in sync.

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

- No time-windowed pricing: rates are flat for all time per row (Sonnet 5's
  planned 2026-09-01 step to $3/$15 was cancelled). An id naming only a family
  (`opus`, `sonnet`, `haiku`) bills at the family default row, which is the
  Opus 5 / Sonnet 4.x / Haiku 4.5 price, not the newest version's.
- Cache write multipliers on base input rate: 5-minute **1.25x**, 1-hour
  **2x**, read from `usage.cache_creation.ephemeral_1h_input_tokens`; a write
  without a split bills at 1.25x. Cache read is **0.1x** except where the table
  says otherwise.
- Not modeled: Fast mode, batch discounts, data residency multiplier, the
  $0.01/web-search charge.
- Haiku 5.5 alone is priced by prompt length: a request whose input, cache read
  and cache write tokens total over 100,000 pays the higher row for all of
  them.
- Every other model's 1M-context tier (`model.id` contains `[1m]`) bills at the
  SAME flat per-token rate, no surcharge above 200K (verified 2026-06 against
  billing and Anthropic docs). The 2x doubling once modeled was never billed.

## What this skill does not do (yet)

- Predict cost or duration of a future task. A predictive companion is in
  design (`count_tokens` API + heuristics + historical `sessions.csv`).
- Subagent timeline overlays: `plot-session.py` plots the parent JSONL only.
  Planned Phase 2.
- Per-project breakdown: grouping is by machine label, not project slug (easy
  extension: bucket `parent_path` by containing directory).
- Dollar backfill of cache-cleared days: `stats_cache.py` detects and
  quantifies them (coverage %, cleared in+out tokens) only. `/stats`
  `dailyModelTokens` is non-deduped (~3.2x hot), has no input/output split and
  excludes cache, so the floor plus cleared-token count is the honest answer.

## Files in this skill

An installed copy ships `SKILL.md`, `REPORT_TEMPLATE.md` (step 4),
`references/` and `scripts/`. Scripts in the steps above run directly as
`python3 <skill-root>/scripts/<name>.py`.

`scripts/hours_walltime.py` answers "how many wall-clock hours was I active,
with parallel sessions counted once?" (`--since`/`--until` window it);
`references/cost-time-breakdown-prompt.md` pairs it with the cost analysis.

Shared helpers, never invoked directly:

- `pricing.py`: canonical pricing formula (rates, cache multipliers, flat
  1M-tier) and the JSONL turn-iterator. Keep the table above in sync with it.
- `roots.py`: root resolution (`AGENTS_COST_ROOTS` / positional), date-bound
  parsers, `stats_file_for()`, and `reports_directory()` (keeps generated data
  outside the installed skill).
- `trend_data.py`: bucket math, CSV reading, range parsing for both trend
  charts.
- `chart_runtime.py`: Chart.js version constants and download cache.

See `README.md` in the source repo for dev-only files that don't ship.
