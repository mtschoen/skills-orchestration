#!/usr/bin/env python3
"""Publish aggregate line coverage from the current Actions run."""

import json
import os
import ssl
import sys
import urllib.request
from pathlib import Path

REPORT_PATHS = (
    Path("agent-remote/coverage.json"),
    Path("cost-estimator/coverage.json"),
    Path("project-lock/coverage.json"),
)


def main() -> int:
    try:
        covered_lines = 0
        num_statements = 0
        for report_path in REPORT_PATHS:
            report = json.loads(report_path.read_text(encoding="utf-8"))
            totals = report["totals"]
            suite_covered = totals["covered_lines"]
            suite_statements = totals["num_statements"]
            for counter in (suite_covered, suite_statements):
                if (
                    isinstance(counter, bool)
                    or not isinstance(counter, int)
                    or counter < 0
                ):
                    raise ValueError("coverage counters must be nonnegative integers")
            if suite_covered > suite_statements:
                raise ValueError("covered lines cannot exceed statements")
            covered_lines += suite_covered
            num_statements += suite_statements
        if num_statements == 0:
            raise ValueError("coverage reports contain no statements")
        percentage = 100 * covered_lines / num_statements
        state = "success"
        description = f"{percentage:.2f}% line coverage"
    except (OSError, ValueError, KeyError, TypeError, OverflowError) as error:
        print(f"coverage measurement failed: {error}", file=sys.stderr)
        state = "error"
        description = "coverage measurement failed"

    if os.environ["GITHUB_EVENT_NAME"] == "pull_request":
        event = json.loads(
            Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8")
        )
        sha = event["pull_request"]["head"]["sha"]
        if not isinstance(sha, str) or not sha:
            raise ValueError("pull request head SHA must be a nonempty string")
    else:
        sha = os.environ["GITHUB_SHA"]

    server = os.environ["GITHUB_SERVER_URL"].rstrip("/")
    repository = os.environ["GITHUB_REPOSITORY"]
    run_id = os.environ["GITHUB_RUN_ID"]
    body = json.dumps(
        {
            "context": "pr-crew/coverage",
            "state": state,
            "description": description,
            "target_url": f"{server}/{repository}/actions/runs/{run_id}",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{server}/api/v1/repos/{repository}/statuses/{sha}",
        data=body,
        method="POST",
        headers={
            "Authorization": f"token {os.environ['GITHUB_TOKEN']}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(
        request, context=ssl.create_default_context(), timeout=30
    ) as response:
        response.read()
    print(f"posted pr-crew/coverage {state}: {description}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
