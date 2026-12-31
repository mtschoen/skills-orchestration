---
name: project-lock
description: "Use when making changes in any project, querying or clearing agent locks, or coordinating with a human using the checkout. Checks and acquires locks before writes, chooses wait or worktree, renews estimates and releases locks on exit."
---

# project-lock

## When to use

Coordinate writes at each project or Git worktree root, especially outside your starting directory. Also use for locked-project lists, busy repo checks, clearing abandoned locks and sharing a checkout with a human (editor open, tests running). No lock file represents the human.

## Non-negotiable rule

Before the first write, mutating command, branch operation, dependency install, formatter or generated-file update in **every project you touch**:

1. Resolve this skill's `scripts/project-lock.py` path.
2. Run `python3 <script> check <target-path>`.
3. If free, acquire before changing anything.
4. If locked, follow the reported advice before editing.

Read-only inspection needs no lock.

## Enforcement

Optional `PreToolUse` hook: `hooks/pre_tool_use.py` (matcher `Edit|Write|NotebookEdit|Bash`). Modes: `PROJECT_LOCK_ENFORCE=deny` (default), `warn`, `off`. Internal errors fail open and report hook failure (exit 1). If unwired in a skill pack, check for the installer's hook offer flow. Use it instead of suggesting manual registration: it checks registration and records yes / no / later so the user is asked at most once.

**File tools** (`Edit`/`Write`/`NotebookEdit`): deny edits under another session's lock. By default deny unlocked edits too, returning the exact acquire command (include `--session` when the payload has a session id).

**Git administration state:** the governing checkout owns the path's `.git`. For shared refs, config and worktree registry, that's the main worktree; an ordinary linked-worktree lock can't authorize shared edits. Direct file-tool writes are:

- **allowed** if this session holds the governing checkout's lock;
- **allowed** if nothing in the repository is locked;
- **denied** if another session holds the governing checkout;
- **denied** if the governing checkout is unlocked but another worktree in this repository is locked. Claim the governing checkout first.

Acquiring that lock is the only override, including for edits Git commands can't make (`.git/info/exclude`, `.git/hooks/*`, or a `config` too malformed for `git config`).

The check runs only for a path component ending in `.git`. It covers private and common Git directories (`--git-dir`, `--git-common-dir`) and the root `.git` marker, whose file form repoints the whole worktree. It excludes Bash: a word-level classifier can't distinguish Git's own writes from raw overwrites.

**Scratch exception:** existing `.agent-lock/` markers govern everywhere, including non-Git projects. With no registration above the target, even non-Git file writes require acquisition by default unless **both** hold:

- No `.git` above the target (`has_git_ancestor()` is false).
- `is_under_temp_dir()` finds it under `$TMPDIR` or `tempfile.gettempdir()` on any platform, or `/tmp`, `/private/tmp` or `/var/folders` off Windows.

A Git fixture under `/tmp` stays enforced. A stray `.git` above a temp root (e.g. empty `~/.git`) disables the exception throughout that tree. Paths resolve first, so a repo symlink into a qualifying temp root counts as scratch.

**Bash:** split on `;`, `&`, `|` and newlines. Classify each segment independently. Deny only non-read-only commands with a foreign-locked cwd or an absolute path under a registered foreign lock (expand `~` and `$VAR` before comparison). Unlocked Bash is allowed so acquisition can run.

From outside a foreign jurisdiction, relative or quoted paths and absolute paths containing spaces can escape detection: the scan treats spaces as token boundaries. Hold every lock your command spans, especially for recursive operations (`rm -rf`, `git clean`, formatter sweeps, `git add -A`).

## Acquire

Give other agents enough context to choose waiting or isolation:

```bash
python3 <script> acquire <project-path> \
  --reason "fix XYZ and run its focused tests" \
  --duration 30s \
  --strategy wait
```

- `--strategy wait`: short change or shared-state operation.
- `--strategy worktree`: session's main project or lengthy work.
- `--strategy auto`: duration alone decides. Up to five minutes recommends waiting; longer recommends a worktree.

Optional `--session` and `--owner-pid` override harness variables. For omitted flags `acquire` uses recognized variables (Claude Code: `CLAUDE_CODE_SESSION_ID` and `CLAUDE_PID`; see `--help` for order). These let `check`/`list`/`watch` and the hook distinguish same-user sessions on one host.

Capture the returned `lock id` to prove ownership for renew and release. Git paths resolve to the current worktree root; each worktree needs its own lock.

## When another lock exists

`check` exits `3` and prints owner, reason, expected completion, branch and advice.

- **wait**: `python3 <script> wait <path> --timeout 5m`, or do unrelated read-only work and check again.
- **worktree**: create a separate branch and Git worktree. Acquire inside it before writing.
- **overdue**: the estimate was wrong; the lock isn't free. Contact the owner or ask the user. Force-clear only after verifying abandonment.

Never reuse Git's internal `.lock` files. `git worktree lock` prevents pruning, not concurrent edits.

## Keep and release

Renew before the estimate expires:

