# pr-crew internals, with citations

Every claim here was read out of the `pr_crew` package source. Paths are
relative to `packages/pr_crew/` inside the
[schoen-lab](https://github.com/mtschoen/schoen-lab) monorepo. Line numbers are
from the revision current on 2026-09-22; treat the symbol name as the stable
reference and the line number as a hint.

## Job kinds

`src/pr_crew/job_kinds.py:19-46` defines `JOB_KINDS`, the one registry of kind
strings. Kinds are plain strings, not a Python enum, because the string is the
storage and API contract.

| Kind | Worktree | Default role | What it does |
| --- | --- | --- | --- |
| `create_pr` | yes | `code_writing` | Fresh implementation from an adopted issue; opens the pull request |
| `plan` | yes | `planning` | Planning pass between triage and `create_pr`; writes a plan signal file |
| `review` | no | `code_review` | One reviewer pass over an existing pull request |
| `iterate` | yes | `code_writing` | New commits on the pull request branch addressing review feedback |
| `fix_ci` | yes | `code_writing` | Extra commits to get continuous integration green |
| `resolve` | yes | `code_writing` | Merge-conflict resolution; no iteration count, no new review cycle |
| `capture_issue` | no | config default | Groups deferred feedback into follow-up issues |
| `merge_train` | no | none | Batch validation and landing dispatch |
| `accept_scope` | no | none | Accepts a held scope expansion from a holding branch |
| `review_reconcile` | no | `code_review` | Re-seeds review rows from the forge comment thread |
| `reset_review_count` | no | `code_review` | Resets the per-pull-request review counter |
| `preview` | no | none | Preview environment spin-up and teardown |
| `triage_pending` | no | none | Deduplicated busy-repo park created by triage pressure gates |
| `enqueue` | no | none | Webhook-driven adoption dispatch |
| `issue_work` | - | - | Retired; existing rows are history, never dispatched |

`WORKTREE_JOB_KINDS` in the same file is the set that gets its own worktree:
`create_pr`, `iterate`, `resolve`, `fix_ci`, `plan`.

## Job statuses

`src/pr_crew/models.py:14-32`, `class JobStatus(str, Enum)`:

`queued`, `in_progress`, `regular_pr`, `draft_pr`, `needs_info`,
`needs_operator`, `failure`, `killed_budget`, `killed_user`, `skipped`,
`branch_moved`, `blocked_on_coverage`, `blocked_on_ci`, `blocked_on_triage`,
`held_triage`, `not_reproducible`, `ci_starved`, `done`.

`PARKED_JOB_STATUSES` (`models.py:35-40`) is
`held_triage`, `blocked_on_triage`, `blocked_on_coverage`, `needs_operator`.
`ACTIVE_JOB_STATUS_VALUES` (`src/pr_crew/db.py:47-54`) adds `queued`,
`in_progress` and `blocked_on_ci`; only a row in one of those six statuses
blocks a fresh enqueue for the same source.

`pr-crew list --status` is an unvalidated free-text SQL filter
(`src/pr_crew/cli.py:789-865`), so any status string above works, and an
unknown one silently returns nothing. Two values are synthetic: `running` and
`waiting` both query `in_progress` rows and split them by whether the job holds
a live model slot (`cli.py:806-829`).

## The grade loop

`src/pr_crew/review/grade_labels.py:12-19` defines the six labels and nothing
else. There is no grade-to-action logic in that file:

```python
GRADE_LABELS = {
    "A": ("Grade A", "0e8a16"),
    "B": ("Grade B", "fbca04"),
    "C": ("Grade C", "e4e669"),
    "D": ("Grade D", "d93f0b"),
    "F": ("Grade F", "cb2431"),
    "ERROR": ("Grade ERROR", "6e5494"),
}
```

`apply_grade_label` (`grade_labels.py:22-47`) strips every known grade label and
appends exactly one, preserving all non-grade labels. So a leftover `Grade ERROR`
survives any operation that does not itself apply a grade, which is why
`/reset-review-count` (job kind `reset_review_count`, no grade applied) can
leave a stale grade label behind on the pull request.

The auto-iterate decision is `src/pr_crew/review/publish.py:471-540`,
`_auto_iterate`:

- returns immediately when `problem_fit == ProblemFit.FAIL`;
- returns unless the review state is `COMPLETED` or `FORCE`;
- `if grade not in (Grade.B, Grade.C, Grade.D, Grade.F): return` - Grade A never
  auto-iterates;
- returns when `counter >= session.params["max_iterations"]`, and for Grade D or
  F parks a recovery at that point (`park_recovery`);
- returns when an active `iterate` job already exists for the pull request;
- returns when a human reviewer has a blocking change request on the pull
  request (`_blocking_change_request_reviewer`);
- Grade D and F route through `_reserve_grade_recovery`, which is the one
  automatic directed recovery iterate per pull request, not the normal loop.

`src/pr_crew/review/workflow.py:345-365` adds the unchanged-head guard: when the
newest completed review at the current head is Grade B or C, a fresh review is
refused with `"unchanged head: latest completed review is grade X; post
/review-force to re-engage"`. This is the exact mechanism behind a pull request
that looks stuck: re-reviewing unchanged code produces a second opinion, not
progress.

`src/pr_crew/review/workflow.py:240-275` re-arms the loop when the head moves:
a new head with a prior Grade B or C review at or past the cap inserts a
`Grade ERROR` / `ReviewState.RESET` row and lets review run again. Pushing a
commit is therefore what unsticks a capped pull request, not another `/review`.

The cap itself is `[reviewer] max_iterations`, read through
`session.params["max_iterations"]` and `cfg.reviewer.max_iterations`. It is also
the denominator in the review footer's `iteration N/M`, so a posted comment
always tells you the live value.

## Problem-fit

`problem_fit` is a second axis the reviewer reports alongside the grade, with
`ProblemFit.FAIL` meaning the change does not address the problem it claims to.
It short-circuits auto-iterate (`publish.py:472-473`) and it excludes a pull
request from the merge train with reason `"wrong-problem"`
(`src/pr_crew/merge_train.py:155`). A Grade A with a failing problem-fit does
not land. It is rendered in the review footer as `problem-fit pass` or
`problem-fit fail`, with `(clamped)` appended when the reviewer's value was
clamped.

## Hold labels

| Label | Defined at | Effect |
| --- | --- | --- |
| `needs-operator` | `src/pr_crew/operator_escalation.py:338` | Parks the job for an operator answer; merge-train hold |
| `needs-human` | `src/pr_crew/review/runner.py:172` | Applied at the iteration cap and on a human change request; merge-train hold |
| `WIP` | `src/pr_crew/wip_label.py:13` | Applied while a writing job is in flight; merge-train hold |
| `Grade A` .. `Grade ERROR` | `src/pr_crew/review/grade_labels.py:12-19` | Crew policy signal, not a forge gate |

`src/pr_crew/merge_train.py:22-31`:

```python
HOLD_LABELS = frozenset(
    {
        "needs-human",
        "owner-decision",
        "blocked",
        "queue:wait",
        "needs-operator",
        WIP_LABEL_NAME,
    }
)
```

Any one of those present excludes the pull request with reason
`hold-label:<names>` (`merge_train.py:144`), short-circuiting before the forge
reviews API is consulted.

## Merge train eligibility

`merge_train.evaluate_candidate` (`merge_train.py:186-223`) requires all of:

- `latest_review.problem_fit != ProblemFit.FAIL`, else `"wrong-problem"` (line 155);
- `latest_review.grade == Grade.A`, else `"grade-<value>"` (line 157);
- `latest_review.head_sha == head_sha`, else `"stale-approval"` (line 159);
- no hold label (line 144);
- `continuous_integration_state == "success"`, else `"ci-<state>"` (line 177).

`plan_train` (lines 226-260) orders eligible candidates by approval age, then
`assemble_batch` (lines 263-310) merges each member in turn and ejects any that
conflicts with reason `"intra-batch-conflict"`. Landing squashes through the
forge merge API with the approved head as an atomic precondition, using
`[merge_train] token_path` when configured and falling back to `[git.operator]`.
`src/pr_crew/claims.py:860-873` notes that `resolve_bot_token` deliberately never
considers the operator identity, so landing has to be handed its token
explicitly. The reviewer identity is kept distinct from pull-request authors so
the forge's self-approval rules stay satisfied.

The required continuous-integration context strings are not hard-coded in
`merge_train.py`. It consumes a pre-aggregated state computed from
`[gates.coverage_contexts."<owner>/<repo>"]`.

## Claims

`src/pr_crew/claims.py:28`:

```python
_CLAIM_MARKER_PATTERN = re.compile(r"<!--\s*pr-crew-claim\s+(.*?)\s*-->", re.DOTALL)
```

The rendered comment (`format_claim_comment`, lines 154-204) is
`<!-- pr-crew-claim {json} -->` followed by a human-readable line such as
``pr-crew on `<holder>` claimed this pull request for ownership.`` The JSON
payload carries exactly `v`, `scope`, `holder`, `lease_seconds` and `state`
(lines 172-178). There is no job id and no absolute expiry timestamp: expiry is
the forge comment's own `updated_at` plus `lease_seconds`
(`Claim.is_expired`, lines 83-85). `holder` is the node identity from
`[claims] holder`, defaulting to the hostname.

Scopes are `issue-adopt` and `pr-ownership` (line 25). Lease defaults are 900
seconds for both (`claims.py:1120`, `claims.py:954`). Acquisition is a
write-then-verify race: post, re-list, and the lowest comment id among live
claims wins (line 591); the loser deletes its own comment. Winning also
supersedes another holder's expired claims (lines 604-621).
`steal_pr_ownership` (lines 1017-1070) forces a takeover regardless of expiry,
which is what the `--steal` flag on the review-side CLI commands reaches.

A human reads claim state from `pr-crew claims list [owner/repo]`, from
`pr-crew claims release <owner/repo> <number>`, or straight off the pull
request's comment thread.

## Gates on an incoming webhook delivery

`src/pr_crew/webhook_gates.py`, `passes_delivery_gates` (lines 155-287), in
order. A non-`None` return is a drop reason, persisted on the delivery row by
`update_delivery_drop_reason`:

1. `cancel` short-circuits to `_cancel_delivery`, which cancels every active
   review, iterate, resolve and fix-ci job on the pull request and records a
   durable per-pull-request loop stop.
2. The loop gate (lines 82-98) for `review`, `iterate`, `resolve`, `fix-ci`. A
   comment from a non-bot author whose name does not end in `-bot` counts as
   human and calls `resume_pr_loop`, clearing a previous `/cancel`. Otherwise a
   cancelled loop drops with `"review loop cancelled by operator"`.
3. The claim gate (lines 101-152): `"claim held by <holder>"` or
   `"failed to acquire claim: <message>"`.
4. Kind-specific handlers for `implement`, `plan`, `capture-issue`,
   `triage-issue`.
5. The synchronize gate (lines 258-271), quoted in full below.
6. Preview gates: `"repo not opted into [preview]"`, `"no active preview"`.
7. `"active review job already exists"` for a duplicate `review`.

The synchronize gate is the one that catches human pushes:

```python
if action == "synchronize":
    from pr_crew.review import db as rdb

    if rdb.latest_for_pr(repo, pr_number) is None:
        update_delivery_drop_reason(delivery_id, "no prior review")
        return "no prior review"
    cfg = load_config()
    bot_usernames = set(cfg.identities.keys()) | {
        identity.username for identity in cfg.identities.values()
    }
    if author and author not in bot_usernames:
        reason = f"synchronize by non-bot user {author!r}"
        update_delivery_drop_reason(delivery_id, reason)
        return reason
```

The bot set is the union of the `[git.identities.<name>]` config keys and each
identity's `username`. An account that is not one of those, including the
operator's own account and a general-purpose assistant bot that is not a crew
identity, gets its push dropped with
`synchronize by non-bot user '<name>'` and no review is enqueued.

## Slash commands

`src/pr_crew/webhook_commands.py:15-29`, `KNOWN_COMMANDS`, longest alternates
first so `/review-force` beats `/review`:

`/resolve-escalation`, `/review-force`, `/reset-review-count`, `/accept-scope`,
`/capture-issue`, `/cancel`, `/preview`, `/review`, `/resolve`, `/iterate`,
`/fix-ci`, `/implement`, `/plan`.

`_OPERATOR_ONLY` (lines 37-43) is `/resolve-escalation`, `/review-force`,
`/reset-review-count`, `/cancel`, `/accept-scope`. The check is a plain string
comparison of the comment author against a caller-supplied `operator_username`
(lines 286-288); when that value is unset, the command is rejected for everyone.

`ISSUE_ROUTABLE_COMMANDS` (lines 34-36) is
`/capture-issue`, `/implement`, `/plan`, `/resolve-escalation`. Everything else
is pull-request only and is dropped on an issue comment.

Per-command argument handling worth knowing:

- `/resolve [--harness NAME]` passes the harness through (lines 326-331).
- `/preview` takes platform tokens and `stop` (`_parse_preview_args`).
- `/implement [--queue]`: `/implement` is open to anyone, but `--queue` is
  honored only for the operator; for anyone else it is silently dropped and the
  job is held for triage (lines 314-324).
- `/resolve-escalation` appends any free text after the command as the
  resolution (`parse_resolve_escalation_body`, lines 171-183).
- A comment carrying `CHECKIN_MARKER` (`<!-- pr-crew:checkin:`) or
  `TRIAGE_ASSESSMENT_MARKER` (`<!-- pr-crew:triage-assessment -->`) is dropped
  before parsing, so the crew never commands itself.

Event-driven routes that need no comment (lines 264-270): `synchronize` maps to
`review`, `pr-closed` to `preview ... stop`, and the issue-opened, issue-edited
and issue-unlabeled actions to `triage-issue`.

## Scope guards

Two different guards get confused with each other.

**fix_ci file allowlist** - `src/pr_crew/fix_ci_scope.py`.
`compute_fix_ci_allowlist` (lines 137-161) is the union of every file the
original pull request changed, plus file paths extracted from the failure logs
by `extract_traceback_paths` (lines 74-134), but only for traceback files whose
package (`packages/<name>/`, `package_for_path`, lines 52-65) was already
touched by the pull request. A pull request that touched no `packages/<name>`
path gets no traceback expansion at all. `verify_fix_ci_scope` (lines 164-223)
re-checks the actual diff at publication and excuses an out-of-allowlist path
only when it is byte-identical to the verified base. On a violation the
publication is refused with `TerminalState.FAILURE` and error class
`fix_ci_scope_refused`, a refusal comment is posted
(`format_fix_ci_scope_refusal_comment`, lines 226-239), and neither the pull
request branch nor a holding branch is pushed; the worktree is left on disk for
inspection. **`/accept-scope` does not apply here.** `fix_ci_scope.py` has no
handling for it. The remedy is to re-run the repair with clarified scope, or to
do it by hand.

**iterate net-added-lines ladder** - this is what `/accept-scope` is for. When an
iterate round exceeds its per-round line growth, the work is pushed to
`holding/<branch>` instead of the pull request branch. `/accept-scope`
(job kind `accept_scope`) fast-forwards the pull request branch to that held
commit and records the accepted whole-pull-request total. It does not buy a
cumulative allowance for later rounds.

## Comment anatomy

Review footer, `src/pr_crew/review/marker.py:143-159`:

```python
return (
    "\n\n---\n"
    f"**pr-crew review** · {job_segment}grade **{grade.value}** · "
    f"problem-fit **{problem_fit.value}{clamped_segment}** · "
    f"iteration **{iteration_n}/{max_iterations}** · "
    f"sha `{short}` · state `{state.value}`"
)
```

which renders as

```text
**pr-crew review** · [job 670](...) · grade **B** · problem-fit **pass** · iteration **2/3** · sha `abc1234d` · state `completed`
```

`short` is `head_sha[:8]`. The job segment is a dashboard link when
`[pr_crew] dashboard_base_url` is set and `job **#670**` otherwise. A
budget-exhausted attempt posts a different marker instead, carrying no grade
(`render_aborted_marker`, lines 171-188):

```text
**pr-crew review aborted** · [job N](...) · reason **budget-exhausted** · attempt **2** · sha `abc1234d`
```

Test delta: marker `<!-- pr-crew:test-delta -->`, status context `test-delta`
(`src/pr_crew/test_delta.py:22-23`). The body carries added and removed test
sections, probable renames, a stale-baseline section when
`delta.stale_baselines` is non-empty, per-package counts, coverage movement, and
an acknowledgment section fed by a `test-removal-ack: <reason>` line in the pull
request body.

Operator escalation: check-in comments carry
`<!-- pr-crew:checkin:<event>:<marker_id> -->`
(`src/pr_crew/checkin_render.py:30`). A `needs_operator` terminal state edits the
run's status comment to
`⚠️ @<operator> **pr-crew** run <id> completed - needs operator action.`
(`render_terminal_update_body`, lines 526-559), with an escalation block
appended when the payload carries `blocked_actions` or `questions` keys
(lines 579-590). The grade-cap park posts
`render_review_escalated_body` (lines 318-357):

```text
⚠️ @<operator> **pr-crew review is parked** - escalated after <N> iterations at grade <grade> (sha `<sha8>`).
Post `/review-force` (operator) to re-engage automated review.
```

## Watchdog

`src/pr_crew/review/watchdog.py`. `classify_phase` (lines 67-239) sorts each
open pull request in `cfg.reviewer.repos_include` minus `repos_exclude` into a
phase. Thresholds:

- `cfg.reviewer.max_iterations` produces phase `cap-reached`, action `ping_cap`
  once and then `skip`;
- `auto_iterate_grace_minutes` gates the `iterate-pending` phase;
- `stuck_threshold_hours` produces `stuck`, action `ping_stuck` once;
- `_ERROR_RETRY_LIMIT = 2` (line 43): consecutive trailing Grade ERROR rows
  retry twice, ping once at three, and are skipped at four or more;
- `_ITERATE_TIMEOUT = 7200.0` (line 372) caps a watchdog-triggered synchronous
  iterate.

`_send_escalation_ping` (lines 463-536) notifies Discord, and for `ping_cap`
only, posts the check-in and applies `needs-human`, then inserts a
`ReviewState.ESCALATED` row so the ping never repeats.

## Engine controls

| Command | Source | Effect |
| --- | --- | --- |
| `pr-crew pause` | `cli_ops_commands.py:639-647` | Sets the `paused` setting; webhook deliveries are persisted, not dropped |
| `pr-crew resume` | `cli_ops_commands.py:650-673` | Clears the pause and replays held deliveries |
| `pr-crew arm` | `cli_ops_commands.py:676-691` | Writes the dead-man file |
| `pr-crew estop` | `cli_ops_commands.py:693-706` | Deletes it; every chokepoint halts |
| `pr-crew drain` | `cli.py:1049-1117` | The engine itself, long-running |
| `pr-crew recover --all` | `cli.py:1285-1294` | Resets orphaned in-progress rows to queued |
| `pr-crew requeue <id>` | `cli.py:1141-1176` | Retries a terminal job through the normal gates |
| `pr-crew skip <id>` | `cli.py:1120-1130` | Flips the row to `skipped` |
| `pr-crew cancel <id>` | `cli.py:1133-1138` | Flips the row to `killed_user` |
| `pr-crew claims list` | `cli_claims_commands.py` | Shows live, expired, released and superseded claims |

The dead-man file is `ENGINE-ARMED` (`src/pr_crew/estop.py:29`) at the package
root, overridable with the `PR_CREW_ESTOP_FILE` environment variable
(`estop.py:57-60`). Presence means armed; absence means halted, and the default
is halted. `engine_armed()` is a bare `exists()` check (lines 63-65);
`require_armed(action)` raises `EngineHaltedError` at every guarded primitive
(lines 68-79). A watchdog thread polls every `WATCHDOG_POLL_SECONDS = 2.0`
seconds and sends itself SIGTERM when the file disappears (lines 83-112), so an
e-stop reaches even a wedged loop. There is no expiry: it is presence or
absence, not a lease.

`pr-crew skip` and `pr-crew cancel` are both unconditional database writes with
no precondition check. Neither kills a running harness process. `cancel` is the
request; `pr-crew recover --all` is the orphan cleanup afterwards. `pr-crew
recover` with no `--all` is a no-op by code (`cli.py:1290`).

`pr-crew drain` refuses to start when `pr-crew-drain.service` is systemd-enabled
or of unknown enablement unless `--takeover` is passed, and `--takeover` does
not evict a lock holder (`cli.py:1069-1086`).

## Known defects

- `/reset-review-count` runs job kind `reset_review_count`, which applies no
  grade, and `apply_grade_label` only rewrites labels when it runs. A `Grade
  ERROR` label therefore survives the reset and has to be removed by hand.
- `pr-crew show <id>` has been observed returning "not found" for every id on at
  least one install. `_resolve_job_id` (`cli.py:68-90`) tries a job id first and
  then a pull-request number, so fall back to `pr-crew list` plus the dashboard
  when it misbehaves.
- A crew-dispatched review started from the command line does not count against
  the drain's parallel slot pool.

## Configuration keys a human reads

From `src/pr_crew/config.py` and the deployed `~/.pr-crew/config.toml`:

| Key | Default | Notes |
| --- | --- | --- |
| `[reviewer] max_iterations` | 3 (`config.py:374`, `config.py:1050`) | The grade loop cap; the footer's `iteration N/M` shows the live value |
| `[reviewer] operator_username` | none | The string every operator-only command is compared against |
| `[reviewer] identity` | none | Which `[git.identities.*]` block reviews run as |
| `[reviewer] auto_iterate_grace_minutes` | - | Grace window before the watchdog re-dispatches a lost iterate |
| `[reviewer] stuck_threshold_hours` | - | Idle threshold for the `stuck` phase |
| `[claims] lease_seconds` | 900 | Pull-request ownership lease |
| `[claims] adopt_lease_seconds` | 900 | Issue adoption lease |
| `[claims] holder` | hostname | The node identity written into claim comments |
| `[agent] drain_max_parallel` | 2 | Drain worker count, hard cap 16 |
| `[merge_train] token_path` | none | Token used for the landing merge call |
| `[gates.coverage_contexts."owner/repo"]` | none | Maps changed-path globs to required coverage contexts |

Git identities are per-harness sub-tables, not an array of tables:

```toml
[git.operator]
username = "..."

[git.identities.claude]
username = "claude-bot"
```

Each sub-table carries `username`, `email` and `token`. The deployed set of bot
usernames is `claude-bot`, `opencode-bot`, `hermes-bot`, `pi-bot`,
`reviewer-bot`, `qwen-code-bot`, `agy-bot`, `codex-bot`, `kimi-bot`. The
synchronize gate's bot set is the union of the sub-table keys (`claude`,
`opencode`, ...) and those usernames, so a push from any account outside that
union is dropped.

