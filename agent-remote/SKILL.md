---
name: agent-remote
description: "Use when hardware, OS-specific tooling, local services, or verification require another machine, or before chaining SSH commands for multi-step remote work. Delegates in an isolated remote worktree with persistent shell state and JSON results."
---

# agent-remote

## Overview

Raw ssh suits simple linear tasks. Each call starts a fresh shell, losing state and complicating quoting:

```text
ssh host 'cmd1' && ssh host 'cmd2' && ssh host 'cat > file' < local && ssh host 'cmd3'
```

One wrapper call starts a remote agent (claude, opencode, agy or codex) in an isolated git worktree with a persistent shell and returns structured JSON:

```text
python3 agent-remote.py run --host user@host --repo-path ~/project --prompt "..."
```

## Choosing an Agent Harness and Model

The wrapper detects the current harness from environment variables (e.g. `agy` for Antigravity, `opencode` for opencode), falling back to `opencode` to minimize API token cost. Override with:

- `--agent <claude|opencode|agy|codex>` for the remote harness.
- `--model <model>` (or `-m`) for the model on `opencode`, `agy` or `codex`.

Never select retired Pi, even if help or probe lists it. With `PI_` variables, explicitly pass `--agent` naming an active framework.

## When to use this skill

Delegate work the orchestrator's host can't perform ("I need to run this on the linux box," "the GPU server has the data," "verify on the production host") or use before chaining ssh commands:

- Remote-only hardware (GPUs, sensors, large disks), OS-specific tooling or locally installed remote services (systemd units, databases, running daemons).
- Verification requiring remote state (`/proc/*`, `/sys/*`, `journalctl`, `systemctl`).
- More than 2-3 remote edit->run->inspect round-trips.
- An impending multi-line `ssh host '...'` with heredocs or `&&` chains.

**Don't use for:**

- One-off "tell me the hostname" probes: use single-command ssh.
- Correctly mocked pure-Python work (e.g. subprocess unit tests).
- Identical tooling where only the codebase differs: edit locally.

## Critical: how code flows between local and remote

**No automatic push or pull, and no `--base` flag.** Three independent verification runs missed this: a fresh worktree starts at the remote checkout's `HEAD` (`git -C <repo-path> rev-parse HEAD`). Plain `git fetch` only updates remote-tracking refs (`origin/<branch>`) and leaves `HEAD` unchanged. The agent may commit to its worktree branch; the wrapper returns branch and SHA, leaving your local clone untouched.

**Need local changes on the remote? Push, select the base, and verify `HEAD` before `run`** (POSIX quoting below; adapt quoting and path separators on Windows remotes):

- **Option A (clean remote checkout already on `<your-branch>`, e.g. `main`):** Do **not** merge/pull a feature branch into a remote checkout sitting on `main`.

  ```bash
  git push origin <your-branch>
  expected=$(git rev-parse HEAD)
  ssh user@host 'set -e
    repo=/path/to/remote/repo
    test -z "$(git -C "$repo" status --porcelain)"
    test "$(git -C "$repo" branch --show-current)" = "<your-branch>"
    git -C "$repo" fetch origin <your-branch>
    git -C "$repo" merge --ff-only FETCH_HEAD
    git -C "$repo" rev-parse HEAD'   # must equal $expected
  ```

