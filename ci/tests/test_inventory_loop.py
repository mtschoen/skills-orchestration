from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

SKILL = Path(__file__).parents[2] / "external-harness-routing" / "SKILL.md"
BASH = shutil.which("bash")


def inventory_block() -> tuple[str, list[str]]:
    """Return the fenced inventory loop and the candidate names it iterates."""
    text = SKILL.read_text(encoding="utf-8")
    for block in re.findall(r"```bash\n(.*?)```", text, flags=re.DOTALL):
        header = re.match(r"for cli in ([^;\n]+)", block)
        if header:
            return block, header.group(1).split()
    raise AssertionError("inventory loop not found in SKILL.md")


def run_inventory(tmp_path: Path, absent: set[str]):
    block, candidates = inventory_block()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in candidates:
        if name not in absent:
            stub = bin_dir / name
            stub.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            stub.chmod(0o755)
    # Resolve bash first so the stub-only PATH cannot hide the interpreter.
    result = subprocess.run(
        [BASH, "-c", block],
        env={"PATH": str(bin_dir)},
        capture_output=True,
        text=True,
        check=False,
    )
    return candidates, result


@pytest.mark.skipif(BASH is None, reason="bash is required")
@pytest.mark.parametrize("position", range(len(inventory_block()[1])))
def test_missing_candidate_at_any_position_is_reported_not_failed(tmp_path, position):
    candidates = inventory_block()[1]
    missing = candidates[position]
    _, result = run_inventory(tmp_path, {missing})
    found = [line.split(":")[0] for line in result.stdout.splitlines()]
    assert found == [name for name in candidates if name != missing]
    assert result.returncode == 0


@pytest.mark.skipif(BASH is None, reason="bash is required")
def test_all_candidates_missing_prints_nothing_and_succeeds(tmp_path):
    candidates = inventory_block()[1]
    _, result = run_inventory(tmp_path, set(candidates))
    assert result.stdout == ""
    assert result.returncode == 0
