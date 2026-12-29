---
name: fleet-orchestration
description: "Use when dispatching across many local repos, planning fleet work with project-tracker, reserving/releasing warm worktree pool slots for costly builds, or the owner asks for a wide, go-wide or single-orchestrator session. Extends superpowers dispatch; needs superpowers (project-tracker for fleet)."
---

# Fleet Orchestration

## When to use

Use when dispatching subagents across multiple LOCAL PROJECT REPOSITORIES - feature implementation, maintenance sweeps, or fleet-wide investigation across the user's project directory. Triggers: 'spawn agents to fix X across all my projects', 'run a maintenance pass', 'work on tasks from several repos at once', reserving or releasing a slot in a persistent warm worktree pool on a project whose first build is expensive (a large node_modules, a Rust target/, a populated ccache, a game engine's asset database), use of project-tracker CLI commands such as `list`, `find-dirty`, and `find-stale-maintenance` to plan multi-repo work, or the owner asking for a wide, go-wide or single-orchestrator session that runs every goal at once (see "Wide orchestrator sessions" below).

## Relationship to `superpowers:dispatching-parallel-agents`

This skill **builds on** `superpowers:dispatching-parallel-agents` (when to dispatch, prompt structure, common mistakes, verification). **Read it first; this skill assumes you know it.** It adds what breaks when one user's work spans **multiple repositories**: task selection and triage, user pre-approval, result triage, maintenance vs feature modes, `.maintenance.json` breadcrumbs, cross-repo permissions, and intra-repo-only worktree isolation.

If you're fixing 3 unrelated test failures in **one** project, use the parent skill alone. If you're picking tasks from PLAN.md files across **N** projects, use both.

## Requirements

