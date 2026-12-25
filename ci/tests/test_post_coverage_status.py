from __future__ import annotations

import importlib.util
import io
import json
import runpy
import urllib.error
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "ci" / "post-coverage-status.py"
SPEC = importlib.util.spec_from_file_location("post_coverage_status", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
publisher = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(publisher)

REPORT_PATHS = tuple(
    ROOT / suite / "coverage.json"
    for suite in ("agent-remote", "cost-estimator", "project-lock")
)
DEFAULT_TOTALS = (
    {"covered_lines": 8, "num_statements": 10},
    {"covered_lines": 9, "num_statements": 10},
    {"covered_lines": 10, "num_statements": 10},
)


class RecordingOpener:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = []

    def __call__(self, request, **kwargs):
        self.calls.append((request, kwargs))
        if self.error is not None:
            raise self.error
        return io.BytesIO(b"{}")


def write_reports(root: Path, totals=DEFAULT_TOTALS) -> None:
    assert len(REPORT_PATHS) == len(totals)
    for report_path, suite_totals in zip(REPORT_PATHS, totals):
        destination = root / report_path.relative_to(ROOT)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps({"totals": suite_totals}), encoding="utf-8")


def run_publisher(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    event_name: str = "push",
    event: dict | None = None,
    event_json: str | None = None,
    sha: str = "candidate-sha",
    opener: RecordingOpener | None = None,
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://gitea.example/")
    monkeypatch.setenv("GITHUB_REPOSITORY", "schoen/skills-orchestration")
    monkeypatch.setenv("GITHUB_RUN_ID", "12345")
    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    monkeypatch.setenv("GITHUB_EVENT_NAME", event_name)
    monkeypatch.setenv("GITHUB_SHA", sha)
    event_path = tmp_path / "event.json"
    event_path.write_text(
        event_json if event_json is not None else json.dumps(event or {}),
        encoding="utf-8",
    )
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))
    opener = opener or RecordingOpener()
    monkeypatch.setattr(publisher.urllib.request, "urlopen", opener)
    return publisher.main(), opener


def assert_post(
    opener: RecordingOpener,
    *,
    sha: str = "candidate-sha",
    state: str = "success",
    description: str,
) -> None:
    assert len(opener.calls) == 1
    request, kwargs = opener.calls[0]
    assert request.full_url == (
        f"https://gitea.example/api/v1/repos/schoen/skills-orchestration/statuses/{sha}"
    )
    assert json.loads(request.data) == {
        "context": "pr-crew/coverage",
        "state": state,
        "description": description,
        "target_url": (
            "https://gitea.example/schoen/skills-orchestration/actions/runs/12345"
        ),
    }
    assert request.get_method() == "POST"
    assert request.headers == {
        "Authorization": "token test-token",
        "Content-type": "application/json",
    }
    assert kwargs["timeout"] == 30
    assert isinstance(kwargs["context"], publisher.ssl.SSLContext)
    assert kwargs["context"].verify_mode is publisher.ssl.CERT_REQUIRED
    assert kwargs["context"].check_hostname is True


def test_publishes_line_weighted_aggregate_not_suite_or_branch_percentages(
    tmp_path, monkeypatch
):
    totals = [
        {"covered_lines": 1, "num_statements": 2, "percent_covered": 99.0},
        {"covered_lines": 9, "num_statements": 10, "percent_covered": 1.0},
        {"covered_lines": 0, "num_statements": 8, "percent_covered": 100.0},
    ]
    write_reports(tmp_path, totals)

    result, opener = run_publisher(tmp_path, monkeypatch)

    assert result == 0
    assert_post(opener, description="50.00% line coverage")


@pytest.mark.parametrize(
    ("totals", "description"),
    [
        (
            [
                {"covered_lines": 0, "num_statements": 2},
                {"covered_lines": 0, "num_statements": 10},
                {"covered_lines": 0, "num_statements": 8},
            ],
            "0.00% line coverage",
        ),
        (
            [
                {"covered_lines": 2, "num_statements": 2},
                {"covered_lines": 10, "num_statements": 10},
                {"covered_lines": 8, "num_statements": 8},
            ],
            "100.00% line coverage",
        ),
    ],
    ids=["complete-zero", "complete-100"],
)
def test_publishes_genuine_boundary_measurements(
    tmp_path, monkeypatch, totals, description
):
    write_reports(tmp_path, totals)

    result, opener = run_publisher(tmp_path, monkeypatch)

    assert result == 0
    assert_post(opener, description=description)


