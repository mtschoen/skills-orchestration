---
name: using-pr-crew
description: "Use when a session shares a pull request with pr-crew, the autonomous PR engine. Triggers: a pull request carrying a Grade A/B/C/D/F label, a pr-crew review footer, a pr-crew-claim comment, a test-delta comment, or a needs-operator escalation; a crew pull request stuck at Grade B, parked at the iteration cap, or red on CI; about to push to, rebase, or merge a branch a crew job also writes; reaching for a slash command such as /review, /review-force, /iterate, /fix-ci, /resolve, /cancel or /accept-scope; or asking why a push produced no review. Requires pr-crew (part of schoen-lab) running against the forge."
---

# using-pr-crew

## Overview

[pr-crew](https://github.com/mtschoen/schoen-lab) is an autonomous pull-request
engine: it adopts issues, opens pull requests, reviews them, grades them,
iterates on its own feedback, and lands them through a merge train. It is not a
bot you send commands to. It is a second writer with its own worktrees, git
identities, claims, and opinion about what the branch should contain.

**The core discipline: before you touch a crew pull request, establish whether
the crew is holding it, and take the branch off it explicitly rather than by
racing it.** Nearly every way this goes wrong is the same mistake - pushing,
merging or force-pushing into a branch a live crew job is also writing, or
expecting an action to take effect when a gate silently dropped it.

Related: `fleet-orchestration` covers dispatching your own subagents;
`review-in-parallel-pipelines` covers the merge point for your own branches.
This skill covers the seam with a fleet you did not dispatch and cannot brief.

**Requirements.** Hard dependency on a live pr-crew engine. Its command line and
database live on the host running the drain; the pull-request side (labels,
comments, slash commands) works from anywhere with forge access. File and line
citations for every claim here, plus configuration keys, worktree paths and the
live branch-protection read, are in
[references/crew-internals.md](references/crew-internals.md).

## The mental model

**Jobs.** Work is rows in one queue, each with a kind: `plan`, `create_pr`,
`review`, `iterate`, `fix_ci`, `resolve`, `capture_issue`, `merge_train`,
`accept_scope`. Every kind but `review` and the bookkeeping ones gets its own
worktree under `~/.pr-crew/worktrees/`. Statuses that matter to you: `queued`,
`in_progress`, `needs_operator`, `needs_info`, `held_triage`, `blocked_on_ci`,
`killed_user`, `done`.

**The grade loop.** Each `review` posts a grade (A, B, C, D, F or ERROR) plus a
separate `problem-fit` verdict, and replaces the pull request's grade label.

- **Grade A** is terminal and merge-train eligible - but only while the approved
  commit is still the head. Any later push invalidates it (`stale-approval`) and
  re-triggers review.
- **Grade B or C** auto-posts `/iterate`, up to the `[reviewer] max_iterations`
  cap (code default 3; the footer's `iteration N/M` shows the live value). At
  the cap the loop stops, `needs-human` goes on, and the pull request parks.
- **Grade D or F** gets exactly one automatic directed recovery iterate per pull
  request, ever. If it does not reach A or B, the pull request parks with
  `needs-operator` and there is no second attempt.
- **problem-fit fail** means the reviewer judged the change does not address the
  stated problem. It short-circuits auto-iterate, blocks D/F recovery, and
  excludes the pull request from the merge train as `wrong-problem`, even at
  Grade A.

**The unchanged-head rule.** When the newest completed review at the current
head is Grade B or C, another `/review` is refused with `"unchanged head:
latest completed review is grade X; post /review-force to re-engage"`.
Re-reviewing unchanged code is a second opinion, not progress. What unsticks a
capped or parked pull request is a **new commit**, which re-arms the loop;
`/review-force` is the operator's override for looking at the same code again.

| Label | Applied by | Blocks |
| --- | --- | --- |
| `Grade A` .. `Grade ERROR` | every review | Crew policy only; never a forge gate |
| `needs-human` | iteration cap, human change request | Merge train |
| `needs-operator` | a parked escalation | Merge train, and the job waits for an answer |
| `WIP` | a writing job in flight | Merge train, even at Grade A with green CI |
| `owner-decision`, `blocked`, `queue:wait` | triage and humans | Merge train |

Those six non-grade labels are the merge train's whole hold set; any one
excludes the pull request before the forge review API is consulted.

## Read the crew state before you touch anything

Four reads. The first three need only forge access.

1. **The newest review footer**, the last line of every review comment:

   ```text
   **pr-crew review** · [job 670](...) · grade **B** · problem-fit **pass** · iteration **2/3** · sha `abc1234d` · state `completed`
   ```

   Job id, grade, problem-fit, distance to the cap, and the 8-character head the
   grade applies to. Compare that `sha` to the current head before believing any
   grade. A `**pr-crew review aborted**` marker carries no grade at all.

2. **Claim comments.** A live claim is an HTML comment
   `<!-- pr-crew-claim {"v":1,"scope":"pr-ownership","holder":"...","lease_seconds":900,"state":"live"} -->`
   plus a readable line. There is no job id and no expiry timestamp in it: the
   lease runs from the **comment's own last-updated time** plus `lease_seconds`
   (900 by default). A claim updated over fifteen minutes ago is expired even
   though its `state` still reads `live`.

3. **Escalations.** A parked job edits its status comment to
   `⚠️ @operator **pr-crew** run N completed - needs operator action.`, often
   with a structured question block; a grade-cap park posts `**pr-crew review is
   parked** - escalated after N iterations at grade X`. Answer either with
   `/resolve-escalation <your answer>`, which clears the hold label and requeues
   the same job with your answer in its context. Never open a fresh job for work
   that is already parked.

4. **The queue**, on the engine host: `pr-crew list --status queued`,
   `--status in_progress`, `--status needs_operator`, `pr-crew show <id>`,
   `pr-crew claims list <owner/repo>`. `--status` is an unvalidated string
   filter, so a typo returns zero rows and looks exactly like "nothing queued";
   `running` and `waiting` are synthetic values subdividing `in_progress`.

## Slash commands

| Command | Who | Effect |
| --- | --- | --- |
| `/review` | anyone | Queue a review. Refused on an unchanged head already graded B or C |
| `/review-force` | operator | Review the current commit again regardless |
| `/iterate` | anyone | New commits addressing review feedback |
| `/fix-ci` | anyone | Commits aimed at making CI green |
| `/resolve [--harness NAME]` | anyone | Merge-conflict resolution, no new review cycle |
| `/preview [platform] [stop]` | anyone | Preview environment |
| `/capture-issue` | anyone | Group deferred feedback into follow-up issues |
| `/plan`, `/implement [--queue]` | anyone (`--queue` operator) | Issue comments only |
| `/cancel` | operator | Cancels every active review, iterate, resolve and fix-ci job on the pull request and records a durable loop stop |
| `/reset-review-count` | operator | Resets the iteration counter, keeping history |
| `/accept-scope` | operator | Fast-forwards the branch to a held `holding/` commit |
| `/resolve-escalation [answer]` | operator | Unparks and requeues an escalated job |

Operator identity is a **plain string comparison** against the configured
operator login. Posting as a bot account means every operator-only command you
write is silently dropped with no reply.

Three traps:

- **`/cancel` is sticky.** It records a per-pull-request loop stop, and every
  later review, iterate, resolve and fix-ci delivery is dropped with
  `"review loop cancelled by operator"` until it clears. A comment from a
  non-bot author whose name does not end in `-bot` clears it automatically, so
  your next human comment usually resumes the loop. A bot comment does not.
- **`/reset-review-count` is not how you unstick a capped pull request.** It is
  operator-only, and a new commit re-arms the loop on its own. It also leaves a
  stale `Grade ERROR` label behind, because the reset applies no grade and
  labels are only rewritten when one is; remove that by hand.
- **`/accept-scope` is not the fix-ci scope guard.** It belongs to the iterate
  line-growth ladder, which parks oversized rounds on `holding/<branch>`. The
  fix-ci guard is a file allowlist (the pull request's own files, plus traceback
  files in packages it already touched); a violation refuses publication with a
  comment, pushes nothing, and leaves the worktree on disk. Re-run the repair
  with narrower scope instead.

## Pushing to a crew-managed branch

**Your push will not trigger a review.** The synchronize webhook enqueues one
only when the pusher is one of the crew's configured git identities - the
`[git.identities.*]` usernames such as `claude-bot`, `reviewer-bot`,
`opencode-bot`, `agy-bot`. A push by the operator's own account, or by a
general-purpose assistant bot that is not a crew identity, is dropped with
`synchronize by non-bot user '<name>'`. A synchronize on a pull request with no
prior review is also dropped (`"no prior review"`).

So: **push, then post `/review`** (or `/review-force` as operator when the head
carries an unchanged-head refusal). Confirm the review started; do not assume.

- **Never force-push a crew branch.** Iterate and resolve jobs push
  fast-forward only and abort `branch_moved` when the remote head moved under
  them, discarding a completed agent run. A force-push also invalidates a Grade
  A approval and can strand a `holding/` branch.
- **Never work in a crew worktree.** They live under `~/.pr-crew/worktrees/` and
  the engine garbage-collects them. Work in your own sibling worktree
  (`~/<repo>-worktrees/<task>`) and push an explicit refspec:
  `git push <remote> HEAD:refs/heads/<branch>`.
- **Merge, never rebase.** Rebasing rewrites commits the crew's review rows
  reference by SHA.

## Taking over a stuck pull request

The common case is Grade B purgatory: the loop has reached its cap, `needs-human`
is on, and each further `/review` bounces off the unchanged-head rule. Take the
branch over deliberately:

1. **Read the remedy, not the summary.** The newest review's *inline* comments
   carry the minimal fix; the summary comment usually does not. Fetch the newest
   review id from `GET /api/v1/repos/{owner}/{repo}/pulls/{n}/reviews`, then
   `GET .../reviews/{id}/comments`.
2. **Take the pull request off the crew first.** Check for a live claim and for
   queued or in-flight jobs (`pr-crew list --status queued`,
   `--status in_progress`, `pr-crew claims list`). Queued: `pr-crew skip <id>`.
   In-flight: `pr-crew cancel <id>`, then `pr-crew recover --all`. Both are
   database writes that do not kill the running harness process, so give the
   worker a moment to notice before pushing. From the forge side alone,
   `/cancel` does the same for every active job on the pull request at once.
3. **Merge, fix, push.** `git merge origin/main` in your own worktree, apply the
   minimal remedy, push with an explicit refspec.
4. **Re-engage review** with `/review`, or `/review-force` if the head still
   carries an unchanged-head refusal.
5. **Merge it yourself once green and graded.** The crew's bot identities cannot
   approve their own work, which is why the merge train runs under a separate
   identity.

## Is the red CI this pull request's fault?

Two shapes look like a regression and are not. Both are non-events for the diff,
and changing code to satisfy them makes things worse.

- **Infrastructure weather.** A runner that cannot resolve DNS fails in roughly
  fifteen seconds with `lookup github.com ... i/o timeout` while fetching the
  checkout action; it never ran your code. Check sibling pull requests in the
  same window first.
- **A stale baseline.** A test-delta comment reporting "removed tests" the pull
  request never touched means the committed baseline is older than the branch.
  The comment marks this with a stale-baseline section; it clears after merging
  the base branch in.

## Engine controls

| Control | When a human should reach for it |
| --- | --- |
| `pr-crew pause` / `resume` | A planned quiet window. Deliveries are held durably and replayed on resume, not lost |
| `pr-crew estop` | Panic. Deletes the `ENGINE-ARMED` dead-man file; every guarded primitive refuses and a watchdog thread SIGTERMs the drain within about two seconds |
| `pr-crew arm` | Undo an e-stop. Sequence back up: `arm`, then `resume` if also paused, then restart the drain |
| `pr-crew drain` | Running the engine itself. Refuses to start alongside the managed service without `--takeover` |
| `pr-crew recover --all` | After a crash or a cancel, to reset orphaned in-progress rows. Bare `recover` with no `--all` is a no-op |
| `pr-crew requeue <id>` | Retrying a terminal job through the normal gates; `--force` skips only the blocked-gate pre-check |
| `pr-crew skip <id>` / `cancel <id>` | Taking one queued or in-flight job off the board |

Presence of the dead-man file means armed; **absence means halted**, and absence
is the default. If the fleet is inert, check that file before anything else.

## Branch protection is narrower than crew policy

On the monorepo this engine was built for, `main` requires exactly two commit
status contexts - `CI / Test (Linux) (pull_request)` and
`CI / Test (Windows) (pull_request)` - with zero required approvals and rejected
reviews blocking. Everything else on a crew pull request is **crew policy, not a
forge gate**: `Test delta`, the grade labels, the hold labels, problem-fit. The
merge train adds its own bar (Grade A on the current head, problem-fit not
failing, no hold label, aggregated CI success) and lands with a squash using the
approved head as an atomic precondition.

So a human with the repository-admin token **can** merge a pull request the crew
would refuse to land, and sometimes should, for example when `Test delta` is red
fleet-wide. Say so in the pull request when you do, so the next reader does not
read the merge as evidence the gate passed.

## Common mistakes

| Mistake | What happens | Fix |
| --- | --- | --- |
| Pushing to a crew branch and waiting for a review | Delivery dropped as `synchronize by non-bot user`; nothing happens, ever | Push, then post `/review` |
| Pushing while a claim or an in-flight job is live | Two writers on one branch; the crew's run aborts `branch_moved` and its work is lost | Skip or cancel the job first, then push |
| Force-pushing to clean up history | Discards a completed agent run, invalidates Grade A, strands `holding/` branches | Fast-forward pushes only |
| Rebasing onto main | Review rows point at SHAs that no longer exist | Merge `origin/main` in |
| Re-posting `/review` on a parked pull request | Refused with the unchanged-head reason; nothing moves | Push a commit, or `/review-force` as operator |
| Reading the grade without checking the footer's `sha` | Acting on an approval for a commit that is no longer head | Compare the 8-character sha to the current head |
| Trusting `state: live` on a claim comment | Acting on a lease that expired fifteen minutes ago | Compare the comment's updated time plus `lease_seconds` |
| Posting an operator command from a bot account | Silently dropped, no reply | Post operator commands as the operator |
| `/reset-review-count` and moving on | A stale `Grade ERROR` label misleads the next reader | Remove the label by hand |
| Reaching for `/accept-scope` on a fix-ci scope refusal | No effect; it belongs to the iterate line-growth ladder | Re-run the repair with narrower scope |
| Treating a 15-second CI failure as a regression | Chasing a DNS timeout through the diff | Check sibling pull requests in the same window first |
| Merging on a green forge gate alone | Crew policy signals (test delta, grades, holds) are invisible to branch protection | Read the labels and the newest footer too |

## Worked scenarios

**Grade B, iteration 5/5, `needs-human`.** The inline comments name one concrete
remedy: a test asserting on a real elapsed duration. Confirm no live claim and
nothing queued or in-flight. In your own worktree, merge `origin/main`, replace
the timing assertion with an injected clock, push with an explicit refspec. The
push enqueues nothing, so post `/review`. The new head re-arms the loop, review
runs, Grade A lands on the new head; merge with the repository-admin token.

**Three unrelated pull requests red at once, each `Test delta` failing in about
fifteen seconds.** Do not open fix-ci jobs. Fifteen seconds never reached a test
body: read one job log, find the checkout action failing to resolve DNS, treat
it as fleet weather, and re-run after the runner recovers. Filing three
per-pull-request regressions would buy three agent runs chasing nothing.

**You need to hand-fix a pull request the crew is actively iterating on.** The
queue shows an `iterate` job `in_progress` and a `pr-crew-claim` under three
minutes old. Pushing now aborts that run with `branch_moved` and discards its
work. Either wait and take over between rounds, or `pr-crew cancel <id>` then
`pr-crew recover --all`, give the worker a moment, and only then push. Which one
depends on whether the in-flight round is addressing the same problem you are.
