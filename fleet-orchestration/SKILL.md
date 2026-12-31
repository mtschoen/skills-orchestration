---
name: fleet-orchestration
description: "Use when dispatching across many local repos, planning fleet work with project-tracker, reserving/releasing warm worktree pool slots for costly builds, or the owner asks for a wide, go-wide or single-orchestrator session. Coordinates dispatch. Requires superpowers (project-tracker for fleet)."
---

# Fleet Orchestration

## When to use

- Dispatch across the user's local repositories for features, maintenance or investigation: 'spawn agents to fix X across all my projects', 'run a maintenance pass', 'work on tasks from several repos at once'.
- Reserve or release a persistent warm worktree slot for expensive first builds (large node_modules, Rust target/, populated ccache, game engine asset database).
- Plan multi-repo work with project-tracker CLI commands such as `list`, `find-dirty` and `find-stale-maintenance`.
- Run every goal at once at the owner's request (see "Wide orchestrator sessions" below).

## Relationship to `superpowers:dispatching-parallel-agents`

**Read `superpowers:dispatching-parallel-agents` first.** Inherit its rules for independent domains, briefing, mistakes and verification. This skill adds coordination across one user's repositories.

| Concern | Parent skill | This skill |
|---|---|---|
| When to parallelize | yes | inherits |
| Agent prompt structure | yes | inherits, adds repo-specific must-includes |
| One codebase, multiple bugs | yes | - |
| Multiple repos, one task each | - | yes |
| Pre-dispatch task selection / triage | - | yes |
| User pre-approval shortlist | - | yes |
| Result triage (orchestrator answers questions) | - | yes |
| Maintenance vs feature dual mode | - | yes |
| Maintenance breadcrumbs (`.maintenance.json`) | - | yes |
| Cross-repo permission inheritance | - | yes |
| Worktree isolation is intra-repo only | - | yes |

For 3 unrelated test failures in **one** project, use the parent alone. For PLAN.md tasks across **N** projects, use both.

## Requirements