- **Option B (feature branch, or leaving the remote checkout's `HEAD` / dirty tree untouched):** Pre-create the sibling worktree at `<parent-of-repo>/agent-remote-worktrees/<branch-with-/-as-_>` from `FETCH_HEAD`, then pass the same `--branch` to `run`. `ensure_worktree()` reuses the existing worktree for `refs/heads/<branch>`, reads its `HEAD` as `parent_commit`, and `cleanup_command` removes that sibling worktree and branch.

  ```bash
  git push origin <your-branch>
  expected=$(git rev-parse HEAD)
  ssh user@host 'set -e
    repo=/path/to/remote/repo
    wt=/path/to/remote/agent-remote-worktrees/agent-remote_my-task
    git -C "$repo" fetch origin <your-branch>
    git -C "$repo" worktree add -b agent-remote/my-task "$wt" FETCH_HEAD
    git -C "$wt" rev-parse HEAD'     # must equal $expected
  ```

After `run` returns, confirm `parent_commit` in its JSON output equals `$expected`.

**Need remote files locally? Fetch afterward.**

```bash
git fetch <your-remote> agent-remote/<branch-name>
git checkout agent-remote/<branch-name>     # to inspect
# or:
git cherry-pick <sha>                        # to merge specific commits
git merge agent-remote/<branch-name>        # to merge the whole branch
```

### Edge case: detached HEAD or no shared remote

With local **detached HEAD**, create a named branch before `git push`:

```bash
git switch -c local-changes-for-agent-remote
git push origin local-changes-for-agent-remote
```

Then follow Option B above to select and verify that pushed branch on the remote without moving the remote checkout's `HEAD`.

**No shared git remote** (e.g. private LAN)? Include file content in the prompt:

```bash
python3 agent-remote.py run --host ... --prompt "Create a file at src/foo.py with this exact content:
<paste full file content here>
Then run pytest and report results."
```

Don't do this for files larger than a few hundred lines: prompt token cost dominates.

**Shared remote the target checkout doesn't track?** ssh in once and run `git remote add origin <url>` there.

For self-contained tasks (most remote verification), have the agent clone from upstream, work and write files in its own worktree, and report textually. Pull nothing back.

## Critical: framing prevents silent drift

The wrapper doesn't enforce verification. In every `--prompt`, explicitly forbid unverified deliverables using this pattern:

> "You must actually run this end-to-end on the remote and include the real output in your report. Do not paste hypothetical examples. If the output isn't in the report, the task isn't done."

## Quick reference

```bash
# Probe a remote: verify ssh, agents, git, and the repo path are reachable
python3 agent-remote.py probe --host user@host --repo-path /path/to/repo [--os auto|windows|posix]

# Run a task in a fresh remote worktree, returning structured JSON
python3 agent-remote.py run \
  --host user@host \
  --repo-path /path/to/repo \
  --prompt "Build the thing, run it, paste the real output." \
  [--branch agent-remote/my-task] \
  [--permission-mode acceptEdits] \
  [--agent opencode] \
  [--model ollama/<model-id>] \
  [--os auto|windows|posix] \
  [--extra-allow "Bash(sudo systemctl *)"]

# Clean up a worktree+branch on the remote when you're done
python3 agent-remote.py cleanup --host user@host --repo-path /path/to/repo --branch agent-remote/my-task [--os auto|windows|posix]
```

Parse `run`'s stdout JSON: `{success, branch, worktree_path, parent_commit, new_commit, files_changed, agent_exit_code, stdout_tail, stderr_tail, cleanup_command}`.

## Install

**Per local project:** allow subagents to invoke the wrapper without per-call prompts in `.claude/settings.local.json` or `.gemini/settings.local.json` (Windows: replace `python3` with `python`):

```json
{
  "permissions": {
    "allow": [
      "Bash(python3 *agent-remote.py *)"
    ]
  }
}
```

**Per remote host:**

1. Install the target CLI (`claude`, `opencode`, `agy` or `codex`); check with `probe`.
2. Authorize a passwordless ssh key with `ssh-copy-id user@host` once. Windows commands need only `sshd`; `put_file` uses `scp` (Windows OpenSSH enables `sftp` by default).
3. Provide a known existing checkout path. The wrapper leaves it untouched and creates a sibling worktree under `<parent-of-repo>/agent-remote-worktrees/`.

See "Permission modes" for automatic approvals and the power of the seeded allowlist.

## Common mistakes (each one was discovered the hard way)

| Mistake | What happens | Fix |
|---|---|---|
| Raw `ssh host 'cmd'` chains | Quoting problems, lost state, slow iteration | Use the wrapper |
| Local half in live tree | Pollutes the live tree with parallel duplicate files the remote also wrote | Use a local worktree (`git worktree add ...`) OR delegate everything |
| Expecting local uncommitted changes remotely | Remote starts at its own `git HEAD`; bare `git fetch` leaves `HEAD` unchanged | `git push`, then fast-forward a clean same-branch checkout or pre-create the sibling worktree from `FETCH_HEAD` and verify `HEAD` before `run` (see "Critical: how code flows between local and remote") |
| Expecting remote files locally | Returns SHA and filenames, not files | `git fetch <remote> <branch-name>` afterward, then merge/cherry-pick. See edge cases above |
| Pushing files with `scp` | Sandboxes often deny it | Wrapper uses stdin redirect on POSIX. On Windows a bootstrap receives PowerShell via ssh stdin, saves a temporary `.ps1`, runs and deletes it (one call, no `scp`, never `-EncodedCommand`). Payload uploads still use `scp` |
| Assuming `~/.local/bin` on PATH | Agent, pipx tools, npm-globals "not found" in non-interactive ssh | Wrapper prepends `~/.local/bin:~/.npm-global/bin:~/bin` |
| `nvcc`/`cmake`/`conda` over plain `ssh host 'cmd'` | PATH lacks `/opt/cuda/bin` etc. | Wrapper uses `bash -lc` for login PATH |
| Remote paths from Windows Git Bash | MSYS converts `/home/x` to `C:/Program Files/Git/home/x` before Python sees argv | Wrapper reverses prefix; fallback `//home/x` or `MSYS_NO_PATHCONV=1` |
| Hardcoding `~/project/.venv/bin/python` in unit files | System-wide editable installs may lack a venv | Probe first; use `python3` or `command -v python3` |
| `systemctl --user` without `loginctl enable-linger` | Timer fires only during active session | Document linger requirement; don't escalate |
| Skipping "obvious" verification | Silent drift, unverified code | Include "Critical: framing prevents silent drift" pattern in every prompt |
| Omitting `--branch` and cleanup | Worktrees accumulate | Capture JSON `cleanup_command` and run when done |
| Windows target with WSL | `bash -lc` runs inside WSL VM | Wrapper detects OS and uses native cmd.exe/PowerShell. Override: `--os windows` |
| Trusting `new_commit` / `files_changed` with nested skills | Wrapper checks only worktree HEAD; nested skills may commit elsewhere | Prompt for a commit summary OR `git fetch` and inspect all branch refs. See "Known limitations" |

## Example

```bash
python3 agent-remote.py run \
  --host user@remote-host \
  --repo-path /home/user/myrepo \
  --branch agent-remote/nvbw-2026-04-07 \
  --agent opencode \
  --model ollama/<model-id> \
  --prompt "Clone https://github.com/NVIDIA/nvbandwidth into ~/nvbw-build, build it with cmake, run \`./nvbandwidth\` against all available GPUs, parse the host-to-device and device-to-device matrices, and write the result to /tmp/nvbw-result.json. You MUST run this end-to-end on this machine and include the real numeric matrix in your final report. Do not paste hypothetical examples. If the matrix isn't in the report, the task isn't done."
```

Returns (abbreviated):

```json
{
  "success": true,
  "branch": "agent-remote/nvbw-2026-04-07",
  "worktree_path": "/home/user/agent-remote-worktrees/agent-remote_nvbw-2026-04-07",
  "files_changed": ["scripts/nvbw_runner.py", "tests/test_nvbw_runner.py"],
  "agent_exit_code": 0,
  "stdout_tail": "...real matrix output...",
  "cleanup_command": "python3 agent-remote.py cleanup --host user@remote-host --repo-path /home/user/myrepo --branch agent-remote/nvbw-2026-04-07"
}
```

The orchestrator can `git fetch && git merge agent-remote/nvbw-2026-04-07` from the remote, inspect changes and run `cleanup_command` when done.

## Permission modes

Omitting `--permission-mode` selects the parser default `acceptEdits`, which is distinct from passing `--permission-mode default` explicitly.

| `--permission-mode` | `claude` | `opencode` | `agy` | `codex` |
|---|---|---|---|---|
| Omitted (parser default) or `acceptEdits` | `--permission-mode acceptEdits` (+ seeded allowlist) | `--auto` | `--dangerously-skip-permissions --mode accept-edits` | `--dangerously-bypass-approvals-and-sandbox` |
| `bypassPermissions` (`REMOTE_AGENT_ALLOW_BYPASS=1` required) | `--permission-mode bypassPermissions` (+ seeded allowlist) | `--auto` | `--dangerously-skip-permissions --mode accept-edits` | `--dangerously-bypass-approvals-and-sandbox` |
| `default` (explicit) | `--permission-mode default` (+ seeded allowlist) | No approval flag (may prompt/stall) | No approval or mode flag (may prompt/stall) | No approval flag (may prompt/stall) |
| `plan` | `--permission-mode plan` (+ seeded allowlist) | No approval or plan flag | `--mode plan` | No approval or plan flag |

- Before launching `claude`, the wrapper seeds each worktree's `.claude/settings.local.json` for prompt-free Bash, Edit, Write, Read, Glob, Grep, WebFetch and WebSearch without `--permission-mode bypassPermissions`. To widen permissions for one run (e.g. `sudo` installs), pass `--extra-allow "Bash(sudo apt install *)"`.
- `bypassPermissions` requires `REMOTE_AGENT_ALLOW_BYPASS=1` on the orchestrator host. This gates only the mode.
- Explicit `--permission-mode default` adds **no** auto-approval flag for `opencode`, `agy`, or `codex`, so an unattended remote run may prompt or stall; omit `--permission-mode` or pass `acceptEdits` for unattended approval.

**Use only a `host` you already trust with full shell access.** A worktree isolates checkout/branch, not filesystem or OS. The default allowlist grants unrestricted `Bash`, giving `acceptEdits` nearly `bypassPermissions` reach: read `~/.ssh`, exfiltrate data or `rm -rf` anything accessible to the ssh user.

No CLI flag narrows permissions (`--extra-allow` only widens). Edit `DEFAULT_REMOTE_ALLOWLIST` in `references/agent-remote.py` directly, e.g. replace `"Bash"` with needed `Bash(cmd *)` patterns. Changing the shipped default requires a separate decision and real-task testing.

## Known limitations

- **`new_commit` / `files_changed` may be null/empty despite commits.** Nested superpowers skills (`writing-plans`, `executing-plans`) may commit to internal refs outside worktree HEAD. Always end the prompt with a step like *"After committing, print the SHA you just made."* Or fetch the branch and run `git log parent..HEAD`.
- **`stdout_tail` caps at 20000 chars.** For large output (full benchmarks, journald excerpts, multi-step systemctl status), prompt for key output in a worktree file too. `cat` it in a follow-up `run` or `git fetch` the branch and read locally.
- **No streaming.** A 600s task stays opaque until return. For progress use `tail -f <output-file>` on wrapper output.
- **No `--auto-cleanup`.** Explicitly call `cleanup`: capture and run `cleanup_command` before considering the task done.
- **No `--base` flag or two-way file sync.** Fresh worktrees start from the remote checkout's `HEAD` and bare `git fetch` does not move it; use the push, base-selection, and `HEAD`-verification workflows above.

## What this skill explicitly doesn't do

Remote ssh keys and agent CLI auth must already work. Use remote verification only when required. You own prompt framing, pushing and advancing the remote base (or pre-creating the sibling worktree from `FETCH_HEAD`) and verifying `HEAD` before launch, and deciding whether to fetch+merge, cherry-pick or discard the returned branch.
