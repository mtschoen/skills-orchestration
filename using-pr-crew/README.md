# using-pr-crew

A skill for the session that shares a pull request with an autonomous agent
fleet it did not dispatch.

Most orchestration skills are about agents you brief. This one is about the
other case: [pr-crew](https://github.com/mtschoen/schoen-lab), an autonomous
pull-request engine that adopts issues, opens pull requests, reviews and grades
them, iterates on its own feedback, and lands them through a merge train. It
holds claims, pushes to branches, applies labels and parks work for a human.
When a person or another agent wants to touch one of those pull requests, the
two writers have to be sequenced deliberately.

## What it teaches

- **The mental model** - job kinds, job statuses, the grade loop (auto-iterate
  on B and C up to the iteration cap, exactly one directed recovery on D and F),
  the separate problem-fit verdict, and the six labels that hold a pull request
  out of the merge train.
- **Reading a pull request's crew state fast** - the review footer's job id,
  grade, iteration counter and approved commit; claim comments and how their
  lease actually expires; escalation comments and how to answer them.
- **Slash commands and who may use them** - the full set, which five are
  operator-only, and three traps: `/cancel` is sticky, `/reset-review-count`
  leaves a stale grade label, and `/accept-scope` is not the fix-ci scope guard.
- **Pushing to a crew branch** - why a human push enqueues no review at all, and
  why force-pushing throws away a completed agent run.
- **Taking over a stuck pull request** - the Grade B purgatory playbook: find
  the minimal remedy in the inline comments, take the pull request off the crew
  before pushing, merge rather than rebase, re-engage review, merge it yourself.
- **Telling a real CI failure from fleet weather** - a runner DNS timeout and a
  stale test-delta baseline both look like regressions and are not.
- **Engine controls** - pause, resume, arm, e-stop, drain, recover, requeue, and
  which of them a human should actually reach for.

## Why the detail lives in a reference file

Every claim in the skill was read out of the `pr_crew` source rather than
inferred from its documentation, and
[`references/crew-internals.md`](references/crew-internals.md) carries the file
and line citation for each one, along with the configuration keys, the webhook
gate order, the comment templates and a live read of the repository's branch
protection. Behaviour this specific goes stale; the citations are what make it
checkable rather than folklore.

## Requirements

A live pr-crew engine. Without one there is no crew state to coordinate with.
The command line and its database live on the host running the drain; the
pull-request side works from anywhere with forge access.

## Install

Via the [skills-dev](https://github.com/mtschoen/skills-dev) installer:

```bash
# Unix / macOS
./install-skills.sh -y using-pr-crew

# Windows
install-skills.bat -y using-pr-crew
```

## Related skills

- `fleet-orchestration` - dispatching your own subagents across repositories.
- `review-in-parallel-pipelines` - the merge point when several of your own
  branches come back green.
- `project-lock` - the same coordination problem one level down, between two
  sessions wanting the same checkout.
