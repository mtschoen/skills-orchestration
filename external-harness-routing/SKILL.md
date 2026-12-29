---
name: external-harness-routing
description: "Use when conserving primary-harness quota, reaching unavailable models, inventorying installed agent CLIs, planning fan-out on other pools, or before hand-rolling headless CLI calls. Routes by tier with tracked dispatch and report files."
---

# external-harness-routing

## When to use

Triggers: "run this on a cheaper harness", "save my Claude tokens", "use another subscription for this sweep", "which agent CLIs are installed here", fan-out that would drain the primary pool, or impending custom headless calls to claude, codex, agy, opencode, kimi, qwen or muse.

## Overview

On the same machine, inventory installed CLIs and route well-specified headless work by capability tier. Providers bill pools separately; use external dispatch when pool economics or an otherwise unavailable model justifies the report-file overhead.

- **Different machine** (hardware, OS tooling, local services): use `agent-remote`.
- **Multiple local repositories:** use `fleet-orchestration` for fan-out and fuller tier rules.
- **Same harness, acceptable pool:** use built-in subagents (`superpowers:dispatching-parallel-agents`).

## Step 1: inventory what is installed

Never assume installation or login. Probe first:

```bash
for cli in claude codex agy opencode kimi qwen muse; do
  if path=$(command -v "$cli"); then
    echo "$cli: $path"
  fi
done
```

Skip `echo` on missing CLIs without masking final write failure with a loop-wide fallback.

Verify each chosen harness under a short timeout: "Reply with exactly: OK".

- **First call after idle:** exit 1 with empty output may be transient. Retry once.
- **Expired OAuth** (e.g. interactive `login` required): report to the user and route around it. Don't retry headlessly.
- **Silent quota exhaustion:** if a fresh dispatch produces nothing within a few minutes and hang checks below confirm inactivity, including the harness session record, assume exhaustion. Kill and reroute to another pool.

## Step 2: pick the lane by tier, not by model name

Brief by capability (premium / mid / small). Keep each harness's tier-to-model mapping in rules or memory, not briefs.

- **Scarcest tier: orchestrator only** for triage, briefs, synthesis, review and delicate or irreversible steps. Explicitly budget capped sessions (e.g. about half the session spend on premium) and divert the rest.
- **Demanding single lanes** (review, hard implementation): when another provider offers premium with more headroom, route there instead of escalating on the scarce pool. Probe first (Step 1); preserve scope and report-file contract.
- **Mid-tier by default** for well-specified features, multi-file refactors, tests, search and mechanical work.
- **Sustained volume** (drains, sweeps, big fan-outs): use the effectively unmetered pool after confirming caps. Even "infinite" subscriptions can fail silently at weekly limits.
- **Check headroom before fan-out.** Where installed, run `inference-manager quota --json` for pool state, remaining `headroom_fraction`, per-window `resets_at` and `fetched_at`. Derive burn pace from elapsed window fractions (`five_hour`, `seven_day`/`weekly`, `monthly`); send volume to pools with margin at reset. Without a server-side quota source, `stale` or `absent` means unmeasured, not exhausted. Send one bounded probe before skipping.
- **Specify a model on every dispatch** to avoid inheriting the orchestrator's scarce pool.
- **Never type a versioned model id from memory.** Use a CLI family alias where available; otherwise use the tier note (`feedback_model_tier_strategy`) or the harness listing (`opencode models`, `agy models` or equivalent).
- **Escalate one lane, never the fleet**, only for ambiguous architecture, an embedded product call or a delicate step the brief can't settle.
- **Count nested headless calls to your metered harness before launching:** each costs a full session. Sweep cost = items x configs x runs sessions.
- **Delegate even quick grunt work:** log forensics, fan-out searches and mechanical edits.

## Step 3: the headless dispatch pattern

1. **Write the full prompt to disk** for the driver to read. Files are reviewable and avoid shell quoting errors.
2. **Track dispatch in the background with a hard `timeout`** to handle hangs and foreground limits.
3. **Require findings in a report file at an absolute path you choose.** Stdout may truncate, buffer or disappear. A missing report signals failure.
4. **Use absolute paths throughout the prompt.** CLIs may resolve paths from their launch directory rather than your cwd.
5. **Verify every referenced file exists before dispatch.** Prevent improvisation by including in every prompt: "If any referenced file is missing, STOP and report BLOCKED naming it."
6. **Scope every prompt:** "Work ONLY in this directory. Do not edit live config, global settings, or anything outside it."
7. **Attribute commits:** external harnesses use the repo's git identity. Require the actual harness and model in a `Co-Authored-By` trailer.
8. **Durable writes:** if the lane is allowed to write lasting notes or memory outside the worktree, require the report to list every such write for review.

## Per-harness cheat sheet

Before scripting, confirm flags locally with `<cli> --help`. Before dispatch, read the harness section in [references/harnesses.md](references/harnesses.md) for sandbox limits, flag order, timeout signatures and session-record paths.