@pytest.mark.parametrize(
    "missing_suite", ["agent-remote", "cost-estimator", "project-lock"]
)
def test_missing_suite_report_posts_error_instead_of_partial_coverage(
    tmp_path, monkeypatch, missing_suite
):
    write_reports(tmp_path)
    (tmp_path / missing_suite / "coverage.json").unlink()

    result, opener = run_publisher(tmp_path, monkeypatch)

    assert result == 0
    assert_post(
        opener,
        state="error",
        description="coverage measurement failed",
    )


@pytest.mark.parametrize(
    "invalid_totals",
    [
        [],
        {"covered_lines": 1},
        {"num_statements": 2},
        {"covered_lines": True, "num_statements": 2},
        {"covered_lines": 1, "num_statements": False},
        {"covered_lines": "1", "num_statements": 2},
        {"covered_lines": 1, "num_statements": "2"},
        {"covered_lines": -1, "num_statements": 2},
        {"covered_lines": 1, "num_statements": -2},
        {"covered_lines": 3, "num_statements": 2},
    ],
    ids=[
        "wrong-shape",
        "missing-statements",
        "missing-covered",
        "boolean-covered",
        "boolean-statements",
        "string-covered",
        "string-statements",
        "negative-covered",
        "negative-statements",
        "covered-over-total",
    ],
)
def test_invalid_suite_totals_post_error_receipt(tmp_path, monkeypatch, invalid_totals):
    totals = list(DEFAULT_TOTALS)
    totals[1] = invalid_totals
    write_reports(tmp_path, totals)

    result, opener = run_publisher(tmp_path, monkeypatch)

    assert result == 0
    assert_post(
        opener,
        state="error",
        description="coverage measurement failed",
    )


@pytest.mark.parametrize(
    "malformed_report",
    ["{", "[]", '{"totals": null}'],
    ids=["malformed-json", "wrong-report-shape", "null-totals"],
)
def test_malformed_report_posts_error_receipt(tmp_path, monkeypatch, malformed_report):
    write_reports(tmp_path)
    (tmp_path / "agent-remote" / "coverage.json").write_text(
        malformed_report, encoding="utf-8"
    )

    result, opener = run_publisher(tmp_path, monkeypatch)

    assert result == 0
    assert_post(
        opener,
        state="error",
        description="coverage measurement failed",
    )


def test_all_zero_denominator_is_an_error_not_a_zero_measurement(tmp_path, monkeypatch):
    write_reports(
        tmp_path,
        [{"covered_lines": 0, "num_statements": 0}] * 3,
    )

    result, opener = run_publisher(tmp_path, monkeypatch)

    assert result == 0
    assert_post(
        opener,
        state="error",
        description="coverage measurement failed",
    )


@pytest.mark.parametrize(
    ("event_name", "sha"),
    [
        ("push", "main-sha"),
        ("push", "synthetic-train-sha"),
        ("workflow_dispatch", "manual-sha"),
    ],
    ids=["main-push", "synthetic-train-push", "manual-dispatch"],
)
def test_non_pull_request_events_publish_to_event_sha(
    tmp_path, monkeypatch, event_name, sha
):
    write_reports(tmp_path)

    result, opener = run_publisher(
        tmp_path,
        monkeypatch,
        event_name=event_name,
        sha=sha,
    )

    assert result == 0
    assert_post(opener, sha=sha, description="90.00% line coverage")


@pytest.mark.parametrize(
    "head_sha",
    ["first-head-sha", "updated-synchronize-head-sha"],
    ids=["opened-head", "synchronize-updated-head"],
)
def test_pull_request_publishes_to_immutable_head_not_merge_or_base(
    tmp_path, monkeypatch, head_sha
):
    write_reports(tmp_path)
    event = {
        "pull_request": {
            "head": {"sha": head_sha},
            "base": {"sha": "base-sha"},
        }
    }

    result, opener = run_publisher(
        tmp_path,
        monkeypatch,
        event_name="pull_request",
        event=event,
        sha="merge-sha",
    )

    assert result == 0
    assert_post(opener, sha=head_sha, description="90.00% line coverage")


