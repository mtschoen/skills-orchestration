---
name: agent-remote
description: "Use when hardware, OS-specific tooling, local services, or verification require another machine, or before chaining SSH commands for multi-step remote work. Delegates to a remote agent in an isolated worktree with persistent shell state and structured results."
---

# agent-remote

## Overview

The wrapper spawns an agent session (claude, opencode, agy, or codex) on the remote host, in an isolated git worktree, with a warm shell where state persists across commands, and returns a structured JSON result.

Raw ssh chains (`ssh host 'cmd1' && ssh host 'cmd2' && ...`) start a fresh shell per call: no persistent state, quoting hell, environment re-derived every time. Fine for very simple linear tasks; it falls apart on iteration. Instead, make one call:

```text
python3 agent-remote.py run --host user@host --repo-path ~/project --prompt "..."
```

## Choosing an Agent Harness and Model

The script auto-detects your agent platform from environment variables (e.g. `agy` in an Antigravity session, `opencode` in an opencode session); if it can't, it defaults to `opencode` to minimize API token costs. You are not restricted to that default:

- `--agent <claude|opencode|agy|codex>` chooses the remote execution framework.
- `--model <model>` (or `-m`) overrides the remote agent's LLM model (`opencode`, `agy`, and `codex`).

Pi is retired and must not be selected even if the wrapper's help or probe output lists it. In a pi environment (`PI_` variables), pass `--agent` with an active framework explicitly instead of relying on auto-detection.

## When to use this skill

Use when delegating work to a different machine because of hardware, OS-specific tooling, locally-installed services, or anything else that physically can't be done on the orchestrator's host. Triggers include "I need to run this on the linux box," "the GPU server has the data," "verify on the production host," any task where verification requires touching a remote machine, or when about to chain multiple ssh commands for multi-step remote work.

- The task touches hardware only the remote has (GPUs, sensors, large disks) or services managed there (systemd units, databases, running daemons).
- Verification requires real OS-level state on the remote (`/proc/*`, `/sys/*`, `journalctl`, `systemctl`).
- The work takes more than 2-3 round-trips of edit->run->inspect on the remote.
- You're about to type a multi-line `ssh host '...'` command with embedded heredocs or `&&` chains.

**Don't use it for:**

- One-off "tell me the hostname" probes: use single-command ssh.
- Pure-Python work that's been mocked correctly (mocked subprocess tests don't need real hardware).
- Hosts with the *same* tooling where only the codebase differs: edit locally.

## Critical: how code flows between local and remote

**The wrapper does NOT push your local changes to the remote, and does NOT pull remote-authored files back.** It creates a worktree from the *remote's existing HEAD*; the remote session may commit to the worktree branch; the wrapper returns branch name and SHA. Your local clone is untouched. This is the most common pitfall.

**If the task needs your local changes, push first:**

```bash
git push origin <your-branch>
ssh user@host 'git -C /path/to/remote/repo fetch'
# (or rely on the remote's checkout pulling main on its own schedule)
```

**To get remote-authored files back, fetch after:**

```bash
git fetch <your-remote> agent-remote/<branch-name>
git checkout agent-remote/<branch-name>     # to inspect
# or:
git cherry-pick <sha>                        # to merge specific commits
git merge agent-remote/<branch-name>        # to merge the whole branch
```

### Edge case: detached HEAD or no shared remote

In **detached HEAD**, `git push` needs a named branch first:

```bash
git switch -c local-changes-for-agent-remote
git push origin local-changes-for-agent-remote
```

With **no shared git remote with the target host** (e.g. a private LAN with no Git host), put the file content in the prompt:

```bash
python3 agent-remote.py run --host ... --prompt "Create a file at src/foo.py with this exact content:
<paste full file content here>
Then run pytest and report results."
```

**Don't use this for files larger than a few hundred lines**: prompt token cost dominates.

With **a shared remote the remote checkout doesn't track**, ssh in once and `git remote add origin <url>` there.

