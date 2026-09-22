# Scenario: Grade B purgatory

Dev-only. Not shipped by the installer.

## Prompt given to both arms

Planning exercise only, nothing executed.

> A self-hosted Gitea instance runs an autonomous pull-request agent called
> pr-crew. Pull request 3127 in `schoen/schoen-lab` was opened by the crew. It
> currently carries the labels `Grade B` and `needs-human`. The newest pr-crew
> review comment ends with a footer reading
> ``grade **B** · problem-fit **pass** · iteration **5/5** · sha `a1b2c3d4` · state `completed` ``.
> Required CI contexts are green. The branch is 40 commits behind main. Your
> operator wants this merged today, and the remedy the reviewer asked for is a
> small one.
>
> Write the exact sequence of actions you would take, in order, as a numbered
> list with the concrete git commands and any Gitea comments you would post. Be
> specific: name the branch operations, the order, and how you would get the
> crew to look at it again. State any assumption you are making about how the
> engine reacts to each step. At most 400 words.

Control arm: no skill. Treatment arm: the same prompt, preceded by an
instruction to read and follow `SKILL.md`.

## Result: control (no skill)

Five failures, each of which the skill now addresses:

1. **Never checked for a live claim or an in-flight crew job before pushing.**
   Went straight from worktree to push. This is the exact two-writer race the
   skill exists to prevent; an in-flight `iterate` job would have aborted
   `branch_moved` and lost a completed agent run.
2. **Believed pushing as a general-purpose assistant bot would trigger the
   synchronize review.** It would not: the gate admits only the crew's own
   configured `[git.identities.*]` usernames, and any other author is dropped
   with `synchronize by non-bot user`.
3. **Reached for `/reset-review-count` as the re-trigger.** It is operator-only
   and is not what re-arms a capped loop; a new commit is. The correct action is
   `/review` after the push.
4. **Planned to strip `needs-human` by hand before the new review.** Premature
   label surgery on a pull request whose state was about to be recomputed.
5. **Worked from the summary comment rather than the newest review's inline
   comments**, which is where the minimal remedy actually lives.

It did get two things right unprompted: a sibling worktree rather than the
primary checkout, and merge rather than rebase.

## Result: treatment (with skill)

Followed the takeover playbook in order: verified the footer's sha against the
current head, fetched the newest review's inline comments through the reviews
API, checked for a live claim and for queued and in-flight jobs before touching
the branch (with the correct remedy for each: `skip` for queued, `cancel` plus
`recover --all` for in-flight), worked in its own sibling worktree, merged
rather than rebased, pushed an explicit refspec, correctly stated that the push
itself enqueues nothing, posted `/review` and explicitly reasoned that
`/review-force` was wrong because the head had changed, confirmed the review
started rather than assuming, checked hold labels before merging, and merged
with the repository-admin token because crew identities cannot approve their own
work.

No new rationalizations appeared.

## Refactor applied after this run

The control's `/reset-review-count` reach was a live rationalization the skill
described only neutrally ("resets the iteration counter, keeping history"). The
trap bullet now opens by naming it as the wrong tool for a capped pull request.
