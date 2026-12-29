---
name: review-in-parallel-pipelines
description: "Use when 2+ concurrent implementer agents on isolated branches or worktrees reach a merge point, return green reports, finish a round, or move to the next phase. Requires per-branch and integrated round-boundary review before proceeding; single-agent-at-a-time runs do not need it."
---

# Review in Parallel Pipelines

## Why this skill exists

Parallelism is an *execution* pattern; review is *orthogonal* to it. A busy orchestrator's cheapest move is to merge each branch the moment its report says "green", which is when silent-weird solutions land in the merged product.

**The failure mode this skill prevents:** declaring *"all branches merged, no conflicts, build green - clear to proceed"* without anyone looking at the **integrated** result. The branches each pass; the product is quietly broken or bloated.

**The failure mode it must NOT create:** a paranoid orchestrator that blocks clean merges, manufactures problems, or stalls the pipeline with ritual. Most branches approve and most rounds need no refinement.

This is **orchestrator -> branches** review, the layer above `superpowers:subagent-driven-development`'s per-task review: review across *many concurrent* agents per phase.

## When this fires / when not

Use when orchestrating 2+ implementer agents in parallel against isolated branches or worktrees and you reach a merge point - branches returning with green reports, deciding what to merge, declaring a round done, or moving to the next parallel phase. The moment that feels like 'all branches merged, build green, clear to proceed' is exactly when this applies.

Fires for any pattern with **>=2 concurrent implementer agents** landing into isolated branches/worktrees:

- `superpowers:subagent-driven-development` run in parallel mode
- `superpowers:dispatching-parallel-agents` fan-out
- `fleet-orchestration` when per-repo work has similar review needs

With one agent at a time, `subagent-driven-development`'s two-stage review is sufficient; skip this.

**Fork note:** the parallel mode above assumes the superpowers fork at <https://github.com/mtschoen/superpowers>. Official superpowers 6.2.0 has no parallel-implementer mode ("Never dispatch multiple implementation subagents in parallel"), so there this skill triggers only from `dispatching-parallel-agents` fan-out or `fleet-orchestration`.

## The trap: a clean merge is not a clean integration

> **"Zero conflicts, disjoint file sets, green build, all tests pass" proves only that git could combine the text and that each branch works in isolation. It says nothing about whether the integrated whole is right.**

A whole class of defects produces **no merge conflict and no test failure**:

- **Duplicated logic**: two branches independently implement the same helper (the canonical halo).
- **Shadowed / dead code**: branch A's version silently overrides branch B's; one branch's stub gets shadowed by another's real implementation.
- **Redundant dependencies**: one branch adds a package that overlaps another's; coverage exclusions that could consolidate.
- **Architectural drift**: the round's combined work bulged past the planned shape though each branch stayed small.
- **Aggregated open threads**: several "clean this up later" notes that are collectively a mess.

A clean octopus merge with green CI is the **most** dangerous moment. If your summary offers *"no conflicts"* or *"disjoint file sets"* as evidence nothing needs review, STOP: that shows the merge tool was satisfied, not that the integration is correct.

## The three review checkpoints

| Checkpoint | When | Looks at | Output |
|---|---|---|---|
| **1. Per-branch** | before each merge | that branch's `git diff <merge-base>..<branch>` vs. its assigned spec | `APPROVED` -> merge; `CHANGES_REQUESTED` (list) -> re-dispatch; `ESCALATE` -> handle manually |
| **2. Round-boundary** | after *all* merges in a round | the **integrated** tree, comparing branches against each other | a refinement punch-list (possibly empty) |
| **3. Refinement** | before the next planned phase | the punch-list from (2) | scheduled cleanup tasks |

**Checkpoint 1 - per-branch.** Dispatch a cheap reviewer agent (sonnet) per returned branch with its diff, spec section, assigned tasks and final report. Check spec compliance, `escalate-over-shortcut` red-flag shapes, cross-boundary smell (test code in prod paths or vice-versa), and **hidden deviations** the report didn't disclose. Do it even for blatant smells an agent would catch on instinct, so volume doesn't skip it.

**Checkpoint 2 - round-boundary.** After the round's branches all land, review the integrated state by **comparing branches against each other**: the only checkpoint that catches the cross-branch class, since no single diff reveals a halo it co-created.

**Checkpoint 3 - refinement as a scheduled phase.** The punch-list is the next round's work, dispatched *before* the next planned feature phase. These rounds are usually small (1-3 tasks) and often serial; don't let them compete with feature phases.

Reviewer dispatch templates and the full round-boundary checklist are in `references/`.

## Review scales WITH parallelism, not against it

More branches in flight means a stronger pull to merge-on-green **and** more cross-branch surface for halos. "We're behind, six branches to land, no time to review" is exactly when review matters most. **If you're too busy to review, you're too busy to merge.** Hold the un-reviewed branches rather than declaring the round done.

## Tell implementers a reviewer is coming

Add one line to every parallel implementer dispatch: *a reviewer agent will examine your branch's diff against your spec before it merges.* Agents then document deviations more honestly and avoid red-flag shapes. Snippet in `references/review-dispatch-templates.md`.

## Cost

~N per-branch reviewer runs plus ~1 round-boundary run per round, modest on sonnet. Break-even is one caught cross-branch issue per round, and observed rounds of 2-14 agents each produced at least one: strongly positive ROI.

## Red flags - you are about to skip review

| Thought | Reality |
|---|---|
| "Merged with zero conflicts - clear to proceed." | No conflict != correct integration. Cross-branch halos never conflict. |
| "Disjoint file sets, nothing to review." | Disjoint files routinely duplicate logic or shadow each other. That *is* the halo. |
| "Build's green, all tests pass." | Silent on cross-branch duplication, drift, or a quietly-lowered gate. |
| "We're behind, N branches to land." | More branches = more halo surface. |
| "Each agent reported success." | A report is self-assessment; the halo is invisible to the branch that caused it. |
| "I'll catch it in the next phase." | The next phase builds *on* the un-reviewed integration; drift compounds. |

## Self-check before declaring "clear to proceed"

- Did I review each branch's diff before merging, not just trust the green report?
- After all merges, did I look at the **integrated** tree *across* branches: duplicate helpers, shadowed defs, redundant deps, dead stubs, architectural drift?
- Did two branches independently solve the same sub-problem?
- Are coverage/build/tests green for the *right* reasons: no silently-skipped test, no lowered threshold?
- Any "clean this up later" notes across branches that should become a refinement round *now*?

If a round-boundary issue exists: **schedule a refinement round before the next phase - do not declare "clear to proceed."** If all checks pass: proceed.

## What this is NOT

- **Not a replacement for `subagent-driven-development`'s per-task review**; this is the multi-agent-per-phase layer on top.
- **Not `pushback`** (agent -> user) and **not `escalate-over-shortcut`** (agent -> self). This is orchestrator -> branches, on *other* agents' returned work; dispatched reviewers enforce `escalate-over-shortcut`'s red-flag list.
- **Not paranoia.** Rubber-stamping clean branches and catching the occasional halo is the skill working correctly.