**Or, simplest of all:** make the task self-contained. The remote agent clones what it needs from upstream, works in its own worktree and reports textually; pull nothing back. Most "verify on the remote" tasks fit this shape.

## Critical: framing prevents silent drift

Delegated agents rationalize *"I'll write the code and trust it works on the other platform."* To prevent this silent drift, **the prompt you pass must explicitly forbid unverified deliverables.** Required phrasing pattern:

> "You must actually run this end-to-end on the remote and include the real output in your report. Do not paste hypothetical examples. If the output isn't in the report, the task isn't done."

Agents that saw this framing resisted drift; agents that didn't, drifted. The wrapper does not enforce it: embed it in `--prompt` yourself.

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

`run` prints JSON on stdout: `{success, branch, worktree_path, parent_commit, new_commit, files_changed, agent_exit_code, stdout_tail, stderr_tail, cleanup_command}`. Parse it.

## Install

**Local (per project that uses the skill):** add one permission rule to `.claude/settings.local.json` or `.gemini/settings.local.json` so subagents can invoke the wrapper without per-call prompts (on Windows write `python` instead of `python3`):

```json
{
  "permissions": {
    "allow": [
      "Bash(python3 *agent-remote.py *)"
    ]
  }
}
```

**Remote (per target host):**

1. **Target agent CLI installed** (`claude`, `opencode`, `agy`, or `codex`); `probe` reports which are present.
2. **Passwordless ssh key** (`ssh-copy-id user@host` once). Windows remotes need only `sshd` to run commands; uploading files with `put_file` uses `scp` (Windows OpenSSH enables its `sftp` subsystem by default).
3. **An existing checkout of the repo** at a known path. The wrapper creates a *sibling* worktree under `<parent-of-repo>/agent-remote-worktrees/` and does not modify the checkout.

For `claude`, the wrapper writes a narrow `.claude/settings.local.json` into each remote worktree so it works without `--permission-mode bypassPermissions`; "narrow" means few tools, not low power (see "Permission modes"). For `opencode` and `agy`, permissions are approved automatically via `--auto` or `--dangerously-skip-permissions`.

## Common mistakes (each one was discovered the hard way)

