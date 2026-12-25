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


def run_inventory_cases(tmp_path: Path):
    block, candidates = inventory_block()
    missing_candidates = [*candidates, None]
    case_dirs = []
    for position, missing in enumerate(missing_candidates):
        bin_dir = tmp_path / str(position)
        bin_dir.mkdir()
        case_dirs.append(bin_dir)
        for name in candidates:
            if name != missing:
                stub = bin_dir / name
                stub.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
                stub.chmod(0o755)
    script = f"""inventory() {{
{block}}}
for case_dir in "$@"; do
  cd "$case_dir" || exit 1
  shell_dir=$PWD
  printf '%s\\n' '---'
  printf 'dir=%s\\n' "$shell_dir"
  PATH="$shell_dir" inventory
  printf 'status=%s\\n' "$?"
done
"""
    result = subprocess.run(
        [BASH, "-c", script, "inventory-test", *map(str, case_dirs)],
        capture_output=True,
        text=True,
        check=False,
    )
    cases = []
    for record in result.stdout.split("---\n")[1:]:
        directory_line, remainder = record.split("\n", 1)
        output, status = remainder.rsplit("status=", 1)
        shell_dir = directory_line.removeprefix("dir=")
        cases.append((shell_dir, output, int(status)))
    return candidates, missing_candidates, case_dirs, result, cases


@pytest.mark.skipif(BASH is None, reason="bash is required")
def test_missing_candidates_are_reported_without_failing_inventory(tmp_path):
    candidates, missing_candidates, case_dirs, result, cases = run_inventory_cases(
        tmp_path
    )
    assert result.returncode == 0
    assert result.stderr == ""
    assert len(missing_candidates) == len(case_dirs) == len(cases)
    for missing, bin_dir, (shell_dir, output, status) in zip(
        missing_candidates, case_dirs, cases
    ):
        # Bash spells the fixture directory its own way (Git Bash on Windows
        # prints /c/... for C:\...), so expect the shell's spelling of the
        # directory it entered, and check that spelling names the fixture.
        assert shell_dir.rstrip("/").endswith(f"/{tmp_path.name}/{bin_dir.name}")
        expected = "".join(
            f"{name}: {shell_dir}/{name}\n" for name in candidates if name != missing
        )
        assert output == expected
        assert status == 0
