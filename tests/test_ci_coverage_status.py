"""Tests for ci/post-coverage-status.py script."""

from __future__ import annotations

import importlib.util
import json
import os
import runpy
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import pytest

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPOSITORY_ROOT / "ci" / "post-coverage-status.py"
WORKFLOW_PATH = REPOSITORY_ROOT / ".github" / "workflows" / "lint.yml"
CI_ENVIRONMENT = {
    "GITHUB_SERVER_URL": "https://gitea.fleet.sticktoitive.net",
    "GITHUB_REPOSITORY": "schoen/skills-fleet-orchestration",
    "GITHUB_SHA": "abc123456789",
    "GITHUB_RUN_ID": "42",
    "GITHUB_TOKEN": "secret-token",
}


@pytest.fixture
def status_module():
    """Load the post-coverage-status module dynamically."""
    specification = importlib.util.spec_from_file_location(
        "post_coverage_status",
        SCRIPT_PATH,
    )
    assert specification is not None
    assert specification.loader is not None
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    return module


def test_percent_from_coverage_json(tmp_path: Path, status_module) -> None:
    report_file = tmp_path / "coverage.json"
    report_file.write_text(
        json.dumps({"totals": {"percent_covered": 88.5}}),
        encoding="utf-8",
    )
    assert status_module.percent_from_coverage_json(str(report_file)) == 88.5


def test_is_build_output(status_module) -> None:
    assert status_module.is_build_output("project/bin/Debug/file.xml")
    assert status_module.is_build_output("project/obj/Release/file.xml")
    assert status_module.is_build_output("project\\bin\\Debug\\file.xml")
    assert status_module.is_build_output("project\\obj\\Release\\file.xml")
    assert not status_module.is_build_output("project/src/file.xml")


def test_percent_from_cobertura_merges_lines(tmp_path: Path, status_module) -> None:
    first_report = tmp_path / "first.xml"
    first_report.write_text(
        """<coverage><packages><package><classes>
        <class filename="source.py"><lines>
        <line number="1" hits="0"/><line number="2" hits="1"/>
        </lines></class>
        </classes></package></packages></coverage>""",
        encoding="utf-8",
    )
    second_report = tmp_path / "second.xml"
    second_report.write_text(
        """<coverage><packages><package><classes>
        <class filename="source.py"><lines><line number="1" hits="1"/></lines></class>
        <class filename="other.py"><lines><line number="1" hits="0"/></lines></class>
        </classes></package></packages></coverage>""",
        encoding="utf-8",
    )
    ignored_dir = tmp_path / "bin"
    ignored_dir.mkdir()
    (ignored_dir / "ignored.xml").write_text("<not-coverage>", encoding="utf-8")

    percent = status_module.percent_from_cobertura([str(tmp_path / "**" / "*.xml")])
    assert percent == pytest.approx(200.0 / 3.0)


def test_percent_from_cobertura_errors_when_no_match(
    tmp_path: Path, status_module
) -> None:
    with pytest.raises(FileNotFoundError, match="no Cobertura XML matched"):
        status_module.percent_from_cobertura([str(tmp_path / "missing-*.xml")])


def test_percent_from_cobertura_errors_when_no_lines(
    tmp_path: Path, status_module
) -> None:
    report_file = tmp_path / "empty.xml"
    report_file.write_text(
        "<coverage><class filename='source.py'/></coverage>",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="no source lines"):
        status_module.percent_from_cobertura([str(report_file)])


def test_ssl_context_with_custom_ca(tmp_path: Path, status_module) -> None:
    certificate_file = tmp_path / "ca.pem"
    certificate_file.write_text("dummy-ca", encoding="utf-8")
    mock_context = mock.MagicMock()

    with (
        mock.patch.dict(
            os.environ,
            {"CURL_CA_BUNDLE": str(certificate_file)},
            clear=True,
        ),
        mock.patch.object(
            status_module.ssl,
            "create_default_context",
            return_value=mock_context,
        ),
    ):
        result_context = status_module.ssl_context()
        assert result_context is mock_context
        mock_context.load_verify_locations.assert_called_once_with(
            cafile=str(certificate_file)
        )


def test_ssl_context_default_without_ca(status_module) -> None:
    mock_context = mock.MagicMock()

    with (
        mock.patch.dict(os.environ, {}, clear=True),
        mock.patch.object(
            status_module.ssl,
            "create_default_context",
            return_value=mock_context,
        ),
    ):
        result_context = status_module.ssl_context()
        assert result_context is mock_context
        mock_context.load_verify_locations.assert_not_called()


def test_api_root_uses_github_api_url_when_set(status_module) -> None:
    with mock.patch.dict(
        os.environ,
        {"GITHUB_API_URL": "https://api.github.com"},
        clear=True,
    ):
        assert status_module.api_root() == "https://api.github.com"


def test_api_root_derives_gitea_api_when_unset(status_module) -> None:
    with mock.patch.dict(
        os.environ,
        {"GITHUB_SERVER_URL": "https://gitea.fleet.sticktoitive.net"},
        clear=True,
    ):
        assert status_module.api_root() == "https://gitea.fleet.sticktoitive.net/api/v1"


