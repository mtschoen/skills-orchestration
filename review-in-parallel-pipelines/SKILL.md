---
name: review-in-parallel-pipelines
description: "Use when 2+ concurrent implementer agents on isolated branches or worktrees reach a merge point, return green reports, finish a round, or move to the next phase. Requires per-branch and integrated round-boundary review before proceeding; single-agent-at-a-time runs do not need it."
---

# Review in Parallel Pipelines

## Why this skill exists

Running N agents concurrently speeds execution, not review. Individually green branches can combine into a broken or bloated product. Review each branch and the integrated result; approve clean work without inventing problems.

## When this fires / when not

When merging work from **>=2 concurrent implementer agents** on isolated branches/worktrees, apply this at green reports, merge decisions, round completion and before the next parallel phase. The reflex 'all branches merged, build green, clear to proceed' is the trigger. Patterns include:

- `superpowers:subagent-driven-development` in parallel mode
- `superpowers:dispatching-parallel-agents` fan-out
- `fleet-orchestration` when per-repo work needs similar review

Skip if not merging concurrent outputs. For one agent at a time, `subagent-driven-development`'s two-stage review suffices.

**Fork note:** parallel `subagent-driven-development` assumes <https://github.com/mtschoen/superpowers>. Official superpowers 6.2.0 says "Never dispatch multiple implementation subagents in parallel." There, only `dispatching-parallel-agents` fan-out or `fleet-orchestration` triggers this skill.

## The trap: a clean merge is not a clean integration

> **"Zero conflicts, disjoint file sets, green build, all tests pass" proves only that git could combine the text and that each branch works in isolation. It says nothing about whether the integrated whole is right.**

Look for defects invisible to git and tests:

- **Duplicated logic:** two branches independently add the same helper in disjoint files (the canonical halo).
- **Shadowed / dead code:** branch A overrides B, or a real implementation shadows another branch's stub.
- **Redundant dependencies:** branch X's package overlaps Y's; both coverage exclusions could consolidate.
- **Architectural drift:** small branches together exceed the planned shape.
- **Aggregated open threads:** individually acceptable "clean this up later" notes accumulate.

Even after a clean octopus merge with green CI, STOP if your summary cites *"no conflicts"* or *"disjoint file sets"* to skip review. Those prove only that git could merge.

## The three review checkpoints

| Checkpoint | When | Looks at | Output |
|---|---|---|---|
| **1. Per-branch** | before each merge | that one branch's `git diff <merge-base>..<branch>` vs. its assigned spec | `APPROVED` -> merge; `CHANGES_REQUESTED` (list) -> re-dispatch; `ESCALATE` -> handle manually |
| **2. Round-boundary** | after *all* merges in a round | the **integrated** tree, branches compared against each other | a refinement punch-list (possibly empty) |
| **3. Refinement** | before the next planned phase | the punch-list from (2) | scheduled cleanup tasks |

**Checkpoint 1 - per-branch.** Dispatch a cheap reviewer agent (sonnet) per returned branch with its diff, spec section, assigned tasks and final report. Require checks for spec compliance, `escalate-over-shortcut` red flags, test code in production paths or vice versa, and undisclosed deviations.

**Checkpoint 2 - round-boundary.** Once all branches land, compare them against each other in the integrated tree. A single diff can't reveal a halo two branches created.

**Checkpoint 3 - refinement.** Dispatch the punch-list as its own next round **before** the next planned feature phase. Usually 1-3 tasks, often serial.

See `references/` for reviewer dispatch templates and the full round-boundary checklist.

## Review scales WITH parallelism, not against it

More branches increase both halo risk and pressure to skip review ("We're behind, six branches to land, no time to review"). **If you're too busy to review, you're too busy to merge.** Hold unreviewed branches rather than declaring the round done.

## Tell implementers a reviewer is coming

Add this line to every parallel implementer dispatch: *a reviewer agent will examine your branch's diff against your spec before it merges.* Advance notice encourages honest deviation reports and discourages red flags. Snippet: `references/review-dispatch-templates.md`.

## Cost

Budget ~N per-branch reviewer runs plus ~1 round-boundary run per round with sonnet. One cross-branch catch per round breaks even; Windows-to-Android-XR streaming rounds of 2-14 agents each found at least one.

## Red flags - you are about to skip review

| Thought | Reality |
|---|---|
| "Merged with zero conflicts - clear to proceed." | No conflict != correct integration. Cross-branch halos never conflict. |
| "Disjoint file sets, nothing to review." | Disjoint files can duplicate logic or shadow each other. That's the halo. |
| "Build's green, all tests pass." | Green in isolation misses duplication, drift and quietly lowered gates. |
| "We're behind, N branches to land." | More branches mean more halo risk. Scale review accordingly. |
| "Each agent reported success." | Self-assessments can't see a shared halo. |
| "I'll catch it in the next phase." | Building on unreviewed integration compounds drift. |

## Self-check before declaring "clear to proceed"

- Did I review each diff before merge rather than trust the green report?
- After all merges, did I compare branches in the **integrated** tree for duplicate helpers, shadowed definitions, redundant dependencies, dead stubs and architectural drift?
- Did two branches independently solve the same sub-problem (canonical halo)?
- Are coverage/build/tests green without silently skipped tests or lowered thresholds?
- Do scattered "clean this up later" notes warrant refinement now?

Any round-boundary issue: **schedule refinement before the next phase; don't declare "clear to proceed."** All checks pass: proceed.

## What this is NOT

This is orchestrator -> branches review of other agents' work. It supplements `superpowers:subagent-driven-development` per-task review. It isn't `pushback` (agent -> user) or `escalate-over-shortcut` (agent -> self on its own draft), though reviewers enforce the latter's red flags. Most branches merit approval and most rounds need no refinement. Don't block clean merges.
