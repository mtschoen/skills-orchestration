# `.maintenance.json` Format Reference

Repo-local breadcrumb file recording the last run of recurring maintenance tasks. Lives at the root of each project repo, **tracked** (not gitignored): it records which findings were actioned and which were deliberately rejected, and nothing regenerates that history. The machine-wide excludes file ignores `.maintenance.json`, so a compliant repo's `.gitignore` carries an explicit `!.maintenance.json` negation to override it.

## Schema

```json
{
  "version": 1,
  "tasks": {
    "<task-name>": {
      "kind": "per-commit" | "time-based",
      "last_run_commit": "<full-sha>",   // per-commit only
      "last_run": "<iso-8601 utc>",       // both kinds
      "interval_days": 30,                 // time-based only
      "status": "clean" | "failed",        // optional, informational
      "last_error": "...",                 // optional, informational
      "runs": [{"timestamp": "<iso-8601 utc>"}]  // action log, newest 10
    }
  }
}
```

## Field rules

- `version`: integer schema version. Currently `1`. Bump on breaking changes.
- `kind`: `per-commit` or `time-based`. Always write it. `maintenance record` fills `time-based` when absent. An entry without `kind` is judged from its newest `runs[].timestamp` with a 30-day default (`last_run` is ignored); with no valid run timestamp it is stale.
- `last_run_commit`: full 40-char SHA, not abbreviated. Required for `per-commit`.
- `last_run`: ISO 8601 UTC timestamp. Required for `time-based`, optional but recommended for `per-commit`.
- `interval_days`: number. Required for `time-based`. Per-task, so different repos can have different cadences. `maintenance record` fills 30 when absent and preserves an existing value; a `time-based` entry without it is stale.
- `status`: not read by the staleness check, but written by runners for human inspection and future use.
- `last_error`: optional short error string. Same caveat - informational only.
- `runs`: appended by `maintenance record`, newest 10 kept. Each record also refreshes `last_run` from the summary's `timestamp` (record time if missing or invalid).
- `preserve_worktrees`: optional top-level key (beside `tasks`); `true` opts the repo out of the checklist's stale-worktree findings.

## Staleness rules

| kind | Stale when |
|---|---|
| `per-commit` | `last_run_commit != git rev-parse HEAD` |
| `time-based` | `now - last_run > interval_days` |
| missing entry | always (first run) |
| no `kind` | newest `runs[].timestamp` older than `interval_days` (default 30), or no valid run timestamp |
| unknown `kind` | always (defensive) |

**Critical rule for failures:** a task with `status: "failed"` at the same HEAD is **not** stale. Same commit → same failure. Wait for HEAD to move before retrying. This applies automatically because the staleness check only compares `last_run_commit`, regardless of `status`.

## Standard task names

Reserved names - use these exactly so project-tracker and the orchestrator skill can reason about them across repos:

| Name | Kind | Purpose |
|---|---|---|
| `push-latest` | per-commit | Push current branch to upstream when local is ahead of the freshly fetched upstream |
| `lint-changed` | per-commit | Run linter/formatter on changed files since last clean |
| `tests-pass` | per-commit | Run test suite, mark clean if green |
| `tick-completed-tasks` | per-commit | Tick PLAN.md items completed by recent commits |
| `stale-worktrees` | time-based | Prune merged git worktrees |
| `gone-branches` | time-based | Delete `[gone]` branches |
| `dependency-freshness` | time-based | Check for outdated dependencies |
| `memory-prune` | time-based | Prune stale auto-memory entries (orchestrator-side, not per-repo) |
| `project-maintenance` | time-based | Run history written by `project-tracker maintenance record` |

Add new names freely; just be consistent across the fleet.

## Example

```json
{
  "version": 1,
  "tasks": {
    "push-latest": {
      "kind": "per-commit",
      "last_run_commit": "190f77f8e9c1b4d2a5f0e3b8c7a9d1e2f3b4c5a6",
      "last_run": "2026-04-06T15:42:00Z",
      "status": "clean"
    },
    "stale-worktrees": {
      "kind": "time-based",
      "last_run": "2026-04-01T03:00:00Z",
      "interval_days": 30,
      "status": "clean"
    },
    "lint-changed": {
      "kind": "per-commit",
      "last_run_commit": "cded4b8c0a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d",
      "last_run": "2026-04-05T22:11:00Z",
      "status": "failed",
      "last_error": "ruff: 3 errors in src/foo.py"
    }
  }
}
```

In this example:

- `push-latest` is clean at the current HEAD → skip on next pass.
- `stale-worktrees` is clean and well within its 30-day window → skip.
- `lint-changed` failed at commit `cded4b8`. If HEAD is still `cded4b8`, **skip** (it'll fail again). When HEAD moves, retry.

## project-tracker integration

project-tracker reads and writes these files through these commands:

- `project-tracker maintenance state <name> --json` -> `{location_path: state}`
- `project-tracker maintenance checklist <name> --json` -> mechanical checks plus state
- `project-tracker maintenance record <name> --summary <json>` -> append a run
- `project-tracker find-stale-maintenance --task <task_name> --json` -> rows of `name`, `location_path`, `stale_tasks`

For a checkout behind its tracking ref (as last fetched), the three reading commands merge in the committed upstream record, newest per task.

The Python helpers (importable from the maintenance scanner module):

- `read_maintenance_state(project_path) -> dict`
- `write_maintenance_state(project_path, state)` - writes the JSON, then touches `.gitignore`
- `is_task_stale(project_path, task_name, *, state=None, head=None, now=None) -> bool`
- `list_stale_tasks(project_path, task_names=None) -> list[str]`

**`.gitignore` handling in `write_maintenance_state`:** it appends a bare `.maintenance.json` ignore rule only when `.gitignore` contains neither that rule nor the explicit `!.maintenance.json` negation (project-tracker's `scanner/maintenance.py`, `_ensure_gitignored`). In a compliant repo an effective negation is already present (with no later bare `.maintenance.json` rule overriding it), so calling it persists the JSON (serialization and `version` default included) and leaves `.gitignore` byte-identical. Runners call it for the JSON write and leave an effective negation alone; if `.gitignore` lacks the negation or has a later conflicting bare `.maintenance.json` rule (e.g. from an older writer), add `!.maintenance.json` or remove the later bare rule before calling it, then `git add .maintenance.json .gitignore`. Both the Python helpers and CLI require project-tracker to be installed - it's optional (see SKILL.md). Without it, write the JSON entry directly per the schema above and ensure `.gitignore` has an effective `!.maintenance.json` negation (removing any later bare `.maintenance.json` rule); the `.gitignore` handling does not change how staleness is judged.