Install the superpowers plugin with [`superpowers:dispatching-parallel-agents`](https://github.com/mtschoen/superpowers) first. No standalone fallback.

Parallel SDD assumes the fork at <https://github.com/mtschoen/superpowers>, which changes dispatch and plan/spec handling. Official superpowers 6.2.0 forbids parallel implementation subagents; the fork's subagent-driven-development adds Parallel Dispatch (Worktree Isolation).

Only fleet-wide enumeration requires the [project-tracker](https://github.com/mtschoen/schoen-lab) CLI. Without it, use the repositories the user names.

## Overview

As orchestrator, select tasks and agents, obtain approval, review and integrate results, and answer agents' questions from code, git history and the data model before reporting.

## Two modes: never mix them

**Maintenance pass**: bounded, mechanical, no product judgment. Skip triage and pre-approval; use breadcrumbs to prevent reruns.

- Push existing branch tip when local is ahead of the freshly fetched upstream (orchestrator-owned; never force-push or mix with unreviewed edits)
- Lint changed files
- Prune merged worktrees, `[gone]` branches
- Tick PLAN.md tasks completed by recent commits
- Run tests on current HEAD

**Feature pass**: PLAN-driven, requires triage and user pre-approval. If maintenance needs a product call, stop and put that task through the feature gate.

- Implement an unchecked PLAN.md item
- Fix a reported bug
- Refactor a module

## Wide orchestrator sessions (only when the owner asks)

Only when the owner requests a wide, go-wide or single-orchestrator session, run all goals concurrently in one session with one question stream. **Read `references/wide-session.md` at session start and maintain its coverage table throughout** so the handoff or live thread doesn't crowd out other goals. Otherwise stay focused.

## Pre-dispatch triage (feature mode)

Before user approval or spawning anything, check each candidate:

1. **Scope:** Does the PLAN bullet name a file/feature or just an aspiration ("improve UX")?
2. **Coupling:** Spend 2-3 minutes reading surrounding code. A field/function essential across many files makes the task unbounded (e.g. a "filename" column looks like a label but keys lookups in five other modules).
3. **Product judgment:** Would a human need to decide "Should rename touch disk?" or "Which interpretation of this note?" mid-implementation? If so, don't dispatch.
4. **Tests:** Can they establish correctness? Passing tests alone don't prove semantics.

### Decision

- **Green** (all four pass) -> eligible.
- **Yellow** (one concern) -> eligible; brief must include "stop and report if you hit X."
- **Red** (two+ concerns, or product call required) -> **exclude from dispatch and shortlist**. Give the user a handoff prompt.

### Red flag handoff format

For each refusal, provide this paste-ready handoff:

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

After triage, show this compact shortlist and **wait for approval before dispatch**. The user may know of decisions or in-flight refactors absent from git.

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

Include PLAN.md line numbers, risk color (green/yellow only), one line on "what worried me" per yellow, and shorthand replies for a 2-second decision. Can't name the concern? Read more code.

### When to skip the prompt

- Maintenance pass.
- User explicitly said "just go" this session, in AGENTS.md or in the project's agent instructions file.

Always prompt for features, even if all green.

## Briefing additions for fleet work

Add to every parent-skill brief:

- **Sync before code** to avoid stale work: on a tracking checkout, always run `git pull --ff-only` before editing, even if local refs look synced or ahead. STOP and report if the pull fails; after success, leave any ahead commits unpushed and note them in the report. The orchestrator owns pushes; implementer lanes never push. In a pinned-SHA worktree, verify `git rev-parse HEAD` per "Worktree hygiene + base verification" without pulling, pushing, merging, rebasing, or resetting. No force, rebase, or merge without orchestrator instruction.
- **Absolute repo path** (`C:\Users\user\<project>`): agents inherit the orchestrator's cwd.
- **Workspace and toolchain (REQUIRED, filled in every brief, including read-only builds and throwaway clones):**

  ```text
  Workspace: <absolute path of a worktree directory, ~/<repo>-worktrees/<task>> - checkout or clone, build output
  Toolchain: <installed or shared location, else one shared cache outside temp> - used in place by every lane
  Scratchpad: small throwaway files only - logs, teed output, notes, short scripts
  ```

  A pre-baked or pool-slot path also fills `Workspace`. These lines override a harness instruction to put all temporary files in the session scratchpad: a throwaway checkout, SDK download or build tree there or in any temp directory piles up gigabytes that nothing cleans, worktree tooling never sees and a reboot wipes.
- **One-sentence project description** or "read AGENTS.md in this directory before starting."
- **Verbatim PLAN.md line + line number** to implement and specific file paths identified in triage.
- **Yellow concerns:** specify what to do if encountered.
- **Permission boundary**: "if Edit/Write is denied for files under `<repo path>`, STOP immediately and report it as a permission issue. Do not work around."
- **Default (working-tree handoff)**: "Do NOT commit. Do NOT push. Leave changes in the working tree." The orchestrator reviews before committing, merging, pushing, or opening a PR. In explicitly briefed isolated-branch mode (`review-in-parallel-pipelines` pattern), the lane may commit only to its own assigned isolated branch before review; shared-branch commits, merges, pushes, and PRs remain orchestrator-owned and wait for orchestrator review.
- **Feature boundaries:** name cases to handle or explicitly reject: invalid input, I/O failure, cancellation, disposal of owned resources and contradictory options. Report where each is handled or tested.
- **Reuse:** grep for the operation before adding a helper, parser, reader or formatter. Report reuse or justify a second path.
- **Concise report:** files changed (one line each), test results and anything needing human review.
- **Close-out:** require a distinct "non-obvious durable findings" section for environment gotchas, stale refs, wrong doc/spec assumptions or anything costing the next agent an hour to rediscover. "None" is valid. Subagents have no /wrap and must NOT write memory files: parallel writers race and duplicate work. The orchestrator curates findings into memory after triage.

## Model routing

- **Premium orchestrator:** reserve for triage, briefs, synthesis and delicate or irreversible work (live systems, destructive git, cross-repo merges).
- **Mid-tier workers by default:** include well-specified features, multi-file refactors and tests alongside search and mechanical work.
- **Route and brief by capability tier**, not vendor. Each harness maps premium and mid to concrete models (Opus-class and Sonnet-class equivalents, including local). Keep mappings and pool economics in harness rules/memory, not briefs; prefer effectively unmetered pools for sustained volume.
- **Pass an explicit model on every dispatch call** to avoid silently inheriting the scarcer, pricier orchestrator model.
- **Delegate even quick mechanical work** during triage and review: log forensics, fan-out searches, report/XML analysis and mechanical multi-file edits.
- **Escalate one lane, never the fleet**, only when triage warrants premium: ambiguous architecture, embedded product call or delicate live-system/git step the brief can't settle (see Pre-dispatch triage).

## Long-running external processes (batch test suites, builds)

For runs exceeding one tool call (Unity batch suites or full builds, often 10-40 min on slow hardware), specify how to wait. Foreground calls time out; unlike top-level task notifications, a raw detached process never wakes a stopped agent, which appears `completed` with "Still running... pausing".

- **Brief the fix verbatim**: "wrap launch + wait + result-parse in ONE tracked background Bash (`run_in_background`) that exits only when the run is done - wait on the pid or until the results file exists, and put a hard timeout on the run itself (e.g. `timeout 3600 <cmd>`) so a hang can't strand you. Its exit re-invokes you exactly once. Never detach a process and stop your turn to 'wait'." Chained sub-cap foreground polls are an acceptable fallback.
- **Artifacts:** timestamp every log and result filename in a gitignored directory inside the lane's own worktree. Fixed names and default paths risk collisions, lost comparisons and dirty `git status`.
- **Orchestrator backstop:** read result text despite `completed`. If stopped at "waiting...", verify state (pgrep, lockfile, log mtime) and set a tracked background Bash watcher (`while kill -0 <pid>; do sleep 30; done`) to wake you to nudge or intervene. Live process but no log growth for an hour means HUNG: read the tail (often an unpumped batch-mode async operation), kill it, clear any shared lock and send the diagnosis to the agent - don't wait it out.

**Symptom you missed this**: repeated completion notifications from the same agent whose "result" is a status update, each needing a manual nudge; or a shared test-pool lock held for hours by a run whose log went quiet.

## Verification in lanes (measured 2026-09-15)

Seven repair/salvage lanes ran 347 pytest, preflight and aislop calls, all foreground. One reran a 3-minute suite five times to `grep` different output, another the package suite 16 times for coverage. About half the time was blocked and half the checks were re-reads. Every test/gate brief must specify:

- **Background checks over ~30 s:** use `run_in_background` and tee to timestamped scratchpad files (output only; checkouts and builds stay in `Workspace`). Read docs or previous logs or plan ahead; never edit tested source or configuration during verification (mixed results). Read saved output instead of rerunning.
- **Target failures** by file or `-k` (`-n auto` where configured to allow it). On the final unchanged snapshot run ONE whole suite with coverage and ONE aislop pass. After at most three fix-and-rerun rounds, report (or commit to an isolated branch if briefed), listing remaining failures under "Known gaps" in the final report. The orchestrator reviews before committing working-tree changes and before any shared-branch commit, merge, push, or PR (including from an explicitly briefed isolated branch); the orchestrator or crew's iterate takes over.
- **Repo-wide preflight:** let equivalent push CI or preflight run `--changed-from` / `--all` (10 to 25 minutes). With such CI, run locally only if the brief says the change touches `ci/` or `tools/` and the orchestrator needs pre-push results. Without equivalent push checks (e.g. local-only repos), the brief must require repo-wide local verification before integration.
- **Big repairs:** implementer reports (or commits to its isolated branch if briefed) at targeted green, never waits for a full run. Orchestrator reviews the diff and sends a separate mid-tier verifier to its own worktree on that base for one pass of the whole suite, aislop and gates. Review before committing working-tree changes and before any merge, push, or PR.
- **Salvage or repair:** stop at 99% coverage and report uncovered lines for the orchestrator's reviewed PR body under "Known gaps". Leave the gap to a bounded follow-up lane or crew's iterate rather than spending an hour writing tests for code branches the lane did not write.

**Symptom you missed this**: a lane report whose tool count is in the hundreds with the same suite command repeated back to back, or a lane that has been "verifying" for an hour with no progress or report.

## Pre-flight: check target repos for parallel sessions

**Fleet first:** before touching anything, enumerate with `project-tracker list --json` and check existing changes with `project-tracker find-dirty --json`. Without project-tracker, ask for target repos. Never substitute a recursive filesystem scan: unbounded walks are hazardous and can't establish fleet membership.

**Per-repo inventory (both installations):** run and read in every target repo:

```text
git -C <repo> status --porcelain
git -C <repo> worktree list
```

Both always run: `project-lock` does not represent humans or uncoordinated edits, and `check <repo>` inspects only `<repo>` plus locked nested descendants under `<repo>/`, not unlocked worktrees, warm pool slots or linked worktrees outside `<repo>/`.

- **With `project-lock` installed:** also run `check <repo>` per `project-lock/SKILL.md` (authoritative for agent locks on `<repo>`; run `check <wt>` to inspect a linked worktree's lock state).
- **Without `project-lock` installed:** also run `git -C <repo> stash list` as an extra ad hoc parallel-session signal.

**Decide (wait, proceed, escalate or isolate):**

- **With `project-lock`, `check <repo>` is `LOCKED` (exit `3`):** follow its advice:
  - **`wait`** (`wait for this worktree` / `wait, then check again`): **wait** by running `project-lock`'s `wait <repo> --timeout 5m` (or work on other repos / unrelated read-only work and re-check `<repo>`). Never bypass `wait` advice by pre-baking. Once `FREE` (with no unexpected dirty files), proceed in `<repo>` and acquire `project-lock` before writes. On timeout, re-check the updated advice before isolating or escalating.
  - **`worktree`** (`use a separate worktree`): **isolate** (pre-bake from `HEAD`, or reserve a warm pool slot for costly first builds).
  - **`overdue` or initializing/damaged lock:** `<repo>` is **not** free; never dispatch into `<repo>` and never force-clear on expiry alone. For initializing/damaged metadata, wait and inspect manually. For `overdue`, contact the owner or ask the user (force-clear only after independent abandonment verification per `project-lock/SKILL.md`); if the task is independent of the held checkout and does not need its uncommitted state, you may isolate in a pre-baked worktree from `HEAD` while leaving the overdue checkout untouched.
- **With `project-lock`, `check <repo>` is `FREE` (exit `0`):**
  - **Unexpected uncommitted changes** in `git status --porcelain`: treat `<repo>` as held by a human or uncoordinated session. Do not dispatch into `<repo>`; **isolate** from `HEAD` (or ask the user first if the task must run in the main checkout).
  - **Existing linked worktree(s)** in `git worktree list` (or `related: nested` locks from `check <repo>`): inspect their paths and branches so you never reuse an active worktree, collide on a checked-out branch or run subtree-wide commands into a locked nested worktree. If `<repo>` itself is clean, unlocked and free of human activity (and you are dispatching one lane for this repo), **proceed** in `<repo>` (acquiring `project-lock` before writes), or **isolate** in a fresh worktree (or warm pool slot) when unsure or running multiple lanes in the same repo.
  - **Clean `<repo>` with no linked worktrees:** **proceed** in `<repo>` (acquiring `project-lock` before writes).
- **Without `project-lock`:** any parallel-session signal (uncommitted changes you didn't make in `git status --porcelain`, non-main entries in `git worktree list`, or foreign named stashes in `git stash list`) requires **isolating** from `HEAD` (or reserving a warm pool slot for costly first builds). Wait does not apply without `project-lock` (no lock estimate or release signal). If clean with no non-main worktrees or foreign stashes, **proceed** in `<repo>`.

**When isolating:** for costly first builds, reserve a warm worktree pool slot instead of creating a fresh worktree (see "Persistent warm worktree pools"). Otherwise pre-bake from `HEAD` with a non-colliding path and branch name informed by `git worktree list`:

```text
git -C <repo> worktree add <repo>/.worktrees/orchestrator-<task> -b agent/<task> HEAD
```

Pass the path in the brief. Require `cd` there and, if installed, `project-lock` acquisition **in that worktree** before writes; the main lock doesn't cover it. Never dispatch into an active main worktree, even on another branch: files on disk are shared.

When unsure (outside `project-lock`'s `wait` or initializing/damaged holds), pre-bake (~100ms per repo). After merge: `git -C <repo> worktree remove <path>` and `git -C <repo> branch -d agent/<task>` (or `-D` if discarded).

**Symptom you missed this check**: your agent reports an Edit denial on a file that was modified by another agent in a different worktree, OR your post-dispatch `git status` in the target repo shows a mix of files you don't recognize alongside your agent's edits.

## Worktree hygiene + base verification (any worktree fan-out, intra- or cross-repo)

`isolation: "worktree"` branches from **origin/main**, not checked-out HEAD (2026-07-01 reflog: `branch: Created from origin/main`). That ref may be stale and lacks unmerged features: five agents dispatched from a feature checkout all missed its changes; one tried an unauthorized merge.

Before ANY worktree fan-out:

1. **Clean up:** `git worktree list` + `git worktree prune`. Check `git -C <wt> status` for uncommitted work before removing dead sessions' `agent-*` / task worktrees. Run `git fetch` to refresh remote-tracking refs.
2. **Choose the base explicitly.** For anything but fresh origin/main (feature branch, unpushed commits, pinned SHA), pre-bake with `git worktree add .worktrees/<task> -b <branch> <sha>` (adapt path to harness). Dispatch WITHOUT `isolation: "worktree"` and brief the path.
3. **Verify every base** after creation, before work: `git rev-parse HEAD` must match the intended SHA, auto or pre-baked. For auto worktrees you can't inspect before dispatch, brief verbatim: "FIRST ACTION: confirm `git rev-parse HEAD` prints `<full sha>`; on mismatch STOP and report. Do not merge, rebase, or reset to self-correct."

**Symptom you missed this check**: agents report that files or functions named in the brief "don't exist in this checkout", or a returned diff re-implements work that already exists on the real base.

## Persistent warm worktree pools (projects with costly first-build state)

When cold per-checkout state costs 5-30 minutes (`node_modules`, Rust `target/`, ccache, Gradle cache, game engine imported-asset database), do **not** use `isolation: "worktree"`. Rebuilding per agent erases parallel gains. Pre-provision a small pool of persistent, individually warm worktrees:

```text
<repo>/
+-- <main checkout>      <- the user's, warm
+-- .worktrees/pool1/    <- pool slot, warm
+-- .worktrees/pool2/    <- pool slot, warm
```

Create each slot once with `git worktree add`, build once and reuse across sessions. Agents run `git fetch` and check out their branch in the assigned slot for incremental builds.

At pool setup, add `/.worktree-reserved` to `<git-common-dir>/info/exclude` unless already globally ignored. Never stage or commit a reservation marker. This lets `git clean -fd` preserve it alongside the `.agent-lock/` directory that `project-lock` excludes. If adding the exclusion later while another worktree is locked, acquire the main checkout's governing lock before editing the shared file.

**Rules for the pool:**

- **One agent per slot at a time.** Exclusive toolchain locks (asset database, daemon lockfile) or file collisions break shared runs.
- **Reset before each new branch** (`git reset --hard && git clean -fd`) to prevent leftovers. Never add `-x`: it deletes ignored caches.
- **Never delete slots between sessions.**
- **Verify after prep:** `git rev-parse HEAD` in the slot must match the intended base SHA before work.
- **Parallelize only independent tasks.** If N+1 uses symbols N defines, run sequentially in one slot.

### Reserving a slot

`.worktree-reserved` records slot ownership across sessions, handoffs and abandonment. When installed, `project-lock` serializes writers: acquire the slot lock before any mutation, including marker writes and deletion, and release it after the last mutation. Without `project-lock`, the marker is an advisory claim; simultaneous claimants can race.

1. **Survey.** Run `git worktree list`. For each candidate, read `<slot>/.worktree-reserved` if present, run `git -C <slot> status -sb` and, if installed, `project-lock`'s `check <slot>`. A free slot has a clean tree, no active or overdue slot lock, and either no marker or one eligible for reaping below. Detached HEAD at an older commit is normal.
2. **Lock.** If `project-lock` is installed, acquire on the slot path with a reason and duration estimate. Neither root nor sibling locks cover the slot. Acquiring first serializes claimants and satisfies the `PreToolUse` hook. Recheck the marker and tree under the lock before claiming; if the slot is no longer eligible, release the lock and leave the reservation and tree alone. Skip this step if `project-lock` is absent.
3. **Claim.** Write `<slot>/.worktree-reserved` with content, never a bare touch. This is the standalone claim when `project-lock` is absent:

   ```text
   worktree pool-slot reservation
   reserved-by: <agent harness and session id, e.g. "opencode session 7f3a9c12">
   reserved-at: <ISO 8601 UTC timestamp, e.g. 2026-08-04T21:40:00Z>
   branch: <branch about to be checked out>
   task: <plan/task reference>
   stale-after: 24h - if this is older and the owning session is gone, it is safe to delete
   ```

   Use any harness name and session/instance id (`claude-code session 83c40206`, `opencode session 7f3a9c12`) or manual `user@host` for `reserved-by`. Always set `reserved-at` in ISO 8601 UTC (`YYYY-MM-DDTHH:MM:SSZ`) for cross-zone comparisons. Apply the reaping rule below before treating an expired marker as eligible.
4. **Prep.** Keep the reservation and any lock in place. Run `git fetch && git reset --hard && git clean -fd`, then `git checkout -B <branch> <base>` in the slot. Verify the base with `git rev-parse HEAD`.
5. **Release.** On merge or abandonment, keep the marker and any lock in place through `git reset --hard && git clean -fd && git checkout --detach <default-branch>`. Use no `-x`. Delete the marker only after cleanup succeeds, then release the slot lock last if installed. If cleanup fails, report it and keep the marker before releasing the lock.

   For midstream handoff, keep the marker and update `reserved-by` / `reserved-at` / `task` while any slot lock is still held, then renew or release the lock as the handoff requires. The marker remains the reservation across the gap; the recipient acquires the slot lock before writing when `project-lock` is installed.

**Reaping a stale marker.** A marker is eligible only if its age since `reserved-at` exceeds `stale-after` (default 24h), the named `branch` has no recent activity, no live owner is known, and there is no slot lock (or `project-lock` is absent). Active and overdue locks both block reaping. An abandoned lock must be independently verified and force-cleared using `project-lock`; marker expiry never clears it.

Flag the proposed reap to the user before changing the marker or tree. Follow the lock-first order above: acquire the slot lock if installed, recheck eligibility ignoring only the lock you just acquired, and replace the marker when claiming. If only clearing the slot, keep the old marker through cleanup and follow the release order.

## Cross-repo dispatch mechanics

- **One repo per agent, one session per repo** unless each session gets a separate pre-baked worktree (see Pre-flight). Distinct repos without parallel sessions are already isolated.
- **`isolation: "worktree"` targets the orchestrator's repo only.** For cross-repo dispatch pre-bake in the target with `git -C <target> worktree add ...` and brief the path.
- **Verify isolation.** If requested `isolation: "worktree"` returns no `worktreePath`, isolation silently failed. Assume contamination of the parent tree and investigate before more parallel dispatch. Even on success verify the base (see "Worktree hygiene + base verification").

## Result triage (the part the parent skill doesn't cover)

Never relay raw open questions. For each "needs human review" item:

1. Assess whether code can answer it.
2. Read relevant files, check git history and adjacent features, trace data flow.
3. Recommend an answer with concrete `file:line` evidence.
4. Apply it yourself or present the recommendation and evidence to the user.

Escalate only for a genuine product call, two equally plausible interpretations after investigation, or a destructive fix needing authorization. Use this format:

> The agent asked X. I read `file.py:142` and `other.py:88` - Y is true, so option (b) is the right read. **Recommend**: revert and reissue with scope (b). Confirm?

## Maintenance breadcrumbs

Track each repo's `.maintenance.json`: nothing regenerates actioned and deliberately rejected findings. Counter machine-wide excludes with `!.maintenance.json` in `.gitignore` (see `project-maintenance`'s `references/cross-project-config.md`, "Safe git clean + post-clean init").

- `project-tracker maintenance state <name> --json` - read one project's breadcrumbs
- `project-tracker find-stale-maintenance --task <task_name> --json` - find projects where a task is stale

For manual checks use `project-tracker list --json` or user-named repos, read each `.maintenance.json` and compare with git, e.g. `git rev-list <last_run_commit>..HEAD --count`.

Quick format reference (full schema in `references/maintenance-format.md`):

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

**Staleness rules** (already enforced by project-tracker):

- `per-commit` -> stale when `last_run_commit != git rev-parse HEAD`
- `time-based` -> stale when `now - last_run > interval_days`
- no `kind` (older `maintenance record` entries) -> stale when the newest `runs[].timestamp` is older than `interval_days` (default 30), or no run has a valid timestamp; `last_run` is ignored
- `status: "failed"` at the **same** HEAD is **not** stale. Wait for HEAD to move.

**Runner contract:**

1. Read `project-tracker maintenance state <name> --json` or the file.
2. Skip if `is_task_stale` returns False.
3. Do the work.
4. Record `kind`, `status`, `last_run` and `last_run_commit` (`per-commit`) or `interval_days` (`time-based`; always stale without it). Before calling `project_tracker.scanner.maintenance.write_maintenance_state` to persist JSON, ensure `.gitignore` has an effective `!.maintenance.json`: add the negation or remove a later bare `.maintenance.json` override. The helper leaves compliant `.gitignore` untouched. Without project-tracker write directly, ensure the negation and remove any later bare override. Either way run `git add .maintenance.json` and stage `.gitignore` if edited.
5. Overwrite entries in place; never delete.

## Workflows

### Maintenance pass

```text
1. project-tracker find-stale-maintenance --task push-latest --json
   -> [{"name": "myrepo", "location_path": "...", "stale_tasks": ["push-latest"]},
       {"name": "site", ...}]             # other repos clean, skipped
2. For each stale project:
   - cd into repo
   - for push-latest, the orchestrator fetches the configured upstream branch
     explicitly (`git fetch <remote> <branch-ref>`). If no upstream is configured
     or the fetch fails, record failed and do not push.
   - compare HEAD with FETCH_HEAD from that fetch: synced -> clean; behind or
     diverged -> failed, no push; ahead -> push existing committed HEAD to that
     upstream without force, and report any push failure.
   - update .maintenance.json on success or failure
3. Report: "pushed 1/2, site failed (no upstream)"
```

Rerun 5 minutes later: `site` stays off the list until HEAD moves (failed per-commit task).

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

- Subagents inherit this session's directory permissions, not the orchestrator's cwd. Brief them to STOP and report sibling Edit/Write denials, never work around them.
- Users can grant `/add-dir <path>` or list repos in the harness-specific directory-permission allowlist. An allowlisted parent directory may suffice without `/add-dir`; don't assume, but don't pre-configure `/add-dir` needlessly either. Surface denials, otherwise proceed.
- **Bash runs with full user privileges regardless of `--add-dir`**; the directory sandbox covers only file tools.

## Anti-patterns specific to fleet work

In addition to the parent's anti-patterns, avoid:

- Feature dispatch without first showing the shortlist.
- Dispatch without reading surrounding code.
- Forwarding questions verbatim without investigation.
- Mixing maintenance and features.
- Fresh per-agent worktrees instead of warm slots for half-hour first builds.
- `isolation: "worktree"` for cross-repo parallelism.
- Dispatch without first checking `git status`, `git worktree list` and (when installed) `project-lock` `check` for active sessions, or bypassing `project-lock` `wait` advice by pre-baking.
- Agent push, merge, or unbriefed commit without orchestrator review (only explicitly briefed isolated-branch commits are allowed before review).
- Treating green tests as proof of semantic correctness.
- Repeating clean maintenance on unchanged projects.
- Vague yellow notes.
- Wide sessions focused solely on the owner's live topic with no lanes running on other goals.