```bash
python3 <script> renew <path> --lock-id <id> --duration 20m
```

Release immediately after the last mutation, even on failure or abandonment:

```bash
python3 <script> release <path> --lock-id <id>
```

Use the hook installation's own script. With a matching current token the hook accepts this exact standalone command even across sessions. No extra arguments, shell expansions or chained commands qualify. The CLI rechecks ownership inside the mutation transaction; a wrong token never authorizes release.

In a Codex workspace sandbox grant write access to shared project-lock state and the repository's Git `info/exclude` file (see README's Codex workspace sandbox section). Never evade denial with a session-private registry.

Track each project path and lock id separately. Release all before wrapping up.

## Watch and override

List once or run the refreshing terminal dashboard:

```bash
python3 <script> list
python3 <script> watch
```

Only after independently verifying abandonment may the user or supervising agent clear a lock:

```bash
python3 <script> release <path> --force \
  --expect-lock-id <the id you verified> \
  --reason "owner session exited; verified pid gone"
```

Both flags are required: `--reason` is recorded; `--expect-lock-id` compares and swaps so a lock replaced since verification survives. With unreadable `owner.json` there's no id to compare, so `--reason` alone suffices.

Every force-clear appends to `audit.jsonl` in the per-user state directory before removal. Audit failure leaves the lock standing.

`check` reports `owner pid: <pid> (<state>)`:

- **gone**: missing process or reused pid. Strong evidence for force-clear.
- **running**: live process matches recorded start identity.
- **running-unverified**: pid in use but identity unconfirmed. Treat as running.
- **unknown**: no nominated process (default), another host or unsupported platform. Linux, macOS and Windows supply start identity.

Liveness is **opt-in**, default `unknown`. `acquire` uses a recognized harness variable (Claude Code: `CLAUDE_PID`) if `--owner-pid` is omitted. Pass it explicitly only to nominate a different durable process:

```bash
python3 <script> acquire <path> --reason "..." --duration 30m --owner-pid $AGENT_SESSION_PID
```

Nominate the agent session, its supervisor or nothing. Never nominate the command itself: `acquire` exits after writing the marker, falsely signaling `gone`.

On Windows use a real Win32 pid (Python `os.getpid()` or PowerShell `$PID`). Git Bash/MSYS `$$` uses an emulated namespace and can report `gone` for a live shell.

Never force-clear on elapsed `expected_until` alone. A dead owner is evidence, never an automatic verdict; `recommendation` ignores it.

## Protocol and limitations

The nearest enclosing Git worktree governs content only. Its lock stops at nested `.git` boundaries, even for worktrees checked out as subfolders. Shared state belongs to the governing checkout (see Enforcement). Use `check`'s ancestor and nested lock reports to clear subtree-wide operations manually first.

Acquisition atomically creates `<root>/.agent-lock/` with `owner.json` metadata. Git's local `.git/info/exclude` entry keeps the marker out of status. One SQLite file (`mutation_guard`) in the per-user state directory briefly serializes `acquire`, `renew` and `release` across all projects on the machine. Even two different projects take turns; transactions prevent stale owners overwriting replacements. The same state directory holds the `list` and `watch` registry.

Locks are advisory, not a security boundary. NFS, SMB and cloud-sync folders may weaken atomicity. Use a transactional coordinator with fencing for cross-host deployments or irreversible external operations.

A `PreToolUse` allow decision covers only writes represented in tool input at that instant. It cannot prevent races or govern:

- arbitrary shell redirection or runtime-computed paths;
- writes by Python, Node, build tools, test runners, package managers, formatters or editors;
- subprocesses and background jobs;
- previously opened file descriptors or writable memory mappings;
- link and rename races between approval and write;
- another terminal, IDE, human or agent outside the interceptor.

**Treat a human-driven checkout as held** (open editor, tests in flight, uncommitted changes you didn't make). Ask before writing. No explicit handoff means held, and authorization is per-action: "go ahead, merge it" covers that merge, not a write an hour later. For always-open editors, IDEs or dev servers, judge activity by `git status` and this turn's conversation, not process presence.

Before a long shared-checkout run (full build, batch suite, anything leaving inconsistent state for minutes), announce it and estimate duration: "suite running in my checkout, roughly 20 minutes, please do not edit there until I report back".

## Works with

- **fleet-orchestration** runs `git status --porcelain` and `git worktree list` in every target repo (locks do not represent humans or unlocked/external worktrees), runs `project-lock.py check <repo>` when installed, and follows its `wait`/`worktree`/`overdue` advice instead of pre-baking over a `wait`. Extra ad hoc heuristics (`git stash list`, treating any linked worktree as a conflict) apply only when this skill isn't installed.
- **Warm worktree pool slots:** Acquire on the slot path before writing, updating or deleting `.worktree-reserved`, and release the lock last, after the final reset and marker deletion (see fleet-orchestration's "Persistent warm worktree pools"). An active or overdue slot lock blocks reaping; `stale-after` (24h) guides marker reaping only and never replaces independent verification before `--force` release.

Both rely on this skill as the canonical write-coordination mechanism.
