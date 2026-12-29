---
name: remote-handoff
description: "Use when the user is leaving and wants to drive agent work later from a phone or another device, including after a wrap when follow-up needs this machine's hardware. Verifies a fresh interactive tmux session, leaves it idle and provides its URL and local reattach steps."
---

# remote-handoff

## When to use

Prepare for the user to start or continue work remotely after leaving: "kick off the next session remotely", "I'm heading out, leave a session I can drive from my phone", "can I start this from claude.ai". Also use after a wrap when follow-up needs this machine's hardware (device-attached test rig, GPU box, Steam Deck).

## Overview

Claude Code Remote Control lets a phone or browser drive a session **already running locally**. Nothing starts one from outside: routines and cloud sessions run on Anthropic infrastructure; Dispatch needs the Desktop app running.

Verified 2026-09-06 (Claude Code 2.1.263, SteamOS): mobile listing, phone control and later local `tmux attach`.

## Mode selection: interactive session vs. server mode

| Command | Primary role | What the client sees | Recommended when |
| --- | --- | --- | --- |
| `claude` then `/remote-control` inside it | Direct interactive session | An active **session** in the list with a direct URL | Handing off one prepared session with verified readiness |
| `claude remote-control` | Persistent environment manager ("spawn mode") | A remote **environment** that spawns sessions (default `createSessionInDir: true`) | Starting multiple sessions on demand |

### Why interactive mode is the default for single-session handoffs

Interactive tmux plus `/remote-control` initializes the terminal and exposes the exact session URL so you can verify readiness before departure.

Server mode (`claude remote-control`) defaults `createSessionInDir` to true and calls `createBridgeSession` in the working directory unless `--no-create-session-in-dir` disables it. Creation errors don't stop the server: the environment can register while the mobile session list stays empty (observed 2026-09-06). Stopping the server interrupts every hosted session.

## Recipe

1. Close out the current session first. Commit or push durable work, release the project lock (the new session takes its own) and write a phone-pasteable kickoff prompt in the handoff note.

2. In the intended repo on the next session's branch, give a detached tmux session a descriptive name. It survives shell exit for later attachment:

   ```bash
   tmux new-session -d -s <name> -c /path/to/repo 'claude'
   ```

3. Wait for the prompt, then enable remote control inside the session:

   ```bash
   tmux send-keys -t <name> "/remote-control" Enter
   sleep 15
   tmux capture-pane -pt <name> | grep -A3 "Remote Control"
   ```

   Capture the dialog's session URL (`https://claude.ai/code/session_...`). Send `Enter` once more to dismiss it and leave the session idle at the prompt.

4. Give the user three things verbatim: session URL, kickoff prompt to paste and local reattach commands:

   ```bash
   tmux attach -t <name>            # live terminal; Ctrl+B then D detaches
   claude --resume <session id>     # same session in a plain terminal
   ```

5. If the user reports a missing session, inspect `tmux capture-pane -pt <name>` **before any action**. `Connected` followed by the repo name, `Capacity: M/N` and an `environment=` URL confirm server mode only. They don't establish creation failure or a safe stop.

   - **Check startup.** `--no-create-session-in-dir` intentionally skips initial creation. For intended on-demand service, open the `environment=` URL or create a session in the mobile environment view instead of stopping the server.
   - **Check active sessions.** Always verify `Capacity: M/N` and the session listing in `tmux capture-pane` before stopping for recovery. `Ctrl+C` immediately disconnects all hosted sessions. If `M > 0`, do NOT stop without confirming interruption is acceptable.
   - **Diagnose missing expected sessions** (default `createSessionInDir: true`). Check scrollback (`tmux capture-pane -S -100 -pt <name>`) or the debug file if `--debug-file` was set. Look for `[bridge:init] Session creation failed (non-fatal): <reason>` or `session pre-creation failed (non-fatal)`. Check authentication, network and policy failures (expired credentials, organization restrictions).
   - **Intended server, transient failure:** wait for active sessions to finish, stop (`Ctrl+C`), resolve the error (e.g. `claude /login`) and restart `claude remote-control` without `--no-create-session-in-dir`. To reattach to a recorded session instead of creating one, use `claude remote-control --continue` or `--session-id <id>`.
   - **Accidental server:** confirm `Capacity: 0/N`, stop (`Ctrl+C`), kill the tmux session if needed and repeat steps 2 and 3 for a verified direct session.

## Gotchas

- Server key `w` toggles same-dir vs worktree spawning. It neither disables spawn mode nor switches to an interactive CLI.
- Keep `claude --version` and `claude remote-control --help` off the critical path: both can hang for minutes in non-interactive shells.
- Interactive Remote Control retries through outages, disconnecting only after about 30 minutes of failed presence heartbeats. Server mode exits after about 10 minutes unreachable. Neither limits idle time.
- The new session inherits no conversation. Put everything it needs in the repo, memory notes or kickoff prompt before launch (step 1).
- The session inherits the terminal's default permission mode. For unattended use, check the status line before departure to confirm the mode matches the user's expectations.

## Sources

- [Remote Control docs](https://code.claude.com/docs/en/remote-control)
- [Mobile app docs](https://code.claude.com/docs/en/mobile)