| CLI | Headless form | Model selection | Must know |
|---|---|---|---|
| `claude` | `claude -p "prompt"` | `--model sonnet` (also `opus`, `haiku`); alias resolves to current version | Each `-p` costs a full metered session |
| `codex` | `codex exec --cd <dir> - < prompt.md` | `-m <id>` (tier note) | Below `opencode` for all OpenAI-subscription lanes; `workspace-write` mounts `.git` read-only and on Windows blocks the user's TLS credential store and SSH profile files |
| `agy` | `agy --model <id-with-effort-suffix> --mode accept-edits --add-dir <dir> --print "<prompt>" --print-timeout 25m` | `agy --model <id>` (include effort suffix; id from `agy models`) | `--print` takes the prompt as its value. `--mode accept-edits` needs allow rules for non-edit tools; exit 0 without a report fails |
| `opencode` | `opencode run "prompt"` | `-m provider/model` | OpenAI subscription default (read-only, review and write); confirm tier mapping against `opencode models` |
| `kimi` | `kimi -m <id> -p "prompt"` | `-m <id>` before `-p` (tier note) | Run serially; swarm lanes go silent without parent CPU for 30 to 45 minutes |
| `qwen` | `qwen -m <id> --approval-mode yolo --output-format stream-json -p "prompt"` | `-m <id>` (always explicit; tier note) | Plain output buffers; `stream-json` emits `init` during execution. Abort if `init` lacks `write_file` or `run_shell_command` |
| `muse` | `muse exec --prompt-file brief.md --approval-mode never --trust-workspace --reasoning-effort medium --no-session-log [--disable-write] [--max-model-steps N]` | `--model <id>` (tier note; `--contributor-mode off` for anything not already public) | Follow the Muse shell requirement below |

**Muse shell requirement:** Keep filesystem/network sandboxing enabled. Verify effective task-appropriate containment before shell dispatch on every platform; Windows readiness alone isn't enough. If containment cannot be established and verified, pass `--disable-shell` for non-shell work or route shell work to a sandboxed harness. Never bypass blocked tests with `--disable-sandbox` or `--yolo`. `--trust-workspace` loads rules and skills without containing them. Neither `--disable-write` nor Step 3's scope prompt limits shell writes. For read-only lanes use both `--disable-write` and `--disable-shell`; have the driver capture Muse stdout to the report file instead of asking Muse to write it.

**Qwen lane policy:** A fleet-host write lane may run `qwen -m <id> --approval-mode yolo -p ...` without a container sandbox, like agy with `--dangerously-skip-permissions`, kimi `-p`, opencode and codex write lanes. `--approval-mode yolo` auto-approves tools without sandboxing: the lane has the launching user's reach. Use its own git worktree, name allowed directories and branch in the brief, and review the diff before any merge. `tools.executionSandbox` is optional hardening (see reference). Confirm installed flags and effective tool permissions before dispatch. Before long runs probe with `qwen -m <id> --approval-mode yolo -p "Reply with exactly: OK"`.

Prefer an available fleet dispatch library (e.g. `llm_harness` in [schoen-lab](https://github.com/mtschoen/schoen-lab)) over custom subprocess calls for budgets, streaming, parsing and quoting.

## Detecting a hung dispatch

Inspect processes before trusting a long run:

- Compare elapsed and CPU time (`ps -o etime,time -p <pid>`). Minutes elapsed with near-zero CPU indicate a hang.
- No children and no open TCP connections indicate it never reached the API.
- Stalled report/log growth is secondary. With active children and rising CPU, silence is healthy: some CLIs buffer stdout until completion.

Check harness session records before killing, especially where process and log signals mislead:

- **kimi:** server-side swarm or task subagents stop parent CPU and stdout. Check the [session log](references/harnesses.md#kimi); `llm.request` events within the last few minutes mean healthy work.
- **qwen:** plain stdout buffers fully until completion; `stream-json` emits live events.

Kill only if the harness's own record is also quiet. Keep the partial log for diagnosis and reroute; don't wait it out.

## Interactive use

You can't operate another CLI's TUI. Either the user drives it independently or you send follow-up headless prompts. Default to headless with a report file. For context reuse, check `--help` and verify resume or continue flags per CLI before relying on them.

## When not to route

- Keep judgment-heavy orchestration, final review and delicate git or live-system steps in the orchestrator seat.
- Tasks needing this session's MCP servers, conversation context or live user interaction.
- Trivial one-shot questions where overhead exceeds savings.
- Work built-in subagents handle on a pool you needn't conserve.

## Common mistakes

| Mistake | What happens | Fix |
|---|---|---|
| Assuming CLI installation/auth | Late failure or login hang | `command -v` inventory + cheap auth probe (Step 1) |
| Inline prompts | Quoting mangles unreviewable brief | Driver reads prompt file |
| Trusting stdout | Truncated/lost output, silent failure | Require absolute report path in prompt |
| Relative prompt paths | Edits under launch directory | Absolute paths only |
| No missing-file clause | Agent improvises | "STOP and report BLOCKED naming it" in every prompt |
| Unscoped prompt | Live config or wrong checkout edited | "Work ONLY in this directory" + worktree for writes |
| Omitting model flag | Inherits premium tier | Explicit model every dispatch |
| Assuming "infinite" volume | Weekly cap stalls runs silently | Verify caps first; confirm inactivity including session records, kill and reroute |
| Waiting out silence | Hang consumes budget | Inspect processes, kill hangs, reroute |
