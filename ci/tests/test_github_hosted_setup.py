from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[2]


def test_workflow_bootstraps_uv_before_locked_sync():
    workflow = (ROOT / ".github" / "workflows" / "lint.yml").read_text(encoding="utf-8")

    assert (
        """      - name: Install uv (GitHub-hosted runners only)
        if: github.server_url == 'https://github.com'
        run: bash ci/github-hosted-setup.sh
      - name: Install pinned ruff and test tools from uv.lock
"""
        in workflow
    )


def test_setup_path_finds_uv_with_private_xdg_data_home(tmp_path: Path):
    home = tmp_path / "home"
    stub_bin = tmp_path / "stub-bin"
    home.mkdir()
    stub_bin.mkdir()
    installer = tmp_path / "install.sh"
    installer.write_text(
        """#!/bin/sh
set -eu
if [ -n "${UV_INSTALL_DIR:-}" ]; then
  install_dir="$UV_INSTALL_DIR"
elif [ -n "${XDG_DATA_HOME:-}" ]; then
  install_dir="$(dirname "$XDG_DATA_HOME")/bin"
else
  install_dir="$HOME/.local/bin"
fi
mkdir -p "$install_dir"
printf '#!/usr/bin/env bash\\necho "uv 0.13.12 (stub)"\\n' > "$install_dir/uv"
chmod +x "$install_dir/uv"
""",
        encoding="utf-8",
    )
    curl = stub_bin / "curl"
    curl.write_text('#!/usr/bin/env bash\ncat "$STUB_INSTALLER"\n', encoding="utf-8")
    curl.chmod(0o755)
    # Force the install path even when the runner already has the pinned uv.
    runner_uv = stub_bin / "uv"
    runner_uv.write_text('#!/bin/sh\necho "uv 0.0.0 (stub)"\n', encoding="utf-8")
    runner_uv.chmod(0o755)
    github_path = tmp_path / "github-path"
    env = os.environ.copy()
    env.update(
        {
            "HOME": str(home),
            "XDG_DATA_HOME": str(home / "data"),
            "GITHUB_PATH": str(github_path),
            "STUB_INSTALLER": str(installer),
            "PATH": str(stub_bin) + os.pathsep + env["PATH"],
        }
    )

    result = subprocess.run(
        [
            "bash",
            "-c",
            'bash ci/github-hosted-setup.sh && export PATH="$(tail -n 1 "$GITHUB_PATH"):$PATH" && uv --version',
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "uv 0.13.12 (stub)"
