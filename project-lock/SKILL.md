---
name: project-lock
description: "Use when making changes in any project, querying or clearing agent locks, or coordinating with a human using the checkout. Checks and acquires cooperative locks before writes, chooses waiting or worktree isolation, renews estimates, and releases locks on exit."
---

# project-lock

## When to use

Use before making changes in any project or repository, especially when a session reaches outside its starting working directory. Also use when the user asks which projects are locked, whether a repo is busy, or to clear an abandoned agent lock, and when a person is driving a checkout themselves with an editor open or a test run in flight, where no lock file represents them.

Coordinate agent writes with an advisory lock at the project or Git worktree root.

## Non-negotiable rule

Before the first write, mutating command, branch operation, dependency install, formatter, or generated-file update in **every project you touch**:

1. Resolve this skill's `scripts/project-lock.py` path.
2. Run `python3 <script> check <target-path>`.
3. If free, acquire before changing anything.
4. If locked, follow the reported advice. Do not edit first and negotiate later.

Reads and non-mutating inspection do not require a lock.

## Enforcement

Installations may wire `hooks/pre_tool_use.py` as a `PreToolUse` hook (matcher `Edit|Write|NotebookEdit|Bash`). It denies edits governed by another session's lock, and denies unlocked edits with the exact acquire command to run (including `--session` when the payload carries a session id). Bash commands are split on `;`, `&`, `|` and newlines, each segment classified independently; a Bash call is denied only when the session's cwd sits in a foreign jurisdiction and the command is not read-only, or when a non-read-only command references an absolute path (including `~`- or `$VAR`-prefixed forms, expanded first) under a registered foreign lock. Modes: `PROJECT_LOCK_ENFORCE=deny` (default), `warn`, `off`. The hook fails open on its own errors, reporting a failed hook (exit 1). If the hook is not wired and this skill arrived in a skill pack, check for the pack installer's hook offer flow (a command that checks hook registration and records the user's yes / no / later decision) and use it instead of suggesting manual registration, so the user is asked at most once.

**Git administration state** (refs, config, worktree registry, shared by every worktree) answers to the *governing checkout*, the one whose `.git` the path belongs to (for repository-wide state, the main worktree), not to whichever lock sits above the path. Holding its lock means being in charge of the repository. A direct file-tool write is:

- **allowed** when this session holds the governing checkout's lock;
- **allowed** when nothing anywhere in the repository is locked;
- **denied** when another session holds the governing checkout;
- **denied** when the governing checkout is unlocked but another worktree of the repository is locked, so a linked-worktree session cannot rewrite shared state under whoever else is active. Claim the governing checkout first.

There is deliberately no separate override: acquiring that lock *is* the way in, keeping authority explicit and visible. This matters because some legitimate edits have no Git command (`.git/info/exclude`, `.git/hooks/*`, a `config` too malformed for `git config` to repair).

The rule covers the common and private Git directories (`--git-dir`, `--git-common-dir`) and the `.git` marker at a worktree root (its file form repoints the whole worktree). Bash is deliberately excluded: Git itself writes to `.git` constantly, and a word-level classifier cannot separate that from a raw clobber. The check runs only when a path component ends in `.git`.

An existing lock is enforced everywhere: any `.agent-lock/` marker governs its jurisdiction, Git checkout or not. *Unlocked* writes with nothing registered above the target are also denied with an acquire recipe by default, including in non-Git directories. The only carve-out is true scratch, requiring **both**: no `.git` anywhere above it (`has_git_ancestor()`) **and** a location under a recognized system temp directory (`$TMPDIR` or `tempfile.gettempdir()` everywhere; also `/tmp`, `/private/tmp`, `/var/folders` off Windows; `is_under_temp_dir()`). A checkout under a temp mount stays enforced.

Carve-out limitations: a stray `.git` above a temp root (e.g. an accidental empty `~/.git`) disables it for the whole temp tree beneath; a symlink inside a real repo that resolves into a temp root is treated as scratch.

