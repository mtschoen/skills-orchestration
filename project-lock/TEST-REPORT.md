# project-lock - Test Report

`2026-12-25T10:06:57Z`

| Field | Value |
| --- | --- |
| **Status** | PASS |
| **Mode** | maintain |
| **Tests** | macOS, Python 3.9.6: 198 passed; macOS, Python 3.14.11: 198 passed |
| **Git** | `dd06d09` (pre-commit working tree) |
| **Coverage** | 100% statements and branches on both: 735/735 and 212/212 on 3.9, 740/740 and 212/212 on 3.14; 0 exclusion annotations |
| **Lint** | Ruff 0.17.1 (target py39): 0 findings; Agent Skills validator: valid |

Windows and Linux were not run for this report. The macOS owner-process probe is tested only against a faked signal check and `ps`.

## Python 3.9

CI runs a newer Python only, so this leg is manual. CPython 3.9 never traces a bare `continue` that directly follows an `if`, which the branch-aware coverage gate reports as a miss; `list_locks` nests its body under the positive condition instead.

## Smoke

Under `/usr/bin/python3` 3.9.6, running the hook directly: invalid input exited 1 with one `NOT checked` line, and an unlocked edit in a disposable Git repository printed a `python3` acquire command. The `SMOKE.md` lock cycle passed: `check` exited 3 while locked, release accepted the lock ID, then `check` reported `FREE`.

## Commands

Run from `project-lock`, once per interpreter:

```bash
python -m pytest -q
ruff check scripts tests hooks
ruff format --check scripts tests hooks
```
