# Wide orchestrator sessions

A wide session is one orchestrator session that runs every goal of a project (or of the owner's whole portfolio) at once, so the owner gets one stream of questions instead of juggling several focused sessions. It exists only when the owner asks for it: "go wide", "keep it wide", "one orchestrator", "single-orchestrator session". Every other session stays focused on its task.

## Why it needs rules

A wide session narrows on its own, through three mechanisms:

- **Inherited focus.** A chain handoff's ordered Next steps list usually comes from one or two goals, so each successor picks up the same narrow focus and nothing pulls it back to the full goal list.
- **Following the owner's thread.** When the owner drills into one topic for hours, an orchestrator that spends every turn on that topic runs no lanes on anything else.
- **No measurement.** Nobody counts which goals got work, so the narrowing is found only when the owner asks.

Parallel focused sessions are not the fix: they overload the owner with questions and context switches. The wide session must hold its breadth and also lower his question load.

## The coverage table

At session start, read the goal list: the project's plan file (for example the "Goals" and "Campaigns" sections of a root `PLAN.md`), or the equivalent the owner keeps elsewhere. Keep this table for the whole session, one row per goal:

| Goal | Lanes this link | Last link that touched it | Next agent step, or blocker |
| --- | --- | --- | --- |
| `<goal>` | `<count>` | `<link number>` | `<runnable step>` or `waiting on owner: <item>` |

A goal with no runnable agent work is a row that names the owner item blocking it, never a missing row.

## Rules while the session runs

1. **Widen before starting.** If the inherited Next steps all sit in one goal, add steps for other goals from the table before dispatching anything.
2. **Floor per link.** Each link starts at least one lane on a goal other than the one that dominated the previous link. No goal with runnable agent work goes more than two links without a lane.
3. **The owner's thread is one lane, not the session.** While the owner drills into one topic, answer him and keep dispatching background lanes on other goals between his turns. Measurements, research and fixes for his topic go to lanes too.
4. **One question stream.** Questions from every goal go into one queue ordered by how much agent work each answer unblocks, asked one per turn. Batch related decisions into one question. Never ask what a note, a recorded ruling or a conventional default already answers; take the default and report it.

## At the wrap

- The handoff carries the coverage table and a Next steps list that spans more than one goal (the wrap skill's chain reference has the slot).
- The wrap summary states the table in a few lines: goals that got lanes, goals that did not, and why.
