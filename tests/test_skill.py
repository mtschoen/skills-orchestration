"""Tests for SKILL.md specification and repository integrity."""

from __future__ import annotations

import re
import subprocess
import xml.etree.ElementTree as ElementTree
from pathlib import Path

import pytest

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
SKILL_PATH = REPOSITORY_ROOT / "SKILL.md"
MAINTENANCE_FORMAT_PATH = REPOSITORY_ROOT / "references" / "maintenance-format.md"
WORKFLOW_PATH = REPOSITORY_ROOT / ".github" / "workflows" / "lint.yml"

FRONTMATTER_PATTERN = re.compile(r"\A---\r?\n(.*?)\r?\n---", re.DOTALL)
DESCRIPTION_PATTERN = re.compile(
    r"^description\s*:\s*(?P<head>.*)(?P<rest>(?:\r?\n[ \t]+\S.*)*)",
    re.MULTILINE,
)
NAME_PATTERN = re.compile(r"^name\s*:\s*(?P<name>\S+)", re.MULTILINE)

# Deny patterns for local paths that must not leak into tracked files
PORTABILITY_RULES = (
    (
        "personal user path",
        re.compile(r"/home/schoen|C:[/\\]Users[/\\]mtsch|(?<![A-Za-z0-9])Y:\\"),
    ),
    ("user notes directory", re.compile(r"\.claude[/\\]notes")),
)


def tracked_files() -> list[Path]:
    """Return all git-tracked files in the repository."""
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=str(REPOSITORY_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode == 0 and result.stdout:
        return [
            REPOSITORY_ROOT / path
            for path in result.stdout.split("\0")
            if path and (REPOSITORY_ROOT / path).is_file()
        ]
    return [
        candidate
        for candidate in REPOSITORY_ROOT.rglob("*")
        if candidate.is_file() and ".git" not in candidate.parts
    ]


def test_skill_markdown_exists() -> None:
    assert SKILL_PATH.is_file(), "SKILL.md file must exist at repository root"


def test_skill_frontmatter_validity() -> None:
    content = SKILL_PATH.read_text(encoding="utf-8")
    match = FRONTMATTER_PATTERN.match(content)
    assert match is not None, "SKILL.md must start with YAML frontmatter"

    frontmatter = match.group(1)
    name_match = NAME_PATTERN.search(frontmatter)
    assert name_match is not None, "SKILL.md frontmatter must contain 'name'"
    assert name_match.group("name") == "fleet-orchestration"

    description_match = DESCRIPTION_PATTERN.search(frontmatter)
    assert description_match is not None, (
        "SKILL.md frontmatter must contain 'description'"
    )
    description_text = (
        description_match.group("head") + " " + description_match.group("rest")
    ).strip()
    assert len(description_text) > 20, "Description must be substantive"


def test_skill_frontmatter_description_no_angle_brackets() -> None:
    content = SKILL_PATH.read_text(encoding="utf-8")
    match = FRONTMATTER_PATTERN.match(content)
    assert match is not None
    frontmatter = match.group(1)
    description_match = DESCRIPTION_PATTERN.search(frontmatter)
    assert description_match is not None
    head = description_match.group("head").strip()
    if re.fullmatch(r"[>|][+-]?(?:\s+#.*)?", head):
        head = ""
    assert "<" not in head and ">" not in head, (
        "Description head must not contain angle brackets"
    )
    assert "<" not in description_match.group(
        "rest"
    ) and ">" not in description_match.group("rest"), (
        "Description body must not contain angle brackets"
    )


def test_skill_frontmatter_xml_wellformedness() -> None:
    content = SKILL_PATH.read_text(encoding="utf-8")
    match = FRONTMATTER_PATTERN.match(content)
    assert match is not None
    frontmatter = match.group(1)
    xml_document = f"<skill>\n{frontmatter}\n</skill>"
    try:
        ElementTree.fromstring(xml_document)
    except ElementTree.ParseError as error:
        pytest.fail(f"SKILL.md frontmatter failed XML well-formedness: {error}")


def test_maintenance_format_reference_exists() -> None:
    assert MAINTENANCE_FORMAT_PATH.is_file(), (
        "references/maintenance-format.md must exist"
    )
    content = MAINTENANCE_FORMAT_PATH.read_text(encoding="utf-8")
    assert len(content) > 50, "references/maintenance-format.md must have content"


def test_no_machine_specific_paths_in_tracked_files() -> None:
    files = tracked_files()
    errors: list[str] = []
    exempt_relative_paths = {"tests/test_skill.py"}

    for candidate_file in files:
        relative_path = candidate_file.relative_to(REPOSITORY_ROOT).as_posix()
        if relative_path in exempt_relative_paths:
            continue
        try:
            text = candidate_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        for line_number, line in enumerate(text.splitlines(), start=1):
            for label, pattern in PORTABILITY_RULES:
                if pattern.search(line):
                    errors.append(
                        f"{relative_path}:{line_number}: references a {label} "
                        "that does not travel with the repo"
                    )

    assert not errors, "\n".join(errors)


def test_workflow_has_coverage_and_status_job() -> None:
    assert WORKFLOW_PATH.is_file(), ".github/workflows/lint.yml must exist"
    workflow_content = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "post-coverage-status.py" in workflow_content
    assert "pytest-cov" in workflow_content
    assert "--cov-report=json:coverage.json" in workflow_content
    assert "COVERAGE_STEP_OUTCOME" in workflow_content
    assert "contents: write" not in workflow_content
    assert "persist-credentials: false" in workflow_content
    assert "github.event_name == 'push'" in workflow_content
