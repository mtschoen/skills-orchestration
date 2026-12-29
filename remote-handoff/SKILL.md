---
name: remote-handoff
description: "Use when the user is leaving and wants to drive agent work later from a phone or another device, including after a wrap when follow-up needs this machine's hardware. Leaves a fresh interactive session idle in tmux with verified remote readiness, its URL, and local reattach instructions."
---

# remote-handoff

## When to use

Use when the user is about to leave the machine but wants to start or continue agent work from their phone or another device later - "kick off the next session remotely", "I'm heading out, leave a session I can drive from my phone", "can I start this from claude.ai", or at the end of a wrap when the follow-up session must run on THIS machine's hardware (a device-attached test rig, a GPU box, a Steam Deck).

## Overview

Claude Code's Remote Control lets a phone or browser drive a session that is
**already running on the local machine**. Nothing starts a local session from
outside (routines and cloud sessions run on Anthropic infrastructure; Dispatch
needs the Desktop app running). So leave the right kind of session behind and
tell the user how to find it. Recipe verified 2026-09-06 (Claude Code 2.1.263,
SteamOS).

## Mode selection: interactive session vs. server mode

| Command | Primary role | What the client sees | Recommended when |
| --- | --- | --- | --- |
| `claude` then `/remote-control` inside it | Direct interactive session | A specific, active **session** in the session list with a direct URL | Handing off a specific prepared session with verified readiness |
| `claude remote-control` | Persistent environment manager ("spawn mode") | A remote **environment** capable of spawning sessions (defaults `createSessionInDir: true`) | Keeping the machine available to spin up multiple sessions on demand |

### Why interactive mode is the default for single-session handoffs

Server mode tries to create an initial bridge session (`createSessionInDir`,
default true) but catches creation errors without exiting: the environment can
register while the mobile session list stays empty. It also hosts multiple
sessions, so stopping it interrupts all of them. An interactive session in tmux
with `/remote-control` exposes the exact session URL and is verified driveable
before the operator departs.

## Recipe

1. Finish the current session's closing work first: commit or push what should
   be durable, release the project lock (the new session takes its own), and
   write the kickoff prompt into the handoff note so the user can paste it from
   the phone. The new session starts with no conversation context, so
   everything it needs must be in the repo, memory notes or that prompt.

2. Start an interactive session in a detached tmux session, in the repo and on
   the branch the next session should use, with a name that says what it is for:

   ```bash
   tmux new-session -d -s <name> -c /path/to/repo 'claude'
   ```

3. Wait for the prompt, then enable remote control from inside:

   ```bash
   tmux send-keys -t <name> "/remote-control" Enter
   sleep 15
   tmux capture-pane -pt <name> | grep -A3 "Remote Control"
   ```

   The dialog prints the session URL (`https://claude.ai/code/session_...`).
   Capture it, then send `Enter` once more to dismiss the dialog and leave the
   session idle at its prompt.

4. Hand the user three things, verbatim: the session URL, the kickoff prompt,
   and the local reattach commands:

   ```bash
   tmux attach -t <name>            # live terminal; Ctrl+B then D detaches
   claude --resume <session id>     # same session in a plain terminal
   ```

5. If the user reports the session missing from the list, inspect
   `tmux capture-pane -pt <name>` before taking any action. `Connected` plus the
   repo name, with `Capacity: M/N` and an `environment=` URL, confirms server
   mode (`claude remote-control`), but that does not establish that session
   creation failed or that stopping the server is safe. Diagnose:

   - **Check creation settings:** if `--no-create-session-in-dir` was passed,
     initial session creation was disabled intentionally; the user should open
     the `environment=` URL or create a session from the mobile app's
     environment view rather than stopping the server.
   - **Check blast radius:** check `Capacity: M/N` and the pane's session
     listing. Stopping server mode (`Ctrl+C`) disconnects every session it
     hosts. If `M > 0`, do NOT stop the server without confirming that
     interrupting them is acceptable.
   - **Diagnose creation errors** (creation expected, no session listed): check
     pane scrollback (`tmux capture-pane -S -100 -pt <name>`) or the debug file
     (if `--debug-file` was set) for
     `[bridge:init] Session creation failed (non-fatal): <reason>` or
     `session pre-creation failed (non-fatal)`, and check for authentication,
     network, or policy failures (expired login, organization restrictions).
   - **Choose the recovery path:**
     - *Server mode intended:* with `--no-create-session-in-dir`, connect via
       the environment URL or view. After a transient creation failure, wait for
       active sessions to complete, stop the server (`Ctrl+C`), resolve the
       error (e.g. `claude /login`), and restart `claude remote-control`
       without `--no-create-session-in-dir`. To reattach to a recorded session
       instead of creating one, use `claude remote-control --continue` or
       `--session-id <id>`.
     - *Server mode started by mistake:* confirm no other sessions are active
       (`Capacity: 0/N`), stop the server (`Ctrl+C`), kill the tmux session if
       needed, and run steps 2 and 3.

## Gotchas

- In server mode the `w` key toggles between same-dir and worktree spawn modes;
  it does not turn spawn mode off or make it an interactive CLI session.
- `claude --version` and `claude remote-control --help` can hang for minutes in
  a non-interactive shell; keep them out of the critical path.
- An interactive remote-control session retries through network outages and
  disconnects only after about 30 minutes of failed presence heartbeats. Server
  mode exits after about 10 minutes unreachable. Idle time alone limits neither.
- The session inherits the terminal's default permission mode. If the user will
  drive it unattended, check the status line shows the mode they expect before
  they walk away.

## Sources

- [Remote Control docs](https://code.claude.com/docs/en/remote-control)
- [Mobile app docs](https://code.claude.com/docs/en/mobile)
