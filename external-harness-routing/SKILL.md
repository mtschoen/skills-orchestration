---
name: external-harness-routing
description: "Use when conserving primary-harness quota, reaching unavailable models, inventorying installed agent CLIs, planning fan-out on other pools, or before hand-rolling headless CLI calls. Inventories and routes work by tier to other harnesses with tracked dispatch and report files."
---

# external-harness-routing

## When to use

Use when diverting work from the metered primary harness to other installed agent CLIs to conserve its quota or to reach models it does not offer. Triggers include "run this on a cheaper harness", "save my Claude tokens", "use another subscription for this sweep", "which agent CLIs are installed here", fan-out jobs where built-in subagents would burn the scarce pool, or before hand-rolling headless CLI calls to claude, codex, agy, opencode, kimi, qwen, or muse.

## Overview

Each provider's pool is subsidized and billed separately, and some models exist in only one place. This skill routes same-machine work: discover installed agent CLIs, pick the lane by capability tier, and dispatch well-specified work as headless prompts with a reliable return channel.

Scope boundaries:

- Work on a **different machine** (hardware, OS tooling, local services): use `agent-remote`.
- Fan-out across **multiple local repositories**: use `fleet-orchestration`, which carries the fuller tier-routing rules.
- **Same-harness** lanes on an acceptable pool: built-in subagents (`superpowers:dispatching-parallel-agents`) are simpler. External dispatch adds a report-file indirection; use it when pool economics or a missing model justify it.

## Step 1: inventory what is installed

Never assume a harness exists or is logged in. Probe first:

```bash
for cli in claude codex agy opencode kimi qwen muse; do
  if path=$(command -v "$cli"); then
    echo "$cli: $path"
  fi
done
```

A missing harness is a normal result, so it is skipped silently; the loop still reports a failed final write.

Then verify auth on each harness you plan to use with a cheap probe: a "Reply with exactly: OK" prompt under a short timeout. Three fleet-verified auth facts:

