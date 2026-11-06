# agent-remote

A skill (and supporting wrapper script) that lets an agent orchestrator
delegate work to an agent session (claude, opencode, agy, pi, or codex) running on a remote machine, inside an
isolated git worktree, returning structured results.

## Why

When working on cross-platform projects from a primary dev machine, some tasks
require executing code on a different OS - typically Linux for `/proc`, GPU
probing, systemd, or services that only run on the deployment host. The status
quo is for the orchestrator to pipe each command over `ssh`, which is awkward,
error-prone (shell quoting), and produces no persistent worker context between
calls.

This skill replaces that pattern with: "spawn an agent on the remote
host, give it the task, let it work in its own git worktree, collect its
report."

## Supported agent CLIs

- [Claude Code](https://claude.com/claude-code)
- [opencode](https://opencode.ai/docs/skills)
- [Antigravity](https://antigravity.google/docs) (`agy`)
- [pi](https://pi.dev/)
- [Codex](https://developers.openai.com/codex/skills)

## Layout

```text
agent-remote/
  README.md                      # this file
  SKILL.md                       # the skill itself
  references/
    agent-remote.py              # the wrapper script
  tests/
    baseline/                    # RED-phase scenario prompts (no skill)
    results/                     # captured subagent transcripts
```

## Test plan (TDD-for-skills)

1. **RED:** Run baseline scenarios *without* the skill loaded. Capture how
   subagents naturally try (and struggle) to do remote work. Document
   rationalizations and pain points verbatim.
2. **GREEN:** Write `agent-remote.py` and `SKILL.md` to address those specific
   failure modes.
3. **REFACTOR:** Re-run scenarios *with* the skill. If subagents still misuse
   the wrapper or reach for raw ssh, close the loophole and re-test.

See `tests/baseline/` for the scenarios.

### Local Python tests

Run the wrapper's unit and local integration tests from this directory:

```sh
python -m pytest tests -q
```

PowerShell (`powershell` or `pwsh`) and Bash are optional local test
prerequisites. When either tool is missing, its real-shell cases do not run;
the native adapter uses direct PowerShell when Bash is absent. Missing optional
tools therefore do not establish real-shell cleanup coverage.

On native Windows, Bash-backed cases require a Bash that can launch the
selected native PowerShell. Put the Git for Windows `usr/bin` directory (for
example, `C:\Program Files\Git\usr\bin`) before the WindowsApps/WSL launcher on
`PATH`. Before staging artifacts, the tests probe the first Bash on `PATH` and
raise an environment-specific diagnostic naming both executable paths and this
remedy if the probe fails. This diagnoses the local test adapter, not a
production cleanup regression or remote SSH transport behavior; production
Windows remote commands do not use the local Bash adapter.

Inspect the executables selected by Python with:

```sh
python -c "import shutil; print('bash:', shutil.which('bash')); print('powershell:', shutil.which('powershell') or shutil.which('pwsh'))"
```
