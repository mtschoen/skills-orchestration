# project-lock - Test Report

`2026-11-06T03:18:13Z`

| Field | Value |
| --- | --- |
| **Status** | PASS |
| **Mode** | maintain |
| **Tests** | Windows: 186 total (185 passed, 0 failed, 1 skipped); Linux: 186 total (186 passed, 0 failed, 0 skipped) |
| **Git** | `4e884bd` (pre-commit working tree) |
| **Coverage** | 719/719 statements (100%), 210/210 branches (100%), 0 uncovered, 0 exclusion annotations on both platforms |
| **Lint** | Ruff: 0 findings; markdownlint-cli2: 0 findings; Agent Skills validator 0.1.1: valid |

## Platform results

| Platform | Python | Focused release-hook module | Complete suite | Expected integration skip |
| --- | --- | --- | --- | --- |
| Native Windows 11 (`os.name=nt`) | 3.14.6 | 22 passed, 1 skipped | 185 passed, 1 skipped in 31.33s | Literal asterisk directory is invalid on native Windows |
| WSL Ubuntu 24.04 (`os.name=posix`) | 3.12.3 | 23 passed | 186 passed in 14.93s | None; Bash expansion ran |

Both complete-suite runs retained the configured 100% statement and branch coverage gate. Ruff check and Ruff format checks passed on both platforms. The CLI help floor check passed on both platforms.

## Windows baseline evidence

The unchanged parametrized `glob-injection` case failed before its authorization assertions: `literal_directory.mkdir()` raised `OSError: [WinError 123] The filename, directory name, or volume label syntax is incorrect`. The focused baseline run reported 1 failed and 21 deselected on native Windows with Python 3.14.6.

After the fixture separation, the portable Windows case rejects the same unquoted glob command and preserves the root lock ID without creating an invalid path. The Linux integration observes the victim and all three option-like expanded arguments, rejects authorization with hook exit 2, and preserves both the victim and literal lock IDs.

## Lint and validation

| Check | Result |
| --- | --- |
| `ruff check scripts tests hooks` | 0 findings on Windows and Linux |
| `ruff format --check scripts tests hooks` | 18 files already formatted on Windows and Linux |
| `markdownlint-cli2` on tracked Markdown | 0 issues in 0 files |
| `agentskills validate` (skills-ref 0.1.1) | Valid skill |
| `git diff --check` | 0 findings |

## Smoke

The native-Windows disposable Git repository lifecycle passed. Acquire returned a lock ID; `check` exited 3 and reported the owner and reason; release accepted the returned token; the final `check` reported `FREE`. The temporary repository was removed after release.

## Commands

These commands ran from `project-lock` with the locked platform environment selected as `python`:

```bash
python -m pytest tests/test_hook_release.py -k glob-injection -q --no-cov -p no:cacheprovider
python -m pytest tests/test_hook_release.py -q -rs --no-cov -p no:cacheprovider
python -m pytest -q -rs
python -m ruff check scripts tests hooks
python -m ruff format --check scripts tests hooks
python scripts/project-lock.py --help
uvx --from skills-ref==0.1.1 agentskills validate ../project-lock
```

The tracked-Markdown check ran from the repository root:

```bash
git ls-files -z '*.md' | xargs -0 npx --yes markdownlint-cli2 --no-globs
git diff --check
```