@pytest.mark.parametrize(
    ("event", "event_json"),
    [
        ({}, None),
        ({"pull_request": {}}, None),
        ({"pull_request": {"head": {}}}, None),
        ({"pull_request": {"head": {"sha": ""}}}, None),
        ({"pull_request": {"head": {"sha": 123}}}, None),
        (None, "{"),
    ],
    ids=[
        "missing-pull-request",
        "missing-head",
        "missing-sha",
        "empty-sha",
        "non-string-sha",
        "malformed-event-json",
    ],
)
def test_invalid_pull_request_identity_never_falls_back_to_merge_sha(
    tmp_path, monkeypatch, event, event_json
):
    write_reports(tmp_path)
    opener = RecordingOpener()

    with pytest.raises((KeyError, TypeError, ValueError)):
        run_publisher(
            tmp_path,
            monkeypatch,
            event_name="pull_request",
            event=event,
            event_json=event_json,
            sha="merge-sha",
            opener=opener,
        )

    assert opener.calls == []


def test_http_error_propagates_instead_of_claiming_publication(tmp_path, monkeypatch):
    write_reports(tmp_path)
    opener = RecordingOpener(urllib.error.URLError("offline"))

    with pytest.raises(urllib.error.URLError, match="offline"):
        run_publisher(tmp_path, monkeypatch, opener=opener)


def test_script_entry_point_exits_zero_after_successful_publication(
    tmp_path, monkeypatch
):
    write_reports(tmp_path)
    monkeypatch.chdir(tmp_path)
    for name, value in {
        "GITHUB_SERVER_URL": "https://gitea.example",
        "GITHUB_REPOSITORY": "schoen/skills-orchestration",
        "GITHUB_RUN_ID": "12345",
        "GITHUB_TOKEN": "test-token",
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_SHA": "candidate-sha",
    }.items():
        monkeypatch.setenv(name, value)
    opener = RecordingOpener()
    monkeypatch.setattr(publisher.urllib.request, "urlopen", opener)

    with pytest.raises(SystemExit) as exit_info:
        runpy.run_path(str(SCRIPT), run_name="__main__")

    assert exit_info.value.code == 0
    assert_post(opener, description="90.00% line coverage")


def test_workflow_produces_independent_reports_and_preserves_local_gates():
    workflow = (ROOT / ".github" / "workflows" / "lint.yml").read_text(encoding="utf-8")
    project_config = (ROOT / "project-lock" / "pyproject.toml").read_text(
        encoding="utf-8"
    )

    assert (
        "python -m pytest tests -q --cov=references --cov-report=term-missing "
        "--cov-report=json:coverage.json" in workflow
    )
    assert (
        "pytest tests/ --cov=scripts --cov-report=term-missing "
        "--cov-report=json:coverage.json --cov-fail-under=92" in workflow
    )
    assert (
        "pytest -q --cov-report=term-missing --cov-report=json:coverage.json"
        in workflow
    )
    assert "--cov-fail-under=100" in project_config
    assert "branch = true" in project_config
    assert "rm -f agent-remote/coverage.json" in workflow
    assert "cost-estimator/coverage.json" in workflow
    assert "project-lock/coverage.json" in workflow
    for suite in ("agent-remote", "cost-estimator", "project-lock"):
        assert f"{suite}/coverage.json" in (ROOT / ".gitignore").read_text(
            encoding="utf-8"
        )


def test_workflow_selects_matching_checkout_and_status_heads():
    workflow = (ROOT / ".github" / "workflows" / "lint.yml").read_text(encoding="utf-8")

    assert "branches: [main, 'pr-crew/merge-train/**']" in workflow
    assert "pull_request:\n    branches: [main]" in workflow
    assert "workflow_dispatch:" in workflow
    assert "ref: ${{ github.event.pull_request.head.sha || github.sha }}" in workflow


def test_workflow_runs_publisher_tests_and_always_posts_with_actions_token():
    workflow = (ROOT / ".github" / "workflows" / "lint.yml").read_text(encoding="utf-8")
    python_job = workflow.split("  python:\n", 1)[1].split("\n  shellcheck:", 1)[0]

    assert "ruff check ci" in python_job
    assert "ruff format --check ci" in python_job
    assert "python -m pytest ci/tests -q" in python_job
    assert "- name: Post coverage status" in python_job
    assert (
        "if: ${{ always() && github.server_url != 'https://github.com' }}" in python_job
    )
    assert "GITHUB_TOKEN: ${{ github.token }}" in python_job
    assert python_job.rstrip().endswith("run: python3 ci/post-coverage-status.py")