- Hard dependency on the superpowers plugin's [`superpowers:dispatching-parallel-agents`](https://github.com/mtschoen/superpowers); install it first. There is no standalone fallback.
- Fleet-*wide* enumeration also requires the [project-tracker](https://github.com/mtschoen/schoen-lab) CLI, the only thing that knows which repositories are yours. Without it, the user names the target repositories and you work from that list. Everything else here works anywhere.
- These skills assume the superpowers fork at <https://github.com/mtschoen/superpowers>: official superpowers 6.2.0 forbids dispatching implementation subagents in parallel; the fork's subagent-driven-development adds Parallel Dispatch (Worktree Isolation).

## Overview

You are the orchestrator. Beyond the parent skill's briefing and dispatch, you **select** which work goes to which agent, **gate** the user before dispatching, and **triage** results before they reach the user. The biggest failure mode is dispatching a vague task and forwarding the agent's open questions to the user verbatim: answering them is **your** job (see "Result triage").

## Two modes: never mix them

**Maintenance pass**: bounded, mechanical, no product judgment.

- Push latest branch tip if behind
- Lint changed files
- Prune merged worktrees, `[gone]` branches
- Tick PLAN.md tasks completed by recent commits
- Run tests on current HEAD

**Feature pass**: PLAN-driven, may require interpretation.

- Implement an unchecked PLAN.md item
- Fix a reported bug
- Refactor a module

A feature pass needs the triage gate and user pre-approval below. A maintenance pass needs neither: bounded tasks just run, and breadcrumbs prevent re-runs. **A maintenance task that suddenly needs a product call is a leaky abstraction**: stop, demote it to a feature task, and run it through the feature gate.

## Wide orchestrator sessions (only when the owner asks)

When the owner asks for a wide, go-wide or single-orchestrator session, one session runs every goal so he gets one stream of questions. It narrows by itself: inherited handoff steps, his live thread and unmeasured scope all pull toward one goal. **REQUIRED:** read `references/wide-session.md` at session start and keep its coverage table all session. Without that request, stay focused on the task at hand.

## Pre-dispatch triage (feature mode)

Before spawning anything, answer four questions per candidate task:

1. **Is the scope crisp?** Does the PLAN bullet name a specific file/feature, or is it an aspiration ("improve UX")?
2. **Are there hidden coupling questions?** Spend 2-3 minutes reading the surrounding code. If one field or function is load-bearing across many files (a "filename" column that is a lookup key in five other modules), the task is not bounded.
3. **Would a human need to make a product call mid-implementation?** "Should rename touch disk?" "Which interpretation of this note?" If yes, no agent should be touching it.
4. **Is the test surface trustworthy?** Tests-pass != correct-behavior when the task is about semantics rather than mechanics.

### Decision

- **Green** (all four pass) -> eligible for dispatch.
- **Yellow** (one concern) -> eligible, but the brief must include "stop and report if you hit X."
- **Red** (two+ concerns, or product call required) -> **drop from the dispatch list** and give the user a handoff prompt (below).

Triage runs **before** the user pre-approval step, so the user never evaluates red tasks.

### Red flag handoff format

When refusing to dispatch, give the user a paste-ready way to start a new session:

```text
This task needs supervised work in a fresh session. Try:

  cd <absolute path to repo>
  <start a fresh agent session in your harness>

Then paste:

> Working in <project>. Task: <PLAN line, verbatim>.
> Before implementing, investigate: <specific files / functions / db columns>.
> The ambiguity is: <concrete question>.
> Ask the user before writing code.
```

## User pre-approval (feature pass only)

After triage and **before dispatching**, present the shortlist and wait for approval. The user catches bad tasks you *can't* see: recent decisions, in-flight refactors, "that area is weedy".

```text
About to dispatch N agents in parallel. Approve?

  # | Project    | Task                                | Risk
  --|------------|-------------------------------------|------
  1 | webapp     | Search/filter (PLAN.md:55)          | green
  2 | myrepo     | Edit model filename (PLAN.md:676)   | yellow
  3 | game-proto | Graceful shutdown (PLAN.md:48)      | green

Yellow notes:
  2: "filename" looks like a label, haven't verified it isn't
     load-bearing. Agent will stop and report if it hits coupling.

Reply: "go", "skip N", "all but N", or ask about any task.
```

Required elements:

- **PLAN.md line numbers** so the user can jump to source.
- **Risk color** (green/yellow; reds are already filtered out).
- **One-line "what worried me"** for every yellow. If you can't articulate it, you haven't read enough code to dispatch responsibly: read more.
- **Shorthand response format** so approval is a 2-second decision.

### When to skip the prompt

- **Maintenance pass**: just go.
- **User explicitly said "just go"** in this session or in AGENTS.md (or the project's agent instructions file).

Feature passes always prompt, even when everything looks green.

## Briefing additions for fleet work

On top of the parent skill's prompt structure, every fleet brief must include:

- **Sync before starting**: agent runs `git pull --ff-only` and `git push` (if upstream exists and local is ahead) **before touching code**. If pull is non-fast-forward or push is rejected, STOP and report; do not force, rebase, or merge without orchestrator instruction.
- **Absolute repo path** (`C:\Users\user\<project>`): agents inherit the orchestrator's cwd, not the task's.
- **One-sentence project description**, or "read AGENTS.md in this directory before starting."
- **Verbatim PLAN.md line + line number** being implemented.
- **Specific file paths you've already identified** during triage.
- **Pre-answered ambiguity**: for each yellow concern, say what to do if the agent hits it.
- **Permission boundary**: "if Edit/Write is denied for files under `<repo path>`, STOP immediately and report it as a permission issue. Do not work around."
- **Hard prohibitions**: "Do NOT commit. Do NOT push. Leave changes in the working tree." No-commit is the fleet default; the orchestrator commits after review. If implementers should instead commit to isolated branches (the review-in-parallel-pipelines pattern), say so explicitly. Either way, nothing merges or pushes without orchestrator review.
- **Boundary checklist (feature lanes)**: name the cases the new code must handle or explicitly reject: invalid input, I/O failure, cancellation, disposal of what it owns, and options that contradict each other. The report says where each is handled or tested.
- **Existing operation first**: before adding a helper, parser, reader or formatter, the lane greps for the existing operation, and the report names why a second path is necessary (or that it reused the first).
- **Concise report**: files changed (one-line summary each), test results, anything needing human review.
- **Close-out findings section**: a distinct "non-obvious durable findings" section (environment gotchas, stale refs, wrong assumptions in docs/specs, anything the next agent would waste an hour rediscovering); "None" is valid. Subagents do NOT write memory files (parallel writers race, duplicate, and lack curation context); the **orchestrator** curates worthwhile findings into memory after result triage. Without this line, discoveries die in the transcript: subagent sessions have no /wrap step.

## Model routing

- **The orchestrator seat is the premium-tier model**: reserve it for judgment (triage, briefs, synthesis, and any delicate or irreversible step such as live-system changes, destructive git, cross-repo merges).
- **Worker lanes default to the mid-tier model**, not just for search and mechanical work: a well-specified feature, a multi-file refactor or a test-writing lane belongs there when the brief is concrete.
- **Tiers are cross-provider.** Each harness maps a tier to its own concrete model (including local models). Keep briefs and routing in tier terms; the tier-to-model table and provider-pool economics (e.g. an effectively unmetered provider is the right home for sustained-volume lanes) belong in the harness's rules/memory layer, not the brief.
- **Pass an explicit model on every dispatch call.** Omission inherits the orchestrator's model and silently burns the pricier tier.
- **Delegate inline grunt work.** Log forensics, fan-out searches, report/XML crunching and mechanical multi-file edits are worker-lane tasks even mid-triage or mid-review; "it's quick, I'll just do it here" is the failure mode.
- **Escalate a single lane to premium only when triage calls for it**: ambiguous architecture, an embedded product call, or a delicate live-system/git step that can't be pre-answered in the brief. Escalate the lane, not the fleet.

## Long-running external processes (batch test suites, builds)

A brief that includes a run longer than one tool call (Unity batch suites, full builds: often 10-40 min) must spell out the wait pattern, or the agent will strand itself:

- **The failure mode**: the agent detaches the process (a foreground call would time out), then STOPS its turn "waiting for the notification." A raw detached OS process is not harness-tracked, so nothing re-invokes the agent, and its stop surfaces to the orchestrator as `completed` with a non-result ("Still running... pausing").
- **Brief the fix verbatim**: "wrap launch + wait + result-parse in ONE tracked background Bash (`run_in_background`) that exits only when the run is done - wait on the pid or until the results file exists, and put a hard timeout on the run itself (e.g. `timeout 3600 <cmd>`) so a hang can't strand you. Its exit re-invokes you exactly once. Never detach a process and stop your turn to 'wait'." Chained sub-cap foreground polls are an acceptable fallback.
- **Route the artifacts too.** Every log and result file goes to a gitignored directory inside the lane's own worktree, with a timestamp in the filename. Default log paths and fixed filenames make parallel lanes collide, clobber the previous run you still need to compare against, and dirty `git status` for the reviewer.
- **Orchestrator backstop**: when a lane stops with "waiting...", don't trust `completed` status; read the result text. Verify the process state yourself (pgrep, lockfile, log mtime) and arm your own watcher (`while kill -0 <pid>; do sleep 30; done` in a tracked background Bash) so you get re-invoked. A log that hasn't grown in an hour with the process alive is a HUNG run: read the log tail for the culprit (often an async op nothing pumps in batch mode), kill it, clear any shared lock, and send the diagnosis back to the agent.

**Symptom you missed this**: repeated completion notifications from one agent whose "result" is a status update, each needing a manual nudge; or a shared test-pool lock held for hours by a run whose log went quiet.

## Verification in lanes (measured 2026-09-15)

Why: seven lanes ran every one of 347 test and lint calls in the foreground, many of them re-runs just to read other output, and spent about half their wall clock blocked. Every brief that includes tests or gates must say:

- **Background anything over ~30 s against an unchanged snapshot**: `run_in_background`, output teed to a timestamped file in the lane's scratch dir. Meanwhile the lane may read docs, inspect logs or plan, but must NOT edit tested source files or configuration (that invalidates results and creates mixed-state diagnostics). Never re-run a suite to see more of its output; read the teed file.
- **Iterate on targeted tests, verify whole once.** While fixing: the failing files or `-k` selections (`-n auto` where the package's config allows). At the end: ONE whole-suite run with coverage and ONE aislop pass against the final, unchanged snapshot. Cap fix-and-rerun at three rounds, then report (or commit to an isolated branch if briefed) with remaining failures listed under "Known gaps"; the orchestrator reviews before any commit, push, or PR, and the orchestrator or the crew's iterate takes it from there.
- **Let CI run the repo-wide pass when configured.** When the target repository runs an equivalent CI workflow or preflight runner on push, a lane runs the 10 to 25 minute `--changed-from` / `--all` preflight only when the brief says the change touches `ci/` or `tools/` and the orchestrator wants the answer before push. Without equivalent CI push checks (local-only or arbitrary fleet projects), the brief must require local repo-wide verification before the orchestrator integrates.
- **Split implementer and verifier for big repairs.** The implementer reports (or commits to its isolated branch if briefed) once targeted tests pass; the orchestrator reviews the diff and dispatches a separate mid-tier verifier lane to run the whole suite, aislop and gates in one pass in its own worktree on that base. The implementer never blocks on a full run. Nothing merges or pushes without orchestrator review.
- **Coverage floors are not the lane's job to close blind.** A salvage or repair lane stops at 99% with the uncovered lines listed in its report (the orchestrator puts them under "Known gaps" in the PR body after review); closing the gap is a bounded follow-up lane or the crew's iterate.

**Symptom you missed this**: a lane report with a tool count in the hundreds and the same suite command back to back, or a lane "verifying" for an hour with no progress or report.

## Pre-flight: check target repos for parallel sessions

**Fleet-wide first**: `project-tracker list --json` enumerates targetable repos; `project-tracker find-dirty --json` shows which already have uncommitted changes. Without project-tracker, ask the user which repositories to target. Do not substitute a recursive filesystem scan: an unbounded walk is a hazard, and it still wouldn't say which checkouts the user counts as the fleet. Either way, compute dirtiness per repo with `git -C <repo> status --porcelain`.

**Per target repo**, before dispatching into it: if the `project-lock` skill is installed, it is the authoritative check. Run its `check <repo>` command (its SKILL.md documents the script location and invocation) and follow its check/acquire/advice protocol (wait, use a worktree, or proceed).

Without `project-lock`, run these and read the output:

```text
git -C <repo> status
git -C <repo> worktree list
git -C <repo> stash list
```

Signs of an active parallel session: uncommitted changes you didn't make, worktrees under `.worktrees/` (or any other non-main worktree), or named stashes from another session.

Either way, on a conflict **pre-bake an isolated worktree from HEAD** before dispatching:

```text
git -C <repo> worktree add <repo>/.worktrees/orchestrator-<task> -b agent/<task> HEAD
```

Pass that path in the brief, and tell the agent to `cd` into it and, if `project-lock` is installed, acquire the lock **in that worktree** (locks are per-worktree-root) before writing. Do NOT dispatch into the main worktree of a repo where another session is active: even on a different branch, the working tree is shared on disk and uncommitted changes collide.

Pre-baking is cheap (~100ms per repo). When in doubt, do it. Cleanup after merging: `git -C <repo> worktree remove <path>` and `git -C <repo> branch -d agent/<task>` (or `-D` if discarded).

**Symptom you missed this check**: your agent reports an Edit denial on a file another agent modified in a different worktree, OR post-dispatch `git status` shows files you don't recognize alongside your agent's edits.

## Worktree hygiene + base verification (any worktree fan-out, intra- or cross-repo)

`isolation: "worktree"` does NOT branch from your checked-out HEAD (verified 2026-07-01): auto-created worktrees branch from **origin/main**, the remote-tracking default branch, which may be stale and never contains unmerged feature-branch work.

Before ANY worktree fan-out:

1. **Hygiene pass.** `git worktree list` + `git worktree prune`. Remove leftover `agent-*` / task worktrees from dead sessions (check `git -C <wt> status` for uncommitted work first). `git fetch` so remote-tracking refs, including auto-isolation's base, are current.
2. **Choose the base explicitly.** If the work builds on anything other than fresh origin/main (feature branch, unpushed commits, pinned SHA), do NOT rely on `isolation: "worktree"`. Pre-bake: `git worktree add .worktrees/<task> -b <branch> <sha>` (adjust the path to your harness's convention), then dispatch WITHOUT the isolation option and pass the worktree path in the brief.
3. **Verify base after creation, before work starts.** Every worktree, auto or pre-baked: `git rev-parse HEAD` must equal the intended base SHA. For auto-created worktrees you can't inspect pre-dispatch, put it in the brief verbatim: "FIRST ACTION: confirm `git rev-parse HEAD` prints `<full sha>`; on mismatch STOP and report. Do not merge, rebase, or reset to self-correct."

**Symptom you missed this check**: agents report that files or functions named in the brief "don't exist in this checkout", or a returned diff re-implements work already on the real base.

## Persistent warm worktree pools (projects with costly first-build state)

Some projects carry per-checkout build state that costs 5-30 minutes to populate from cold (`node_modules`, a Rust `target/`, ccache or Gradle cache, a game engine's imported-asset database). A fresh worktree per agent pays that once per agent, dwarfing any parallelism gain, so on those projects do **not** use `isolation: "worktree"`.

Instead, pre-provision a small pool of long-lived worktrees, each keeping its own warm state, and have each agent check out its branch in an assigned slot:

```text
<repo>/
+-- <main checkout>      <- the user's, warm
+-- .worktrees/pool1/    <- pool slot, warm
+-- .worktrees/pool2/    <- pool slot, warm
```

Create each slot once with `git worktree add`, build it once, reuse it across sessions. The agent runs `git fetch` and checks out its branch there, and the incremental build touches only what changed.

**Rules for the pool:**

- **One agent per slot at a time.** Many toolchains take an exclusive per-checkout lock and fail hard on a second process; even otherwise, two lanes in one tree collide.
- **Reset and clean the slot before checking out a new branch** (`git reset --hard && git clean -fd`), so leftovers can't leak into the lane's diff. Do not add `-x`: it deletes the ignored build cache the pool exists to preserve.
- **Do not delete the slots between sessions.**
- **Base verification still applies.** The prep checkout sets the lane's base: `git rev-parse HEAD` in the slot must equal the intended base SHA before work starts.
- **Only plans that branch into independent tasks benefit.** If task N+1 consumes symbols task N defines, run them sequentially in one slot.

### Reserving a slot

Slots are shared across sessions, so claim one with a reservation marker before doing anything in it. The marker is the baseline mechanism and a complete protocol on its own (survey, claim, prep, release). With `project-lock` installed, layer it on: `.worktree-reserved` is an advisory sticky note ("this slot is spoken for") that survives across sessions, while `project-lock` is write coordination other agents' tooling checks. A slot can carry a stale marker with no lock, but when a lock exists, the lock, not the marker, decides whether it is safe to write.

1. **Survey.** `git worktree list` to enumerate slots. For each, check `<slot>/.worktree-reserved`; if present, read `reserved-by`, `reserved-at` and whether it is past its `stale-after` window; also read `git -C <slot> status -sb`. A slot is free if there is no marker, or the marker is past `stale-after` with no live owner (see reaping below), **and** the working tree is clean. With `project-lock`, also run `check <slot>`; a locked slot is not free even without a marker. Detached HEAD at an older commit is the pool's resting state.
2. **Claim.** Write `<slot>/.worktree-reserved` with content, not a bare touch:

   ```text
   worktree pool-slot reservation
   reserved-by: <agent harness and session id, e.g. "opencode session 7f3a9c12">
   reserved-at: <ISO 8601 UTC timestamp, e.g. 2026-08-04T21:40:00Z>
   branch: <branch about to be checked out>
   task: <plan/task reference>
   stale-after: 24h - if this is older and the owning session is gone, it is safe to delete
   ```

   `reserved-by` is any harness name plus session or instance id (`claude-code session 83c40206`), or `user@host` for a manual reservation. `reserved-at` is always ISO 8601 UTC `YYYY-MM-DDTHH:MM:SSZ`, so markers compare across time zones. The file is never staged or committed (add `.worktree-reserved` to `.git/info/exclude` if not globally ignored). Claiming doesn't touch tracked files, so it may precede or happen without a lock.
3. **Lock (only if `project-lock` is installed).** Acquire the lock on the slot path, with a reason and a duration estimate, before step 4 mutates the slot. A lock's jurisdiction is the nearest enclosing Git worktree, so each slot needs its own; locking the repo root or a sibling slot does nothing for this one.
4. **Prep** (the first step that mutates the slot). In the slot: `git fetch && git reset --hard && git clean -fd`, then `git checkout -B <branch> <base>`. Verify the base as above.
5. **Release.** When the work is merged or abandoned: release the lock first if held, then delete `.worktree-reserved` and reset the slot to a clean detached state at the default branch. When handing a branch off mid-stream, leave the marker (renewing or releasing the lock per the handoff) and update its `reserved-by` / `reserved-at` / `task` fields to describe the handoff.

**Reaping a stale marker.** A marker older than its `stale-after` (default 24h), with no activity on its `branch` and no live `project-lock` on the slot (or no `project-lock` installed), belongs to a session that is probably gone. Delete it and treat the slot as free, but flag the reap to the user before overwriting the slot's working tree.

## Cross-repo dispatch mechanics

Three specifics beyond the parent skill:

- **One repo per agent, and one *session* per repo.** Two agents in one repo (or an agent plus an active session) collide unless you pre-bake separate worktrees (see Pre-flight). Different repos with no parallel sessions are isolated automatically.
- **`isolation: "worktree"` is intra-repo only.** It worktrees the *orchestrator's* repo, not the target. Cross-repo: pre-bake via `git -C <target> worktree add ...` and pass the path in the brief.
- **Verify worktree isolation took.** If you requested `isolation: "worktree"` and the result has no `worktreePath`, isolation silently failed and the agent worked on the parent tree. Assume cross-contamination and investigate before dispatching more. When it did take, still verify the BASE (see "Worktree hygiene + base verification" above).

## Result triage (the part the parent skill doesn't cover)

Across repos, agents often return "needs human review" items that are answerable from the code. **Do not** forward open questions to the user. Instead:

1. For each item, decide whether you can answer it by reading code.
2. Read the relevant files, git history and adjacent features; trace data flow. The answer is usually in code the agent didn't read because you didn't tell it to.
3. Form a recommendation backed by evidence (concrete `file:line` references).
4. Apply the answer yourself, or surface it **with your recommendation and the evidence**, not as a raw open question.

Bubble up only when:

- it is genuinely a product call (only they know which interpretation they meant), or
- two interpretations are equally plausible after investigation, or
- the fix requires a destructive action you need authorization for.

Format:
> The agent asked X. I read `file.py:142` and `other.py:88` - Y is true, so option (b) is the right read. **Recommend**: revert and reissue with scope (b). Confirm?

## Maintenance breadcrumbs

Each repo's maintenance state lives in `.maintenance.json`, which is **tracked**, not gitignored: it records which findings were actioned and which deliberately rejected, and nothing regenerates that. The machine-wide excludes file ignores it, so a compliant repo's `.gitignore` carries an explicit `!.maintenance.json` negation (see `project-maintenance`'s `references/cross-project-config.md`, "Safe git clean + post-clean init"). CLI queries:

- `project-tracker maintenance state <name> --json`: read one project's breadcrumbs
- `project-tracker find-stale-maintenance --task <task_name> --json`: find projects where a task is stale

To compute staleness yourself, enumerate repos with `project-tracker list --json` or use the ones the user named, read each `.maintenance.json`, and compare with git, e.g. `git rev-list <last_run_commit>..HEAD --count`.

Format (full schema in `references/maintenance-format.md`):

```json
{
  "version": 1,
  "tasks": {
    "push-latest": {
      "kind": "per-commit",
      "last_run_commit": "<full-sha>",
      "last_run": "2026-04-06T14:23:11Z",
      "status": "clean"
    },
    "stale-worktrees": {
      "kind": "time-based",
      "last_run": "2026-04-06T14:23:11Z",
      "interval_days": 30,
      "status": "clean"
    }
  }
}
```

**Staleness rules** (enforced by project-tracker):

- `per-commit` -> stale when `last_run_commit != git rev-parse HEAD`
- `time-based` -> stale when `now - last_run > interval_days`
- no `kind` (older `maintenance record` entries) -> stale when the newest `runs[].timestamp` is older than `interval_days` (default 30), or no run has a valid timestamp; `last_run` is ignored
- `status: "failed"` at the **same** HEAD is **not** stale: it would fail again. Wait for HEAD to move.

**Runner contract:**

1. Read state with `project-tracker maintenance state <name> --json` or from disk.
2. Skip if `is_task_stale` returns False.
3. Do the work.
4. Write the entry with `kind` (`per-commit` or `time-based`), `status`, `last_run`, and either `last_run_commit` (per-commit) or `interval_days` (time-based; without it the entry is always stale). Persist with `project_tracker.scanner.maintenance.write_maintenance_state`, then `git add .maintenance.json`. The helper leaves `.gitignore` alone, so `.gitignore` must have an effective `!.maintenance.json` negation: if it lacks one or a later bare `.maintenance.json` rule overrides it, add the negation (or remove the later bare rule) before calling the helper, and stage `.gitignore` too. Without project-tracker, skip the helper: write the JSON directly, apply the same `.gitignore` rule, and `git add .maintenance.json` (plus `.gitignore` if edited).
5. Never delete entries; overwrite in place.

## Workflows

### Maintenance pass

```text
1. project-tracker find-stale-maintenance --task push-latest --json
   -> [{"name": "myrepo", "location_path": "...", "stale_tasks": ["push-latest"]},
       {"name": "site", ...}]             # other repos clean, skipped
2. For each stale project:
   - cd into repo
   - run the operation
   - update .maintenance.json on success or failure
3. Report: "pushed 1/2, site failed (no upstream)"
```

A re-run minutes later does not list `site` again until its HEAD moves.

### Feature pass

```text
1. Identify candidate tasks: project-tracker list --json to enumerate the fleet
   (without project-tracker installed, work from the repositories the user names),
   then read PLAN.md from each candidate project.
2. Triage each (the four questions above). Drop reds, produce handoff prompts.
3. Present green/yellow shortlist to the user. Wait for approval.
4. For approved tasks: write rich briefs with pre-answered ambiguities.
5. Dispatch all approved agents in ONE message (per parent skill).
   One agent per repo.
6. When they return, triage results yourself before reporting.
7. For each "needs review" item: investigate, recommend, then ask.
8. Present final summary as a per-project status table.
```

## Cross-repo permission notes

- Subagents inherit this session's directory permissions, not the orchestrator's cwd.
- A sibling repo outside the allowed list causes Edit/Write denials; the brief tells the agent to STOP on denial, not work around.
- The user can grant access up front with `/add-dir <path>` or a directory-permission allowlist in the agent's settings (naming and location vary by harness).
- **Bash commands run with full user privileges regardless of `--add-dir`**: the directory sandbox only covers file tools.
- Sibling-repo access often just works when settings allow a parent directory. Don't assume and don't over-engineer: surface denials if they happen.

## Anti-patterns specific to fleet work

In addition to the parent skill's:

- Dispatching a feature pass without showing the user the shortlist first.
- Spawning a subagent for a task whose surrounding code you haven't read.
- Forwarding agent open questions to the user verbatim.
- Mixing maintenance and feature tasks in one pass.
- A fresh worktree per agent on a project with a half-hour first build, instead of a warm pool slot.
- Using `isolation: "worktree"` for cross-repo parallelism.
- Dispatching into a repo without checking `git worktree list` and `git status` first.
- Letting an agent commit/push without orchestrator review.
- Trusting "all tests pass" as proof of correctness for semantic changes.
- Re-running maintenance on projects unchanged since their last clean run.
- A yellow risk note that can't say exactly what worried you.
- In a wide session, spending every turn on the owner's live topic while no lanes run on the other goals.
