from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIRECTORY = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIRECTORY))

from project_lock import core  # noqa: E402  (path must be extended first)


@pytest.fixture(autouse=True)
def neutral_enforcement_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the ambient environment from deciding what the tests assert.

    Most hook tests exercise the default `deny` mode by leaving
    PROJECT_LOCK_ENFORCE unset, and the acquire tests assert on a session id
    and owner pid they set themselves. A developer machine that exports any of
    these (wiring the hook globally exports PROJECT_LOCK_ENFORCE, for one) would
    otherwise flip those defaults and fail the suite for reasons that have
    nothing to do with the code under test.
    """
    for variable in (
        "PROJECT_LOCK_ENFORCE",
        *core.SESSION_ID_ENVIRONMENT_VARIABLES,
        *core.OWNER_PID_ENVIRONMENT_VARIABLES,
    ):
        monkeypatch.delenv(variable, raising=False)


@pytest.fixture(autouse=True)
def isolated_state_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROJECT_LOCK_STATE_DIR", str(tmp_path / "state"))


@pytest.fixture(autouse=True)
def isolated_harness_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    """Clear harness-identity environment variables so tests are hermetic.

    A developer machine running these tests from inside an agent session
    (for example, Claude Code) has variables such as CLAUDE_CODE_SESSION_ID
    and CLAUDE_PID set for real. Without this fixture, that ambient state
    would leak into any test that does not pass --session/--owner-pid (or
    session=/owner_pid=) explicitly, making the result depend on where the
    suite happens to run.
    """
    for name in core.SESSION_ID_ENVIRONMENT_VARIABLES + core.OWNER_PID_ENVIRONMENT_VARIABLES:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def bounded_git_discovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Stop `git rev-parse` from climbing out of the test's own directory.

    `--basetemp` (or TMPDIR) may sit inside a Git checkout. Without a ceiling,
    a plain directory under tmp_path resolves to that checkout and a test lock
    is written there. Hook subprocesses inherit the variable.
    """
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", os.path.realpath(tmp_path.parent))


@pytest.fixture
def plain_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A directory with no Git ancestor, even when tmp_path is inside a checkout.

    Root discovery also walks parents looking for `.git`, which the Git ceiling
    does not affect, so hide any `.git` above tmp_path from this process.
    """
    enclosing = {parent / ".git" for parent in core.canonical_path(tmp_path).parents}
    exists = Path.exists
    monkeypatch.setattr(core.Path, "exists", lambda self: self not in enclosing and exists(self))
    plain = tmp_path / "plain"
    plain.mkdir()
    return plain


def run_git_command(*arguments: str, cwd: Path) -> None:
    subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=", *arguments],
        cwd=cwd,
        check=True,
        capture_output=True,
        timeout=30,
        env={
            **os.environ,
            "GIT_AUTHOR_NAME": "test",
            "GIT_AUTHOR_EMAIL": "test@example.invalid",
            "GIT_COMMITTER_NAME": "test",
            "GIT_COMMITTER_EMAIL": "test@example.invalid",
        },
    )


@pytest.fixture
def nested_worktree_repo(tmp_path: Path) -> dict[str, Path]:
    main = tmp_path / "main"
    main.mkdir()
    run_git_command("init", "-q", cwd=main)
    (main / "README.md").write_text("seed\n", encoding="utf-8")
    run_git_command("add", "README.md", cwd=main)
    run_git_command("commit", "-q", "-m", "seed", cwd=main)
    nested = main / ".worktrees" / "feature"
    run_git_command("worktree", "add", "-q", str(nested), "-b", "feature", cwd=main)
    sibling = tmp_path / "sibling"
    run_git_command("worktree", "add", "-q", str(sibling), "-b", "sibling", cwd=main)
    return {"main": main, "nested": nested, "sibling": sibling}
