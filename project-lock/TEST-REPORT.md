# project-lock - Test Report

`2026-12-23T10:27:00Z`

| Field | Value |
| --- | --- |
| **Status** | PASS |
| **Mode** | maintain |
| **Tests** | Linux, Python 3.9.25: 196 passed; Linux, Python 3.14.10: 196 passed |
| **Git** | `52b6d22` (pre-commit working tree) |
| **Coverage** | 100% statements and branches on both: 735/735 and 212/212 on 3.9, 740/740 and 212/212 on 3.14; 0 exclusion annotations |
| **Lint** | Ruff 0.17.1 (target py39): 0 findings; Agent Skills validator: valid |

Windows and macOS were not run for this report. The macOS owner-process probe is tested only against a faked signal check and `ps`.

## Python 3.9

CI runs a newer Python only, so this leg is manual. CPython 3.9 never traces a bare `continue` that directly follows an `if`, which the branch-aware coverage gate reports as a miss; `list_locks` nests its body under the positive condition instead.

## Smoke

Under bare Python 3.9.25 in a disposable Git repository: acquire with a nominated owner pid returned a lock ID, `check` exited 3 and reported the owner as `running`, release accepted the lock ID, and `check` reported `FREE`.

## Commands

Run from `project-lock`, once per interpreter:

```bash
python -m pytest -q
ruff check scripts tests hooks
ruff format --check scripts tests hooks
```
