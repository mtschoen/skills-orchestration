---
name: external-harness-routing
description: "Use when conserving primary-harness quota, reaching unavailable models, inventorying installed agent CLIs, planning fan-out on other pools, or before hand-rolling headless CLI calls. Inventories and routes work by tier to other harnesses with tracked dispatch and report files."
---

# external-harness-routing

## When to use

Use when diverting work from the metered primary harness to other installed agent CLIs to conserve its quota or to reach models it does not offer. Triggers include "run this on a cheaper harness", "save my Claude tokens", "use another subscription for this sweep", "which agent CLIs are installed here", fan-out jobs where built-in subagents would burn the scarce pool, or before hand-rolling headless CLI calls to claude, codex, agy, opencode, kimi, qwen, or muse.

## Overview

A multi-provider setup pays off only if work actually lands on the harness whose quota is cheapest for it: subscription plans are subsidized, each provider's pool is billed separately, and some proprietary models exist in only one place. This skill covers the same-machine half of that routing: discover which agent CLIs are installed, pick the right lane by capability tier, and dispatch well-specified work to them as headless prompts with a reliable return channel.

Scope boundaries:

- Work that must happen on a **different machine** (hardware, OS tooling, local services): use the `agent-remote` skill instead.
- Fan-out across **multiple local repositories**: use `fleet-orchestration`, which also carries the fuller version of the tier-routing rules.
- **Same-harness** lanes on an acceptable pool: built-in subagents (`superpowers:dispatching-parallel-agents`) are simpler - external dispatch adds a report-file indirection, so use it when the pool economics or a model you lack justify it.

## Step 1: inventory what is installed

Never assume a harness exists or is logged in. Probe first:

```bash
for cli in claude codex agy opencode kimi qwen muse; do
  if path=$(command -v "$cli"); then
    echo "$cli: $path"
  fi
done
```

A missing harness is a normal result, so a failed lookup is skipped without running `echo`. The loop still reports a failed final write instead of hiding it behind a loop-wide fallback.

Then verify auth on each harness you plan to use with a cheap probe: a one-line "Reply with exactly: OK" prompt under a short timeout. Three fleet-verified auth facts:

- A harness's **first call after idle can fail transiently** (exit 1, empty output). Retry once before concluding breakage.
- **Expired OAuth cannot be fixed headlessly** (e.g. a managed-provider login that wants an interactive `login` command). Report it to the user and route around that harness; do not burn budget retrying.
- **Quota exhaustion often fails silently**: the run produces no output and just hangs. If a fresh dispatch produces nothing within a few minutes and hang detection (below, including the harness's own session record) confirms no activity, assume exhaustion, kill it, and re-route the lane to another pool.

## Step 2: pick the lane by tier, not by model name

Think in capability tiers (premium / mid / small), not vendor model names - each harness maps a tier to its own concrete model id, and that mapping belongs in your rules or memory layer, not in task briefs. The routing rules:

- **The scarcest tier holds the orchestrator seat only**: triage, briefs, synthesis, review, and delicate or irreversible steps. If your own session runs on a capped pool, budget it explicitly (e.g. keep the premium tier to about half the session's spend) and divert the rest.
- **Strong-tier lanes need not come from the orchestrator's pool.** When another provider offers a premium-class model on a pool with more headroom, route demanding single lanes (review, hard implementation) there instead of escalating on the scarce pool; probe the harness first (Step 1) and keep the lane's scope and report-file contract unchanged.
- **Mid-tier is the default for well-specified lanes**, including feature implementation, multi-file refactors, and test work - not just search and mechanical edits. Modern mid-tier models are a marked step up from the ones older "mechanical only" advice was calibrated on.
- **Sustained-volume work** (drains, sweeps, big fan-outs) goes to whichever pool is effectively unmetered for you - but confirm it first: some "infinite" subscriptions have weekly credit caps that fail silently (see Step 1).
- **Read pool headroom before a fan-out.** Where inference-manager is installed, `inference-manager quota --json` reports each provider pool's state, remaining `headroom_fraction`, and per-window `resets_at` (plus `fetched_at`); derive burn pace from the elapsed fraction of each window (`five_hour`, `seven_day`/`weekly`, `monthly`) and send the volume to pools with margin at reset. A `stale` or `absent` reading on a pool with no server-side quota source means unmeasured, not exhausted: send one bounded probe before skipping that pool.
- **Pass an explicit model on every dispatch.** A lane that inherits the orchestrator's model by omission silently burns the scarce pool on work the mid tier handles fine.
- **Never type a versioned model id from memory**, on any harness. Use a family alias where the CLI has one; otherwise take the id from the tier note (`feedback_model_tier_strategy`) or the harness's own model listing (`opencode models`, `agy models` or equivalent).
- **Escalate a single lane, never the fleet**, and only for ambiguous architecture, an embedded product call, or a delicate step that cannot be pre-answered in the brief.
- **Nested headless calls to your own metered harness cost full sessions each.** A sweep is items x configs x runs sessions; do the multiplication before launching, not after the pool is gone.
- **Delegate inline grunt work** (log forensics, fan-out searches, mechanical edits) instead of doing it in the orchestrator seat - "it is quick, I will just do it here" is the failure mode, not a shortcut.

## Step 3: the headless dispatch pattern

Each point below was learned from a real failure. The pattern:

1. **Write the full prompt to a file** and have your driver read it from disk. Inline prompts rot under shell quoting and are impossible to review before dispatch.
2. **Run the dispatch as a tracked background task with a hard `timeout`.** Headless runs regularly outlive foreground tool-call limits, and a harness hang (below) must not strand you.
3. **The report file is the return channel.** Require the agent to write its findings to a report file at an absolute path you choose. Stdout is bounded, buffered, or lost; "the report file does not exist" is also your cheapest failure signal.
4. **Absolute paths everywhere in the prompt.** Several CLIs anchor relative paths against their own launch directory, not your cwd.
5. **Every prompt carries:** "If any referenced file is missing, STOP and report BLOCKED naming it." Headless agents silently improvise from prompt context when an input file does not exist instead of flagging it. Verify every file you reference exists before dispatching.
6. **Scope hard:** "Work ONLY in this directory. Do not edit live config, global settings, or anything outside it." An unscoped lane once rewrote the operator's live harness config.
7. **Attribution:** commits made by an external harness land under the repo's git identity. Require the actual harness and model in a `Co-Authored-By` trailer so the history stays attributable.
8. **Durable writes:** if the lane is allowed to write lasting notes or memory outside its worktree, require the report to list every such write so you can sanity-check them.

## Per-harness cheat sheet

These CLIs drift fast - confirm any flag with `<cli> --help` on the current machine before scripting around it. Before dispatching to a harness, read its section in [references/harnesses.md](references/harnesses.md): sandbox limits, flag-order traps, timeout signatures, and session-record paths.

| CLI | Headless form | Model selection | Must know |
|---|---|---|---|
| `claude` | `claude -p "prompt"` | `--model sonnet` (also `opus`, `haiku`); the alias resolves to the current version | Each `-p` call is a full session on the metered pool |
| `codex` | `codex exec --cd <dir> - < prompt.md` | `-m <id>` (id from the tier note) | Demoted below `opencode` for every OpenAI-subscription lane; its `workspace-write` sandbox mounts `.git` read-only and on Windows blocks the user's TLS credential store and SSH profile files |
| `agy` | `agy --model <id-with-effort-suffix> --mode accept-edits --add-dir <dir> --print "<prompt>" --print-timeout 25m` | `agy --model <id>` (effort suffix included; id from `agy models`) | `--print` takes the prompt as its value; under `--mode accept-edits`, non-edit tools need an allow rule, so exit 0 with no report file is a failure |
| `opencode` | `opencode run "prompt"` | `-m provider/model` | Default lane for the OpenAI subscription (read-only, review and write); take the id from your tier mapping, confirmed against `opencode models` |
| `kimi` | `kimi -m <id> -p "prompt"` | `-m <id>` (before `-p`; id from the tier note) | Run serially; swarm lanes go silent with no parent CPU for 30 to 45 minutes |
| `qwen` | `qwen -m <id> --approval-mode yolo --output-format stream-json -p "prompt"` | `-m <id>` (always explicit; id from the tier note) | Plain output is buffered; `stream-json` emits `init` during the run. Abort if `init` lacks `write_file` or `run_shell_command` |
| `muse` | `muse exec --prompt-file brief.md --approval-mode never --trust-workspace --reasoning-effort medium --no-session-log [--disable-write] [--max-model-steps N]` | `--model <id>` (id from the tier note; `--contributor-mode off` for anything not already public) | Follow the Muse shell requirement below |

**Muse shell requirement:** Keep shell filesystem/network sandboxing enabled and verify effective containment appropriate to the task before dispatching shell work on any platform; a Windows readiness check alone is insufficient. If containment cannot be established and verified, pass `--disable-shell` for non-shell work or route shell work to a sandboxed harness. Do not use `--disable-sandbox` or `--yolo` to work around blocked tests. `--trust-workspace` loads workspace rules and skills; it does not contain their effects. Neither `--disable-write` nor the Step 3 directory-scope prompt restricts shell writes. For read-only lanes, use both `--disable-write` and `--disable-shell`; have the driver capture Muse's stdout to the report file instead of asking Muse to write it.

**Qwen lane policy:** A qwen write lane may run `qwen -m <id> --approval-mode yolo -p ...` without a container sandbox, in a git worktree on a fleet host, on the same footing as the other harnesses this fleet already runs unsandboxed (agy with `--dangerously-skip-permissions`, kimi `-p`, opencode and codex write lanes). `--approval-mode yolo` auto-approves tool calls; it does not enable a sandbox, and the lane has the same reach as the user account that launched it. Scope the lane the same way as any other harness: its own worktree, a brief that names the directories and the branch it may touch, and a review of its diff before anything merges. Sandboxing through `tools.executionSandbox` is optional hardening (see the reference file). Confirm the installed version's flags and effective tool permissions before dispatch, and use a short probe (`qwen -m <id> --approval-mode yolo -p "Reply with exactly: OK"`) before a long run.

Where a fleet dispatch library exists (the author's is `llm_harness`, part of [schoen-lab](https://github.com/mtschoen/schoen-lab)), prefer it over hand-rolled subprocess calls: it already owns budgets, streaming, output parsing, and the quoting traps.

## Detecting a hung dispatch

A hung harness burns its whole budget silently and is indistinguishable from "slow" without process inspection. Before trusting any long-running dispatch, check:

- elapsed vs CPU time (`ps -o etime,time -p <pid>`): minutes elapsed with about zero CPU is a hang, not thinking;
- no child processes and no open TCP connections: it never reached the API;
- the report file (or log) has stopped growing - but ONLY as a secondary signal: some CLIs buffer stdout until completion (qwen among them), so a silent log with active children and accruing CPU is a healthy run, not a hang. Process inspection, not output growth, is the deciding signal.

Two harnesses defeat both signals at once, so check their own session records before killing:

- **kimi**: once the main agent dispatches a swarm or task subagent, stdout stops and the parent accrues no CPU while the work runs server-side. Read its session log (paths in [references/harnesses.md](references/harnesses.md#kimi)); fresh `llm.request` events within the last few minutes mean a healthy run.
- **qwen**: plain stdout is fully buffered until completion, so its log signal is void by design; `stream-json` emits events during the run.

Kill it only when the harness's own record is also quiet; keep the partial log for diagnosis, and re-route the lane - do not wait it out.

## Interactive use

You cannot sit inside another CLI's TUI, so "interactive" diversion has exactly two workable shapes: the user drives that harness themselves (out of band, not orchestrated by you), or you approximate interactivity by re-invoking the headless mode with follow-up prompts - some CLIs support session resume or continue flags (check `--help`), which makes the follow-up carry prior context instead of restating it. Headless-with-report-file remains the proven default; treat resume-based follow-ups as an optimization to verify per CLI before relying on it.

## When not to route

- Judgment-heavy orchestration, final review, and delicate git or live-system steps stay in the orchestrator seat.
- Tasks that need this session's MCP servers, accumulated conversation context, or live user interaction.
- Trivial one-shot questions - dispatch overhead exceeds the savings.
- Anything built-in subagents already handle on a pool you are not trying to conserve.

## Common mistakes

| Mistake | What happens | Fix |
|---|---|---|
| Assuming a CLI is installed/authed | Dispatch fails minutes in, or hangs on a login prompt | `command -v` inventory + cheap auth probe (Step 1) |
| Hand-rolled inline prompts | Shell quoting mangles the brief; nothing to review | Prompt file on disk, driver reads it |
| Trusting stdout as the result | Bounded/truncated/lost output, silent failure | Report file at an absolute path, required by the prompt |
| Relative paths in the prompt | Agent edits files under its own launch dir | Absolute paths only |
| No missing-file clause | Agent improvises a plausible answer from thin context | "STOP and report BLOCKED naming it" in every prompt |
| Unscoped prompt | Lane edits live config or the wrong checkout | "Work ONLY in this directory" + a worktree for write tasks |
| Omitting the model flag | Lane inherits the orchestrator's premium tier | Explicit model on every dispatch |
| Farming volume to an "infinite" pool | Weekly cap hit; runs stall silently with no error | Verify caps first; on a silent run, confirm inactivity via hang detection (including session records), kill, and re-route |
| Waiting out a quiet run | Hung harness burns its whole budget | Process inspection (hang detection), kill, re-route |