- A harness's **first call after idle can fail transiently** (exit 1, empty output). Retry once before concluding breakage.
- **Expired OAuth cannot be fixed headlessly** (e.g. a login wanting an interactive `login` command). Report it, route around that harness, and don't burn budget retrying.
- **Quota exhaustion often fails silently**: no output, just a hang. If a fresh dispatch produces nothing within a few minutes and hang detection (below, including the harness's session record) confirms no activity, assume exhaustion, kill it, and re-route the lane to another pool.

## Step 2: pick the lane by tier, not by model name

Think in capability tiers (premium / mid / small); each harness maps a tier to its own model id, and that mapping belongs in your rules or memory layer, not task briefs.

- **The scarcest tier holds the orchestrator seat only**: triage, briefs, synthesis, review, and delicate or irreversible steps. If your session runs on a capped pool, budget it explicitly (e.g. premium tier at about half the session's spend) and divert the rest.
- **Strong-tier lanes need not come from the orchestrator's pool.** When another provider's premium-class model has more headroom, route demanding single lanes (review, hard implementation) there instead of escalating on the scarce pool; probe it first (Step 1), same scope and report-file contract.
- **Mid-tier is the default for well-specified lanes**, including feature implementation, multi-file refactors, and test work, not just search and mechanical edits.
- **Sustained-volume work** (drains, sweeps, big fan-outs) goes to whichever pool is effectively unmetered for you, but confirm first: some "infinite" subscriptions have weekly credit caps that fail silently.
- **Read pool headroom before a fan-out.** Where inference-manager is installed, `inference-manager quota --json` reports each pool's state, remaining `headroom_fraction`, per-window `resets_at`, and `fetched_at`; derive burn pace from the elapsed fraction of each window (`five_hour`, `seven_day`/`weekly`, `monthly`) and send volume to pools with margin at reset. A `stale` or `absent` reading on a pool with no server-side quota source means unmeasured, not exhausted: send one bounded probe before skipping it.
- **Pass an explicit model on every dispatch.** Inheriting the orchestrator's model by omission silently burns the scarce pool.
- **Never type a versioned model id from memory.** Use a family alias where the CLI has one; otherwise take the id from the tier note (`feedback_model_tier_strategy`) or the harness's model listing (`opencode models`, `agy models` or equivalent).
- **Escalate a single lane, never the fleet**, and only for ambiguous architecture, an embedded product call, or a delicate step that cannot be pre-answered in the brief.
- **Nested headless calls to your own metered harness cost full sessions each.** A sweep is items x configs x runs sessions; multiply before launching.
- **Delegate inline grunt work** (log forensics, fan-out searches, mechanical edits); "it is quick, I will just do it here" is the failure mode.

## Step 3: the headless dispatch pattern

Each point was learned from a real failure.

1. **Write the full prompt to a file** the driver reads. Inline prompts rot under shell quoting and can't be reviewed before dispatch.
2. **Run it as a tracked background task with a hard `timeout`.** Headless runs outlive foreground tool-call limits, and a hang must not strand you.
3. **The report file is the return channel.** Require findings in a report file at an absolute path you choose. Stdout is bounded, buffered, or lost; "the report file does not exist" is your cheapest failure signal.
4. **Absolute paths everywhere in the prompt.** Several CLIs anchor relative paths to their launch directory, not your cwd.
5. **Every prompt carries:** "If any referenced file is missing, STOP and report BLOCKED naming it." Headless agents silently improvise from prompt context. Verify every file you reference exists before dispatching.
6. **Scope hard:** "Work ONLY in this directory. Do not edit live config, global settings, or anything outside it."
7. **Attribution:** commits land under the repo's git identity, so require the actual harness and model in a `Co-Authored-By` trailer.
8. **Durable writes:** if the lane may write lasting notes or memory outside its worktree, require the report to list every such write.

## Per-harness cheat sheet

These CLIs drift fast: confirm any flag with `<cli> --help` on the current machine before scripting it. Before dispatching to a harness, read its section in [references/harnesses.md](references/harnesses.md): sandbox limits, flag-order traps, timeout signatures, session-record paths.

| CLI | Headless form | Model selection | Must know |
|---|---|---|---|
| `claude` | `claude -p "prompt"` | `--model sonnet` (also `opus`, `haiku`); the alias resolves to the current version | Each `-p` call is a full session on the metered pool |
| `codex` | `codex exec --cd <dir> - < prompt.md` | `-m <id>` (id from the tier note) | Demoted below `opencode` for every OpenAI-subscription lane; its `workspace-write` sandbox mounts `.git` read-only and on Windows blocks the user's TLS credential store and SSH profile files |
| `agy` | `agy --model <id-with-effort-suffix> --mode accept-edits --add-dir <dir> --print "<prompt>" --print-timeout 25m` | `agy --model <id>` (effort suffix included; id from `agy models`) | `--print` takes the prompt as its value; under `--mode accept-edits`, non-edit tools need an allow rule, so exit 0 with no report file is a failure |
| `opencode` | `opencode run "prompt"` | `-m provider/model` | Default lane for the OpenAI subscription (read-only, review and write); take the id from your tier mapping, confirmed against `opencode models` |
| `kimi` | `kimi -m <id> -p "prompt"` | `-m <id>` (before `-p`; id from the tier note) | Run serially; swarm lanes go silent with no parent CPU for 30 to 45 minutes |
| `qwen` | `qwen -m <id> --approval-mode yolo --output-format stream-json -p "prompt"` | `-m <id>` (always explicit; id from the tier note) | Plain output is buffered; `stream-json` emits `init` during the run. Abort if `init` lacks `write_file` or `run_shell_command` |
| `muse` | `muse exec --prompt-file brief.md --approval-mode never --trust-workspace --reasoning-effort medium --no-session-log [--disable-write] [--max-model-steps N]` | `--model <id>` (id from the tier note; `--contributor-mode off` for anything not already public) | Follow the Muse shell requirement below |

**Muse shell requirement:** Before dispatching shell work on any platform, keep shell filesystem/network sandboxing enabled and verify effective containment appropriate to the task (a Windows readiness check alone is insufficient). If containment cannot be established and verified, pass `--disable-shell` for non-shell work or route shell work to a sandboxed harness. Do not use `--disable-sandbox` or `--yolo` to work around blocked tests. `--trust-workspace` loads workspace rules and skills; it does not contain their effects. Neither `--disable-write` nor the Step 3 directory-scope prompt restricts shell writes. For read-only lanes, use both `--disable-write` and `--disable-shell`, and have the driver capture Muse's stdout to the report file instead of asking Muse to write it.

**Qwen lane policy:** A qwen write lane may run `qwen -m <id> --approval-mode yolo -p ...` without a container sandbox, in a git worktree on a fleet host, on the same footing as the other unsandboxed harnesses this fleet runs (agy with `--dangerously-skip-permissions`, kimi `-p`, opencode and codex write lanes). `--approval-mode yolo` auto-approves tool calls; it does not enable a sandbox, so the lane has the reach of the launching user account. Scope it like any harness: its own worktree, a brief naming the directories and branch it may touch, and review of its diff before anything merges. Sandboxing via `tools.executionSandbox` is optional hardening (see the reference file). Confirm the installed version's flags and effective tool permissions before dispatch, and run a short probe (`qwen -m <id> --approval-mode yolo -p "Reply with exactly: OK"`) before a long run.

Where a fleet dispatch library exists (the author's is `llm_harness`, part of [schoen-lab](https://github.com/mtschoen/schoen-lab)), prefer it over hand-rolled subprocess calls: it owns budgets, streaming, output parsing, and quoting traps.

## Detecting a hung dispatch

A hung harness burns its whole budget and looks like "slow" without process inspection. Before trusting a long-running dispatch, check:

- elapsed vs CPU time (`ps -o etime,time -p <pid>`): minutes elapsed with about zero CPU is a hang, not thinking;
- no child processes and no open TCP connections: it never reached the API;
- the report file or log has stopped growing, ONLY as a secondary signal: some CLIs buffer stdout until completion (qwen among them), so a silent log with active children and accruing CPU is healthy. Process inspection decides.

Two harnesses defeat both signals, so check their session records before killing:

- **kimi**: once the main agent dispatches a swarm or task subagent, stdout stops and the parent accrues no CPU while work runs server-side. Read its session log (paths in [references/harnesses.md](references/harnesses.md#kimi)); `llm.request` events within the last few minutes mean a healthy run.
- **qwen**: plain stdout is fully buffered until completion, so its log signal is void; `stream-json` emits events during the run.

Kill only when the harness's own record is also quiet; keep the partial log for diagnosis and re-route the lane - do not wait it out.

## Interactive use

You cannot sit inside another CLI's TUI. Either the user drives that harness themselves (not orchestrated by you), or you re-invoke headless mode with follow-up prompts, using resume or continue flags where the CLI has them (check `--help`) to carry context. Headless-with-report-file remains the default; verify resume behavior per CLI before relying on it.

## When not to route

- Judgment-heavy orchestration, final review, and delicate git or live-system steps stay in the orchestrator seat.
- Tasks needing this session's MCP servers, accumulated context, or live user interaction.
- Trivial one-shot questions: dispatch overhead exceeds the savings.
- Anything built-in subagents handle on a pool you are not trying to conserve.

## Common mistakes

| Mistake | What happens | Fix |
|---|---|---|
| Assuming a CLI is installed/authed | Fails minutes in, or hangs on a login prompt | `command -v` inventory + auth probe (Step 1) |
| Hand-rolled inline prompts | Quoting mangles the brief; nothing to review | Prompt file on disk |
| Trusting stdout as the result | Truncated or lost output, silent failure | Report file at an absolute path, required by the prompt |
| Relative paths in the prompt | Agent edits files under its launch dir | Absolute paths only |
| No missing-file clause | Plausible answer improvised from thin context | "STOP and report BLOCKED naming it" in every prompt |
| Unscoped prompt | Lane edits live config or the wrong checkout | "Work ONLY in this directory" + a worktree for write tasks |
| Omitting the model flag | Lane inherits the orchestrator's premium tier | Explicit model on every dispatch |
| Farming volume to an "infinite" pool | Weekly cap; silent stalls | Verify caps first; on a silent run, confirm inactivity (including session records), kill, re-route |
| Waiting out a quiet run | Hung harness burns its whole budget | Hang detection, kill, re-route |