## Worktree layout

- `create_pr` and the other writing kinds: `~/.pr-crew/worktrees/<repo>/<job_id>`
- `review`, ephemeral: `~/.pr-crew/worktrees/review/<repo>-<pr>-<sha8>`
- Other runtime state under `~/.pr-crew/`: `config.toml`, `pr-crew.db`,
  `artifacts/<job_id>/<attempt>/`, `previews/`, `locks/`, `logs/`

Never edit inside one. The engine garbage-collects worktrees at drain startup.

## Branch protection, read live

`GET /api/v1/repos/schoen/schoen-lab/branch_protections` (repository admin
token required; a non-admin bot token gets "user should be an owner or a
collaborator with admin write of a repository") returned on 2026-09-22 for the
`main` rule:

```text
enable_status_check: True
status_check_contexts: ['CI / Test (Linux) (pull_request)',
                        'CI / Test (Windows) (pull_request)']
required_approvals: 0
block_on_rejected_reviews: True
block_on_outdated_branch: False
```

Nothing in the repository commits this list; it is live forge state. Every other
signal on a crew pull request - `Test delta`, the grade labels, the hold labels,
problem-fit - is crew policy enforced by the merge train, not by the forge.
Because `required_approvals` is zero, a human with the repository-admin token
can merge a pull request the merge train would refuse; a requested-changes
review still blocks.

## Escalation resolution

Both paths do the same thing: clear the hold label, restore the eligible label,
and requeue the same job with the answer appended to its context.

- Forge side: `/resolve-escalation <answer>` by the configured operator, on
  either a pull request or an issue.
- Host side: `pr-crew resolve-escalation <job-id> "answer"`, or
  `pr-crew resolve-escalation <owner/repo> <number> "answer"`
  (`src/pr_crew/cli.py:1233-1282`). Exits 1 when no parked escalation job
  matches.

Escalation artifacts are written to the job's worktree root: `NEEDS-INFO.md` for
missing requirements and `OPERATOR-ESCALATION.json` for a structured stop. The
structured payload carries a seven-field question proposal, which is what gets
rendered into the escalation comment.
