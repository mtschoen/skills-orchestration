# project-lock - Test Report

`2026-12-23T09:39:11Z`

| Field | Value |
| --- | --- |
| **Status** | PASS |
| **Mode** | maintain |
| **Tests** | Linux, Python 3.9.25: 187 passed; Linux, Python 3.14.11: 187 passed |
| **Git** | `cf24125` (pre-commit working tree) |
| **Coverage** | 100% statements and branches on both: 714/714 and 210/210 on 3.9, 719/719 and 210/210 on 3.14; 0 exclusion annotations |
| **Lint** | Ruff 0.17.1 (target py39): 0 findings; Agent Skills validator: valid |

Windows and macOS were not run for this report.

## Python 3.9

CI runs a newer Python only, so this leg is manual. CPython 3.9 never traces a bare `continue` that directly follows an `if`, which the branch-aware coverage gate reports as a miss; `list_locks` nests its body under the positive condition instead.

## Smoke

Under bare Python 3.9.25 in a disposable Git repository: acquire returned a lock ID, `check` exited 3, the PreToolUse hook exited 2 for another session and 0 for the owner, release accepted the lock ID, and `check` reported `FREE`.

## Commands

Run from `project-lock`, once per interpreter:

```bash
python -m pytest -q
ruff check scripts tests hooks
ruff format --check scripts tests hooks
```