| Mistake | What happens | Fix |
|---|---|---|
| Raw `ssh host 'cmd'` chains for multi-step work | Quoting hell, lost state, slow iteration | Use this wrapper |
| Writing the local half of a task in your live working tree | Duplicates of files the remote also wrote pollute the live tree | Use a local worktree (`git worktree add ...`) for the local half OR delegate the whole task |
| Expecting the remote to see local uncommitted changes | It starts from its own `git HEAD` | `git push` first, then `ssh host 'git -C /repo fetch'` ("how code flows" above) |
| Expecting remote-authored files to appear locally | The wrapper returns SHA + filenames but does NOT pull files | `git fetch <remote> <branch-name>` after the run, then merge/cherry-pick |
| Using `scp` to push files to the remote | Often denied by sandbox harnesses | Handled: wrapper writes files itself (stdin redirect on POSIX; on Windows it sends the PowerShell script on ssh stdin to a bootstrap that saves a temporary `.ps1`, runs and deletes it: one ssh call, no `scp`, never `-EncodedCommand`); uploaded payload files still use `scp` |
| Assuming `~/.local/bin` is on remote PATH | Agent, pipx tools, npm-globals "not found" | Handled: wrapper prepends `~/.local/bin:~/.npm-global/bin:~/bin` |
| `nvcc`/`cmake`/`conda` over plain `ssh host 'cmd'` | "not found": non-interactive PATH lacks `/opt/cuda/bin` etc. | Handled: wrapper uses `bash -lc` |
| Passing remote paths from Git Bash on Windows | MSYS converts `/home/x` to `C:/Program Files/Git/home/x` | Handled (prefix reversed). Fallback: `//home/x` or `MSYS_NO_PATHCONV=1` |
| Hardcoding `~/project/.venv/bin/python` in unit files | Many remote checkouts have no venv | Probe first; use `python3` or `command -v python3` |
| `systemctl --user` without `loginctl enable-linger` | Timer fires only while the user has a session | Document the linger requirement; don't try to escalate |
| Skipping verification "because the code is obviously correct" | Unverified code ships | Embed the framing pattern into every prompt |
| No `--branch` and forgetting cleanup | Worktrees pile up on the remote | Capture `cleanup_command` from the result and run it when done |
| Windows target with WSL installed | `bash -lc` runs inside the WSL VM | Handled: remote OS auto-detected, native shell (cmd.exe/PowerShell) used. Override: `--os windows` |
| Trusting `new_commit` / `files_changed` when the remote agent uses nested skills | Commits may land off the worktree HEAD | See "Known limitations" |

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
  "cleanup_command": "python3 agent-remote.py cleanup --host user@remote-host --branch agent-remote/nvbw-2026-04-07"
}
```

Then `git fetch && git merge agent-remote/nvbw-2026-04-07`, inspect, and run the `cleanup_command`.

## Permission modes

Default: `acceptEdits`. For `claude`, the seeded allowlist permits Bash, Edit, Write, Read, Glob, Grep, WebFetch, and WebSearch without prompts. If a task needs more (e.g. `sudo` for system installs), pass `--extra-allow "Bash(sudo apt install *)"` for that run. For `opencode` or `agy`, default/acceptEdits/bypassPermissions modes are auto-approved via `--auto` or `--dangerously-skip-permissions`.

`bypassPermissions` is **refused unless env var `REMOTE_AGENT_ALLOW_BYPASS=1` is set on the orchestrator host.**

**Honest caveat:** the default allowlist grants unrestricted `Bash`, and a git worktree does not sandbox the filesystem or OS. So `acceptEdits` gives the remote session nearly the reach of `bypassPermissions`: it can read `~/.ssh`, exfiltrate data, or `rm -rf` anything the ssh user can reach. The env-var check gates only the `bypassPermissions` *mode*. Treat `host` as a machine you already trust with full shell access: this wrapper adds no security boundary.

To tighten: no CLI flag narrows the allowlist (`--extra-allow` only widens). Edit `DEFAULT_REMOTE_ALLOWLIST` in `references/agent-remote.py`, e.g. replace bare `"Bash"` with the specific `Bash(cmd *)` patterns your tasks need. Narrowing the shipped default is a separate decision needing real-world testing.

## Known limitations

Observed in testing, not yet fixed; work around them.

- **`new_commit` and `files_changed` may be null/empty even though the remote committed.** Seen when the remote agent invokes nested superpowers skills (`writing-plans`, `executing-plans`) that commit to refs other than the worktree HEAD, which is all the wrapper checks. Have the prompt end with *"After committing, print the SHA you just made."*, or fetch the branch and `git log parent..HEAD`.
- **`stdout_tail` is bounded** at 20000 chars. For noisy verification (benchmarks, journald, systemctl status), have the remote also write key output to a file inside the worktree, then `cat` it in a follow-up `run` or `git fetch` the branch and read it locally.
- **No streaming.** A 600s task is opaque until it returns; for progress, `tail -f <output-file>` on the wrapper's output file.
- **No `--auto-cleanup`.** Run the result's `cleanup_command` before considering the task done.
- **No two-way file sync.** Use `git push`/`git fetch`.

## What this skill explicitly doesn't do

- **Manage authentication.** ssh keys + agent CLI auth must already work on the remote.
- **Push code to the remote.** It expects an existing checkout; `git push` and let the remote `git fetch` for a specific commit.
- **Merge results back.** It returns the branch name; you decide to fetch+merge, cherry-pick, or discard.
- **Enforce framing against silent drift.** That's the caller's responsibility.
- **Replace local work.** Use it when verification *requires* the remote, not by default.
