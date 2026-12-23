"""Regression: the suite's non-Git fixtures survive a Git-backed pytest base."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from conftest import run_git_command

PROJECT_DIRECTORY = Path(__file__).parents[1]

# One test per way a plain directory used to resolve to the enclosing checkout.
NON_GIT_TESTS = (
    "tests/test_core.py::test_non_git_root_and_file_resolution",
    "tests/test_core.py::test_nearest_worktree_root",
    "tests/test_cli.py::test_wait_paths",
    "tests/test_hook.py::test_bash_tilde_path_token_under_foreign_lock_denies",
)


def test_non_git_tests_pass_under_a_git_backed_basetemp(tmp_path: Path) -> None:
    enclosing = tmp_path / "enclosing"
    enclosing.mkdir()
    run_git_command("init", "-q", cwd=enclosing)
    environment = {
        name: value for name, value in os.environ.items() if name != "GIT_CEILING_DIRECTORIES"
    }
    environment |= {name: str(enclosing) for name in ("TMPDIR", "TEMP", "TMP")}

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-p",
            "no:cacheprovider",
            "-o",
            "addopts=",
            f"--basetemp={enclosing / 'pytest-base'}",
            *NON_GIT_TESTS,
        ],
        cwd=PROJECT_DIRECTORY,
        env=environment,
        capture_output=True,
        text=True,
        timeout=240,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert not (enclosing / ".agent-lock").exists()