Enforcement does not cover Bash writes that reach a foreign jurisdiction from outside via relative or quoted paths, and absolute paths containing spaces escape the token scan. Think before you Bash: hold the locks of every jurisdiction your command spans, especially for recursive operations (`rm -rf`, `git clean`, formatter sweeps, `git add -A`).

Unlocked Bash is allowed by design (acquiring a lock takes a command): the unlocked-write deny applies only to file tools (`Edit`/`Write`/`NotebookEdit`). Bash enforcement engages only against foreign jurisdictions, never against the absence of a lock.

## Acquire

Give other agents enough context to decide whether to wait or use a worktree:

```bash
python3 <script> acquire <project-path> \
  --reason "fix XYZ and run its focused tests" \
  --duration 30s \
  --strategy wait
```

- `--strategy wait` for a short change or shared-state operation.
- `--strategy worktree` when this is the session's main project or lengthy work.
- `--strategy auto` when duration alone should decide: up to five minutes recommends waiting, longer a worktree.

`--session` and `--owner-pid` are optional: when omitted, `acquire` reads a recognized harness environment variable (Claude Code sets `CLAUDE_CODE_SESSION_ID` and `CLAUDE_PID`; `--help` lists the candidate order); explicit flags take precedence. This is how `check`/`list`/`watch` and the hook tell your lock from another session of the same user on the same host.

Capture the returned `lock id`; it proves ownership for renew and release. A Git path resolves to its current worktree root, so separate worktrees have separate locks.

## When another lock exists

`check` exits `3` and prints owner, reason, expected completion, branch, and advice.

- **wait**: `python3 <script> wait <path> --timeout 5m`, or do unrelated read-only work and check again.
- **worktree**: create a separate branch and Git worktree, and acquire a lock inside it before writing there.
- **overdue**: the estimate was wrong; the lock is not free. Contact the owner or ask the user. Force-clear only after verifying the session is abandoned.

Never reuse Git's internal `.lock` files. `git worktree lock` prevents pruning; it does not coordinate agent edits.

## Keep and release

Renew before the estimate expires:

```bash
python3 <script> renew <path> --lock-id <id> --duration 20m
```

Release immediately after the last mutation, including on failure or when abandoning the task:

```bash
python3 <script> release <path> --lock-id <id>
```

The hook accepts this exact simple command even from a different session when
the token matches the current lock. Use the script of the hook's own
installation, and run release separately: extra arguments, shell expansions and
chained commands do not get this exception. The CLI rechecks ownership inside
the mutation transaction; a wrong token never authorizes release.

In a Codex workspace sandbox, grant write access to the shared project-lock
state directory and the repository's Git `info/exclude` file (see README's Codex
workspace sandbox section). Do not switch to a session-private registry to evade
a denial.

With multiple projects, track each path and lock id separately and release all of them before wrapping up.

## Watch and override

List once, or run the refreshing dashboard:

```bash
python3 <script> list
python3 <script> watch
```

After independently verifying a lock is abandoned, the user or supervising agent may clear it:

```bash
python3 <script> release <path> --force \
  --expect-lock-id <the id you verified> \
  --reason "owner session exited; verified pid gone"
```

Both flags are required. `--reason` is recorded; `--expect-lock-id` is a compare-and-swap, so a lock that turned over after you verified it makes the override fail instead of discarding the replacement. A lock with an unreadable `owner.json` has no id, so `--reason` alone gates it.

Every force-clear is appended to `audit.jsonl` in the per-user state directory before the lock is removed, so no override succeeds unaudited; an unwritable trail fails the override and leaves the lock.

`check` reports `owner pid: <pid> (<state>)`:

- **gone**: no such process, or the pid belongs to a *different* process than nominated. Strong evidence of abandonment, the evidence a force-clear wants.
- **running**: the nominated process is alive, confirmed by recorded start identity.
- **running-unverified**: something holds that pid, identity unconfirmed. Treat as running.
- **unknown**: no process was nominated (the default), the lock was taken on another host, or this platform cannot answer (start identity is read on Linux, macOS and Windows).

