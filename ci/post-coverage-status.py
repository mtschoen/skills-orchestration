#!/usr/bin/env python3
"""Post the pr-crew/coverage commit status from CI (stdlib only).

Computes line-coverage percent and POSTs it as a commit status
(context=pr-crew/coverage) on $GITHUB_SHA using the auto $GITHUB_TOKEN.
Works on both GitHub Actions and Gitea Actions: the API root comes from
GITHUB_API_URL, which each forge sets to its own base.
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import ssl
import sys
import urllib.request
import xml.etree.ElementTree as ElementTree


def percent_from_coverage_json(path: str) -> float:
    """Extract line coverage percentage from pytest-cov JSON output."""
    with open(path, encoding="utf-8") as handle:
        return float(json.load(handle)["totals"]["percent_covered"])


def is_build_output(path: str) -> bool:
    """True for a path inside a bin/ or obj/ directory, on any platform."""
    normalized = path.replace("\\", "/")
    return "/bin/" in normalized or "/obj/" in normalized


def percent_from_cobertura(patterns: list[str]) -> float:
    """Calculate merged line coverage percentage from Cobertura XML files."""
    paths = [
        path
        for pattern in patterns
        for path in glob.glob(pattern, recursive=True)
        if not is_build_output(path)
    ]
    if not paths:
        raise FileNotFoundError("no Cobertura XML matched")
    lines: dict[tuple[str, str], bool] = {}
    for path in paths:
        for class_node in ElementTree.parse(path).getroot().iter("class"):
            filename = class_node.get("filename", "")
            for line_node in class_node.iter("line"):
                key = (filename, line_node.get("number", ""))
                lines[key] = (
                    lines.get(key, False) or int(line_node.get("hits", "0")) > 0
                )
    if not lines:
        raise ValueError("no source lines in Cobertura XML")
    return 100.0 * sum(1 for covered in lines.values() if covered) / len(lines)


def ssl_context() -> ssl.SSLContext:
    """Build a verifying SSL context including runner-mounted root certificate authorities."""
    context = ssl.create_default_context()
    for variable in ("CURL_CA_BUNDLE", "NODE_EXTRA_CA_CERTS", "GIT_SSL_CAINFO"):
        certificate = os.environ.get(variable)
        if certificate and os.path.isfile(certificate):
            context.load_verify_locations(cafile=certificate)
            break
    return context


def api_root() -> str:
    """Base URL for the statuses API, on either GitHub or Gitea."""
    api_url = os.environ.get("GITHUB_API_URL")
    if api_url:
        return api_url.rstrip("/")
    return f"{os.environ['GITHUB_SERVER_URL'].rstrip('/')}/api/v1"


def post_status(context: str, state: str, description: str) -> None:
    """POST commit status to GitHub or Gitea."""
    server = os.environ["GITHUB_SERVER_URL"]
    repository = os.environ["GITHUB_REPOSITORY"]
    commit_sha = os.environ["GITHUB_SHA"]
    run_identifier = os.environ.get("GITHUB_RUN_ID", "")
    target_url = f"{server}/{repository}/actions/runs/{run_identifier}"
    body = json.dumps(
        {
            "context": context,
            "state": state,
            "description": description,
            "target_url": target_url,
        }
    ).encode("utf-8")
    status_url = f"{api_root()}/repos/{repository}/statuses/{commit_sha}"
    request = urllib.request.Request(
        status_url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"token {os.environ['GITHUB_TOKEN']}",
            "Content-Type": "application/json",
        },
    )
    urllib.request.urlopen(request, context=ssl_context()).read()


def main(arguments: list[str]) -> int:
    """Parse coverage report and publish commit status."""
    parser = argparse.ArgumentParser(
        description="Post line coverage status to GitHub/Gitea."
    )
    parser.add_argument(
        "--context",
        default="pr-crew/coverage",
        help="Commit status context name (defaults to pr-crew/coverage).",
    )
    parser.add_argument(
        "--coverage-json",
        default="coverage.json",
        help="Path to pytest-cov coverage.json file.",
    )
    parser.add_argument(
        "--cobertura",
        nargs="+",
        help="One or more Cobertura XML globs.",
    )
    parsed_arguments = parser.parse_args(arguments[1:])

    coverage_step_outcome = os.environ.get("COVERAGE_STEP_OUTCOME", "success")
    if coverage_step_outcome != "success":
        print(
            f"coverage step did not succeed: {coverage_step_outcome}",
            file=sys.stderr,
        )
        post_status(parsed_arguments.context, "error", "coverage step failed")
        return 0

    try:
        if parsed_arguments.cobertura:
            percent = percent_from_cobertura(parsed_arguments.cobertura)
        else:
            percent = percent_from_coverage_json(parsed_arguments.coverage_json)
        if not math.isfinite(percent) or not 0 <= percent <= 100:
            raise ValueError(f"coverage percent out of range: {percent}")
    except Exception as error:
        print(f"coverage measurement failed: {error}", file=sys.stderr)
        post_status(parsed_arguments.context, "error", "coverage measurement failed")
        return 0

    rounded_percent = round(percent, 2)
    description = f"{rounded_percent}% line coverage"
    post_status(parsed_arguments.context, "success", description)
    print(f"posted {parsed_arguments.context} success: {description}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
