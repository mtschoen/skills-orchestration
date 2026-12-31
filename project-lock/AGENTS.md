# Project instructions

## Purpose

This repository ships the `project-lock` skill and its dependency-free Python command-line tool. Lock compatibility is a public protocol: preserve backward readability when changing `owner.json`.

## Commands

```bash
python -m pytest -q
python -m pytest tests/test_hook.py -q
ruff check scripts tests hooks
ruff format --check scripts tests hooks
uvx --from skills-ref==0.1.1 agentskills validate ../project-lock
python scripts/project-lock.py --help
```

## Rules

- Lock acquisition must remain one atomic `mkdir` operation.
- An elapsed estimate never makes a lock safe to steal automatically.
- Keep runtime dependencies in the Python standard library.
- Hook and CLI code must run on Python 3.9 (the macOS system `python3`). Gitea CI's `python-3-9` job in `.github/workflows/lint.yml` (skipped on the GitHub mirror) runs `project-lock`'s pytest suite on Linux (`ubuntu-latest`) under Python 3.9 with `-o addopts=`, verifying test compatibility without measuring or gating coverage (coverage is measured and gated only by the `python` job on a newer Python).
- Do not put machine-specific paths in shipped files.
- Before release, keep `TEST-REPORT.md` current (including a local Python 3.9 coverage run, since `python-3-9` clears `addopts`), follow `SMOKE.md`, and run non-Linux host checks locally when relevant (for example, stock macOS `python3` or Windows, since CI runs on Linux).