Liveness is **opt-in**. `acquire` fills `--owner-pid` from a recognized harness variable (`CLAUDE_PID`) when omitted; pass it explicitly only to nominate a different durable process:

```bash
python3 <script> acquire <path> --reason "..." --duration 30m --owner-pid $AGENT_SESSION_PID
```

Never nominate the process running the command itself: `acquire` exits once it writes the marker, so every healthy lock would read `gone` and invite force-clearing live work. Nominate the agent session or supervising process, or nominate nothing.

On Windows, pass a real Win32 pid (Python's `os.getpid()`, PowerShell's `$PID`). `$$` in Git Bash or MSYS is that shell's emulated pid and reports `gone` for a live shell.

Never force-clear merely because `expected_until` passed. A dead owner process is evidence for your judgement, never an automatic verdict: `recommendation` deliberately ignores it.

## Protocol and limitations

Jurisdiction is the nearest enclosing Git worktree and covers that worktree's *content* only; repository-wide state belongs to the governing checkout (see Enforcement). A lock governs everything under its root except nested worktrees (their `.git` boundary stops it), and an ancestor checkout's lock never reaches inside a worktree checked out as a subfolder. `check` reports related ancestor and nested locks so subtree-wide operations can be cleared manually first.

Acquisition atomically creates `<root>/.agent-lock/` with metadata in `owner.json`; Git repositories get a local `.git/info/exclude` entry so the marker doesn't dirty status. A per-user SQLite transaction serializes acquire, renew, and release so a stale owner cannot overwrite a replacement. The same state directory holds the registry used by `list` and `watch`.

This is cooperative coordination, not a security boundary. NFS, SMB and cloud-sync folders may weaken atomicity. Use a transactional coordinator with fencing for cross-host deployments or irreversible external operations.

The `PreToolUse` hook governs only writes a harness represents in tool input. It cannot govern:

- arbitrary shell redirection, or paths a command computes at runtime;
- writes by Python, Node, build tools, test runners, package managers, formatters, or editors;
- subprocesses and background jobs;
- file descriptors opened before the decision, or writable memory mappings;
- link and rename races between the allow decision and the write;
- another terminal, IDE, human, or agent outside the interceptor.

An allow decision is a point-in-time cooperative snapshot, not protection against a racing writer.

A human working in the same checkout is the clearest case. When a person is driving a checkout (editor open, test run in flight, uncommitted changes you did not make), treat it as held and ask before writing. Absence of a stated handoff is a hold, not permission, and authorization is per-action: "go ahead, merge it" covers that merge, not the next write an hour later. A clarifying question is cheap; clobbering a live session is not.

Read state, not process presence: an editor, IDE or dev server left open all session says nothing about whether the person is mid-task; their `git status` plus what they said this turn does. Before starting a long run of your own in a shared checkout (full build, batch suite, anything that leaves the tree inconsistent for minutes), say so with an estimate ("suite running in my checkout, roughly 20 minutes, please do not edit there until I report back").

`acquire`, `renew`, and `release` all serialize through one global SQLite file in the per-user state directory (`mutation_guard`), so lock mutations across all of a user's projects are never truly concurrent; each holds it only briefly.

## Works with

- **fleet-orchestration** uses this skill as its pre-flight check: before dispatching across repos it runs `project-lock.py check <repo>` and follows the advice, falling back to git heuristics only when this skill isn't installed.
- **Warm worktree pool slots** (fleet-orchestration's "Persistent warm worktree pools") take this lock on the slot path before writing, alongside the `.worktree-reserved` marker that claims the slot: the marker records that the slot is spoken for and survives sessions; the lock coordinates writes. The marker's `stale-after` window (24h) is an operator hint for reaping the *marker* only; like `expected_until`, its elapse does not make the lock safe to force-clear without independent verification. The marker's field spec lives with the pool protocol.

These are consumers of this skill, the canonical write-coordination primitive, not alternative lock mechanisms.
