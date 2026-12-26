# project-lock - Test Report

`2026-12-25T23:54:16Z`

| Field | Value |
| --- | --- |
| **Status** | PASS |
| **Mode** | maintain |
| **Tests** | Linux, Python 3.9.25: 199 passed; Linux, Python 3.14.6: 199 passed |
| **Git** | `96b5ffc` (pre-commit working tree) |
| **Coverage** | 100% statements and branches on both: 735/735 and 212/212 on 3.9, 740/740 and 212/212 on 3.14; 0 exclusion annotations |
| **Lint** | Ruff 0.17.1 (target py39): 0 findings; Agent Skills validator: valid |

Windows and macOS were not run for this report. The macOS owner-process probe is tested only against a faked signal check and `ps`.

## Python 3.9

CI measures coverage on a newer Python only, so the 3.9 coverage run is manual. CPython 3.9 never traces a bare `continue` that directly follows an `if`, which the branch-aware coverage gate reports as a miss; `list_locks` nests its body under the positive condition instead.

## Smoke

In Claude Code 2.1.358 with `PROJECT_LOCK_ENFORCE=warn`, a `Write` in an unlocked disposable Git repository went through, the warning appeared as a `PreToolUse:Write says:` message, and the agent quoted it back. The `SMOKE.md` floor (`--help`) passed; its lock cycle was not rerun because the CLI is unchanged.

## Commands

Run from `project-lock`, once per interpreter:

```bash
python -m pytest -q
ruff check scripts tests hooks
ruff format --check scripts tests hooks
```
