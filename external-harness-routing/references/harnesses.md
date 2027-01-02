# Per-harness notes

Part of the `external-harness-routing` skill: the flags and traps for each agent CLI. These CLIs drift fast; confirm any flag with `<cli> --help` on the current machine before scripting around it.

## claude

- Headless: `claude -p "prompt"`; model: `--model sonnet` (also `opus`, `haiku`). The alias resolves to the current version, so never type a versioned id from memory.
- `--output-format json` for parsing.
- Each `-p` call is a full session on the metered pool.

## codex

- Headless: `codex exec --cd <dir> - < prompt.md`; model: `-m <id>`, with the id taken from the tier note (`feedback_model_tier_strategy`), never from memory.
- **Demoted below `opencode` for every OpenAI-subscription lane** (read-only, review and write alike). Use the `opencode` section by default, and reach for `codex exec` only when a sandbox is the point and the lane needs no TLS, ssh, or user-profile reads. If codex is used anyway, keep it to edit-only lanes whose diff the orchestrator commits.
- On Windows the `workspace-write` sandbox runs under a restricted token that cannot use the user's TLS credential store or read `~/.ssh` and `~/.config`. Even with `network_access=true`, a `writable_roots` entry, and a banner reading "network access enabled", authenticated curl fails with `curl: (35) schannel: AcquireCredentialsHandle failed: SEC_E_NO_CREDENTIALS (0x8009030E)` and `git ls-remote` over ssh fails with `No ED25519 host key is known ... Host key verification failed`. `writable_roots` and `network_access` do not cure it.
- The `workspace-write` sandbox mounts `.git` read-only, even in a standalone (non-worktree) clone, so a lane can edit and run tests but cannot `git commit` (`fatal: Unable to create .../.git/index.lock: Read-only file system`). The orchestrator must review and commit its diff by hand.
- `-` reads the prompt from stdin (no shell quoting) and `--cd` sets the working directory.
- `codex exec` rejects `--full-auto` ("unexpected argument"): it is an interactive-mode flag. Exec's defaults are already what a lane needs (approval `on-request`, sandbox `workspace-write` covering workdir, `/tmp`, `$TMPDIR`); pass `-s workspace-write` explicitly to make it visible in the run banner.
- `--cd <dir>` outside a git repository fails with "Not inside a trusted directory and --skip-git-repo-check was not specified"; add `--skip-git-repo-check` for a scratch dir.
- To let a lane write its report outside the workdir, extend the sandbox with `-c 'sandbox_workspace_write.writable_roots=["C:/abs/path"]'` (the extra root shows in the banner's sandbox list). For curl or git fetch inside the sandbox add `-c sandbox_workspace_write.network_access=true`.
- On Windows the sandbox launches commands via CreateProcessAsUserW, and the WindowsApps `pwsh.exe` alias intermittently fails with Windows error 1920 ("The file cannot be accessed by the system"). The model retries and continues, so a few of these in a run log are noise, not a hang.

## agy

- Headless: `agy --model <id-with-effort-suffix> --mode accept-edits --add-dir <dir> --print "<prompt>" --print-timeout 25m`.
- Model ids carry the reasoning effort as a suffix (`<model>-low|medium|high`), so the id alone selects model and effort. Take ids from `agy models`, not from this file, and verify with a probe that the model you asked for is the one answering.
- `--effort low|medium|high|xhigh|max` still exists and can be paired with a suffix-less id; combining it with a suffixed id exits 1 with "conflicts with --effort". Use one or the other.
- The strongest model on this pool is a viable lane for demanding single-lane work (review, hard implementation) on a pool far less constrained than the Anthropic one. Runs entirely on its own pool, zero Anthropic quota used.
- `--print` takes the prompt as its VALUE (Go-style flag parsing), not a trailing positional. Putting `--model` after `--print` silently swallows it as the prompt and the session just answers with a greeting.
- Headless file edits need `--mode accept-edits` (or the blanket `--dangerously-skip-permissions`) or the run hangs on an edit approval it cannot show.
- Tell agy lanes to run their commands in the foreground and wait for them before writing the report. A lane that waits on its own background task has been observed to exit 0 without a report.
- `--mode accept-edits` approves edits only. A lane that needs any other tool (a URL read, for example) has that tool auto-denied in headless mode and ends at once with exit 0 and the single line `no output produced - a tool required the "read_url" permission that headless mode cannot prompt for`. A review or research lane needs an allow rule in agy's own settings or the blanket flag, and exit 0 with no report file is a failure.
- Claude Code's auto-mode classifier denies both auto-approve flags unless a user-approved `"Bash(agy*)"` prefix allow rule already exists in `~/.claude/settings.json`. Do not work around a denial; surface it.
- 60-note batches hit the 25m `--print-timeout` roughly 1 run in 3 under 5-way concurrency (throttling, not content: the same ranges succeed on retry). Recover by recomputing a remainder manifest from which files still lack the expected edit, not from git-dirty status, since checkpoint commits make dirty-lists lie. Exit code 1 with "Error: timeout waiting for response" is the timeout signature.

## opencode

- Headless: `opencode run "prompt"`; model: `-m provider/model`.
- When launching a headless `opencode run` with a prompt argument from a background tool call that leaves stdin open, close the unused stdin so OpenCode receives EOF. In Bash or another POSIX shell, use `opencode run "prompt" < /dev/null`. An open stdin can leave the run waiting with an empty log, which looks like an exhausted quota.
- Default lane for the OpenAI subscription for every lane kind (read-only, review and write), with `codex` demoted below it. Use `-m openai/<id>`: take the id from your tier mapping in the rules or memory layer, never from this file or from recall, and confirm it against `opencode models` (ids named in a skill go stale within weeks).
- Same pool as codex, but no sandbox around `.git`, so a write lane commits its own work. pr-crew's OpenAI reviewer and writer lanes run this way.
- Also a good home for local-model lanes (zero marginal cost).

## kimi

- Headless: `kimi -m <id> -p "prompt"`. The model flag MUST precede the prompt flag: `kimi -p <msg> -m <model>` wedged kimi 0.31.1 at startup. Take `<id>` from the tier note (`feedback_model_tier_strategy`), never from memory.
- `-p` is mutually exclusive with `--yolo` and `--auto` ("error: Cannot combine --prompt with --yolo"). Plain `-p` already executes tool calls non-interactively (git fetch, curl GET, and report-file writes all work under it).
- `--add-dir <path>` combines with `-p` to widen the writable workspace.
- Run dispatches serially, one at a time. Managed OAuth expiry needs an interactive login.
- Each run prints a `kimi -r <session-id>` resume line at the end; capture it for verified follow-ups.
- A swarm-using lane goes SILENT on stdout and the parent shows no CPU while its subagents work, so budget 30 to 45 minutes before judging it. Once the main agent dispatches an `AgentSwarm` or `Task` subagent, `-p` stdout stops (only the main agent's text streams) and the parent process accrues no CPU because the work is server-side LLM decoding (about 100 s per response at thinking effort max).
- Session records for hang detection: `~/.kimi-code/sessions/wd_<repo>_<hash>/session_<id>/logs/kimi-code.log` (`llm request` / `llm response` lines with timestamps) or `agents/<agent>/wire.jsonl` (last event per agent). The session id is in `~/.kimi-code/session_index.jsonl`, and `state.json` lists the swarm subagents. Fresh `llm.request` events within the last few minutes mean a healthy run.

## qwen

- Headless: `qwen -m <id> --approval-mode yolo --output-format stream-json -p "prompt"`.
- Always pass `-m <id>` explicitly: the CLI can carry a persisted model it cannot authenticate for, and another tool's config sync may re-pin it. Take `<id>` from the tier note (`feedback_model_tier_strategy`), never from memory.
- Write lanes run `--approval-mode yolo` in a worktree (see the Qwen lane policy in SKILL.md). Without an explicit mode, the headless mode comes from `tools.approvalMode` in `~/.qwen/settings.json`; with it unset, qwen 0.24 runs `auto`, whose tool list has no write, edit or shell tool.
- The stream-json `init` event lists `tools` and `permissionMode`: if `write_file` or `run_shell_command` is missing, abort and re-dispatch rather than wait out the budget.
- Plain stdout is fully buffered until completion, so a healthy run can be silent for its entire duration (a 25-minute run can produce zero output and a correct report at the end). `stream-json` emits JSONL as it goes (add `--include-partial-messages` for token-level progress) and its `assistant` events name the answering model.
- For report-only lanes, `--approval-mode auto-edit` enables file writes and edits without the shell. Flag behavior drifts between versions.
- Optional hardening: qwen's `tools.executionSandbox` (bubblewrap on Linux) contains shell execution. Since it is a settings key, enable it in a policy copy of the settings directory selected through `QWEN_HOME` rather than editing the shared settings file, and verify the restriction with a bounded probe before a long run.

## muse

- Headless: `muse exec --prompt-file brief.md --approval-mode never --trust-workspace --reasoning-effort medium --no-session-log [--disable-write] [--max-model-steps N]`.
- Model: `--model <id>`. The default in `~/.config/muse/settings.json` is the contributor tier; pass `--contributor-mode off` for anything not already public. Take `<id>` from the tier note (`feedback_model_tier_strategy`), never from memory.
- Meta Muse Code on Meta's own pool, zero Anthropic or OpenAI quota. Provisional sonnet tier: headless probes at medium effort return exact file:line citations and find planted bugs.
- Follow the Muse shell requirement in SKILL.md before any shell work. On Windows the elevated sandbox can block the shell even when `muse sandbox windows check` reports ready.
- `--disable-write` disables only non-shell workspace filesystem writes, not shell writes.
- `--output-schema` needs `additionalProperties: false` on every object or the API returns 400.
- Plain stdout is the final answer; `--json` is a verbose JSONL event stream (dozens of lines for a one-word reply).
- It loads `~/.agents/skills` (catalog trimmed at 32 KB) and the workspace AGENTS.md (CLAUDE.md is ignored where AGENTS.md exists; AGENTS.md over 64 KB is truncated).
- No usage or quota command, so exhaustion behaviour is unknown: apply the silent-hang rule from SKILL.md Step 1.
