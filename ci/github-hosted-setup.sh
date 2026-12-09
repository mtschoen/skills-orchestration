#!/usr/bin/env bash
# Install uv on GitHub-hosted runners, which lack the uv that the fleet runner
# image bakes in. The lint workflow's `uv sync --locked` step then installs the
# ruff and test tools at the uv.lock pins. Every workflow step that calls this
# carries `if: github.server_url == 'https://github.com'`, so the fleet Gitea
# runners never run it and keep using their baked uv.
set -euo pipefail

# The uv the fleet image carries; the installer script is versioned per release.
uv_version=0.13.12
: "${GITHUB_PATH:?}"

# Reinstall on a version mismatch so a runner-preinstalled uv cannot silently
# replace the pin.
if command -v uv > /dev/null 2>&1 && [[ "$(uv --version)" == "uv ${uv_version} "* ]]; then
  exit 0
fi
# UV_NO_MODIFY_PATH stops the installer editing shell profiles; PATH is handled
# through GITHUB_PATH instead.
curl --proto '=https' --tlsv1.2 --retry 3 -LsSf "https://astral.sh/uv/${uv_version}/install.sh" \
  | UV_NO_MODIFY_PATH=1 sh
# The installer drops uv into ~/.local/bin; later steps need it on PATH.
printf '%s\n' "$HOME/.local/bin" >> "$GITHUB_PATH"