def test_post_status_constructs_request(status_module) -> None:
    captured_requests: list[urllib.request.Request] = []

    def fake_urlopen(request, context=None):
        captured_requests.append(request)
        return mock.MagicMock(read=lambda: b"")

    with (
        mock.patch.dict(os.environ, CI_ENVIRONMENT, clear=True),
        mock.patch.object(
            status_module.urllib.request, "urlopen", side_effect=fake_urlopen
        ),
    ):
        status_module.post_status("pr-crew/coverage", "success", "95.5% line coverage")

    assert len(captured_requests) == 1
    sent_request = captured_requests[0]
    assert sent_request.full_url == (
        "https://gitea.fleet.sticktoitive.net/api/v1/repos/schoen/skills-fleet-orchestration/statuses/abc123456789"
    )
    assert sent_request.headers["Authorization"] == "token secret-token"
    assert sent_request.headers["Content-type"] == "application/json"
    body_data = json.loads(sent_request.data.decode("utf-8"))
    assert body_data == {
        "context": "pr-crew/coverage",
        "state": "success",
        "description": "95.5% line coverage",
        "target_url": "https://gitea.fleet.sticktoitive.net/schoen/skills-fleet-orchestration/actions/runs/42",
    }


def test_main_success_with_coverage_json(tmp_path: Path, status_module) -> None:
    report_file = tmp_path / "coverage.json"
    report_file.write_text(
        json.dumps({"totals": {"percent_covered": 92.456}}),
        encoding="utf-8",
    )

    with mock.patch.object(status_module, "post_status") as mock_post_status:
        result_code = status_module.main(
            ["post-coverage-status.py", "--coverage-json", str(report_file)]
        )

    assert result_code == 0
    mock_post_status.assert_called_once_with(
        "pr-crew/coverage", "success", "92.46% line coverage"
    )


def test_main_success_with_cobertura(tmp_path: Path, status_module) -> None:
    report_file = tmp_path / "coverage.xml"
    report_file.write_text(
        """<coverage><packages><package><classes>
        <class filename="module.py"><lines>
        <line number="1" hits="1"/>
        </lines></class>
        </classes></package></packages></coverage>""",
        encoding="utf-8",
    )

    with mock.patch.object(status_module, "post_status") as mock_post_status:
        result_code = status_module.main(
            [
                "post-coverage-status.py",
                "--context",
                "custom/coverage",
                "--cobertura",
                str(report_file),
            ]
        )

    assert result_code == 0
    mock_post_status.assert_called_once_with(
        "custom/coverage", "success", "100.0% line coverage"
    )


def test_main_handles_step_outcome_failure(status_module) -> None:
    with (
        mock.patch.dict(os.environ, {"COVERAGE_STEP_OUTCOME": "failure"}, clear=True),
        mock.patch.object(status_module, "post_status") as mock_post_status,
    ):
        result_code = status_module.main(["post-coverage-status.py"])

    assert result_code == 0
    mock_post_status.assert_called_once_with(
        "pr-crew/coverage", "error", "coverage step failed"
    )


def test_main_handles_measurement_failure(tmp_path: Path, status_module) -> None:
    missing_file = tmp_path / "non_existent.json"
    with mock.patch.object(status_module, "post_status") as mock_post_status:
        result_code = status_module.main(
            ["post-coverage-status.py", "--coverage-json", str(missing_file)]
        )

    assert result_code == 0
    mock_post_status.assert_called_once_with(
        "pr-crew/coverage", "error", "coverage measurement failed"
    )


@pytest.mark.parametrize("invalid_percent", [float("nan"), -1.0, 101.0])
def test_main_handles_out_of_range_percent(
    tmp_path: Path, status_module, invalid_percent: float
) -> None:
    report_file = tmp_path / "invalid.json"
    report_file.write_text(
        json.dumps({"totals": {"percent_covered": invalid_percent}}),
        encoding="utf-8",
    )

    with mock.patch.object(status_module, "post_status") as mock_post_status:
        result_code = status_module.main(
            ["post-coverage-status.py", "--coverage-json", str(report_file)]
        )

    assert result_code == 0
    mock_post_status.assert_called_once_with(
        "pr-crew/coverage", "error", "coverage measurement failed"
    )


def test_main_propagates_network_errors(tmp_path: Path, status_module) -> None:
    report_file = tmp_path / "coverage.json"
    report_file.write_text(
        json.dumps({"totals": {"percent_covered": 100.0}}),
        encoding="utf-8",
    )

    with (
        mock.patch.dict(os.environ, CI_ENVIRONMENT, clear=True),
        mock.patch.object(
            status_module.urllib.request,
            "urlopen",
            side_effect=urllib.error.URLError("connection refused"),
        ),
        pytest.raises(urllib.error.URLError),
    ):
        status_module.main(
            ["post-coverage-status.py", "--coverage-json", str(report_file)]
        )


def test_entrypoint_executes_as_script(tmp_path: Path) -> None:
    report_file = tmp_path / "coverage.json"
    report_file.write_text(
        json.dumps({"totals": {"percent_covered": 100.0}}),
        encoding="utf-8",
    )

    with (
        mock.patch(
            "sys.argv",
            ["post-coverage-status.py", "--coverage-json", str(report_file)],
        ),
        mock.patch.dict(os.environ, CI_ENVIRONMENT, clear=True),
        mock.patch(
            "urllib.request.urlopen",
            return_value=mock.MagicMock(read=lambda: b""),
        ),
        pytest.raises(SystemExit) as exit_information,
    ):
        runpy.run_path(str(SCRIPT_PATH), run_name="__main__")

    assert exit_information.value.code == 0


def test_help_flag_returns_promptly() -> None:
    process = subprocess.run(
        [sys.executable, str(SCRIPT_PATH), "--help"],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert process.returncode == 0
    assert "--coverage-json" in process.stdout
