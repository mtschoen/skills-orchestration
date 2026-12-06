"""Tests for scripts/hours_walltime.py using synthetic transcript fixtures.

Every test injects the timezone and "today"; nothing reads the real clock or
the real ~/.claude directory.
"""

from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import hours_walltime  # noqa: E402

UTC = timezone.utc
MINUS_SEVEN = timezone(timedelta(hours=-7))


def write_session(path: Path, timestamps: list[str], extra_lines=()) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"type": "user", "timestamp": stamp}) for stamp in timestamps]
    lines.extend(extra_lines)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def run_report(capsys, arguments, today=date(2026, 6, 30), tzinfo=UTC) -> str:
    hours_walltime.main(arguments, today=today, tzinfo=tzinfo)
    return capsys.readouterr().out


def hours_for(output: str, day: str) -> float:
    for line in output.splitlines():
        if line.startswith(f"  {day} "):
            return float(line.split()[1].rstrip("h"))
    raise AssertionError(f"no per-day row for {day}")


# ---- burst grouping with the gap cap -------------------------------------


def test_gap_at_cap_stays_one_burst(workspace_directory):
    path = write_session(
        workspace_directory / "a.jsonl",
        ["2026-06-01T10:00:00Z", "2026-06-01T10:15:00Z"],
    )
    bursts = hours_walltime.session_bursts(path)
    assert bursts == [
        (
            datetime(2026, 6, 1, 10, 0, tzinfo=UTC),
            datetime(2026, 6, 1, 10, 16, tzinfo=UTC),
        )
    ]


def test_gap_over_cap_starts_new_burst(workspace_directory):
    path = write_session(
        workspace_directory / "a.jsonl",
        ["2026-06-01T10:00:00Z", "2026-06-01T10:15:01Z", "2026-06-01T10:20:00Z"],
    )
    bursts = hours_walltime.session_bursts(path)
    assert bursts == [
        (
            datetime(2026, 6, 1, 10, 0, tzinfo=UTC),
            datetime(2026, 6, 1, 10, 1, tzinfo=UTC),
        ),
        (
            datetime(2026, 6, 1, 10, 15, 1, tzinfo=UTC),
            datetime(2026, 6, 1, 10, 21, tzinfo=UTC),
        ),
    ]


def test_out_of_order_events_are_sorted(workspace_directory):
    path = write_session(
        workspace_directory / "a.jsonl",
        ["2026-06-01T10:10:00Z", "2026-06-01T10:00:00Z"],
    )
    (burst,) = hours_walltime.session_bursts(path)
    assert burst[0] == datetime(2026, 6, 1, 10, 0, tzinfo=UTC)


def test_bad_lines_and_missing_timestamps_are_skipped(workspace_directory):
    path = write_session(
        workspace_directory / "a.jsonl",
        ["2026-06-01T10:00:00Z"],
        extra_lines=[
            "not json at all",
            '{"timestamp": "2026-06-01T10:00:00Z", broken',
            json.dumps({"type": "summary"}),
            json.dumps({"timestamp": 12345}),
            json.dumps({"timestamp": "yesterday-ish"}),
        ],
    )
    assert len(hours_walltime.session_bursts(path)) == 1


def test_file_without_timestamps_has_no_bursts(workspace_directory):
    path = workspace_directory / "empty.jsonl"
    path.write_text("", encoding="utf-8")
    assert hours_walltime.session_bursts(path) == []


def test_unreadable_session_warns_and_yields_nothing(workspace_directory, capsys):
    missing = workspace_directory / "gone.jsonl"
    assert hours_walltime.session_bursts(missing) == []
    assert "could not read" in capsys.readouterr().err


# ---- union across parallel sessions --------------------------------------


def test_union_counts_parallel_sessions_once(workspace_directory, capsys):
    root = workspace_directory / "projects"
    write_session(
        root / "p1" / "a.jsonl",
        ["2026-06-01T10:00:00Z", "2026-06-01T10:10:00Z", "2026-06-01T10:20:00Z"],
    )
    write_session(
        root / "p2" / "b.jsonl",
        ["2026-06-01T10:10:00Z", "2026-06-01T10:25:00Z", "2026-06-01T10:40:00Z"],
    )
    output = run_report(capsys, [str(root)])
    # union covers 10:00 to 10:41 = 41 minutes; raw is 21 + 31 = 52 minutes
    assert "(parallel sessions counted once): 0.7h" in output
    assert "Raw sum across sessions (parallel counted N times):       0.9h" in output
    assert hours_for(output, "2026-06-01") == pytest.approx(41 / 60, abs=0.005)
    assert "Overlap collapsed: 0.2h (21% of raw)" in output


def test_subagent_transcripts_are_excluded(workspace_directory, capsys):
    root = workspace_directory / "projects"
    write_session(root / "p1" / "a.jsonl", ["2026-06-01T10:00:00Z"])
    write_session(
        root / "p1" / "a" / "subagents" / "agent-1.jsonl",
        ["2026-06-02T10:00:00Z", "2026-06-02T11:00:00Z"],
    )
    output = run_report(capsys, [str(root)])
    assert "(1 active days" in output
    assert "2026-06-02" not in output


def test_multiple_roots_are_merged(workspace_directory, capsys):
    first = workspace_directory / "first"
    second = workspace_directory / "second"
    write_session(first / "p" / "a.jsonl", ["2026-06-01T10:00:00Z"])
    write_session(second / "p" / "b.jsonl", ["2026-06-02T10:00:00Z"])
    output = run_report(capsys, [str(first), str(second)])
    assert "(2 active days" in output


def test_roots_come_from_environment_when_no_arguments(
    workspace_directory, capsys, monkeypatch
):
    root = workspace_directory / "projects"
    write_session(root / "p" / "a.jsonl", ["2026-06-01T10:00:00Z"])
    monkeypatch.setenv("AGENTS_COST_ROOTS", f"host:{root}")
    output = run_report(capsys, [])
    assert "(1 active days" in output


def test_missing_root_exits_with_error(workspace_directory):
    with pytest.raises(SystemExit) as raised:
        hours_walltime.main(
            [str(workspace_directory / "nope")], today=date(2026, 6, 30)
        )
    assert "not found" in str(raised.value)


def test_no_activity_message(workspace_directory, capsys):
    root = workspace_directory / "projects"
    root.mkdir()
    unbounded = run_report(capsys, [str(root)])
    assert "no activity found" in unbounded and "ALL-TIME" not in unbounded
    bounded = run_report(capsys, [str(root), "--since", "2026-06-01"])
    assert bounded.splitlines()[-2:] == [
        "no activity found",
        "ALL-TIME: 0.0h over 0 active days",
    ]


# ---- split at local midnight ---------------------------------------------


def test_interval_splits_at_local_midnight():
    start = datetime(2026, 6, 1, 23, 50, tzinfo=MINUS_SEVEN)
    end = datetime(2026, 6, 2, 0, 10, tzinfo=MINUS_SEVEN)
    chunks = list(hours_walltime.split_by_local_day([(start, end)], MINUS_SEVEN))
    assert chunks == [(date(2026, 6, 1), 600.0), (date(2026, 6, 2), 600.0)]


def test_interval_ending_exactly_at_midnight_adds_no_empty_day():
    start = datetime(2026, 6, 1, 23, 0, tzinfo=MINUS_SEVEN)
    end = datetime(2026, 6, 2, 0, 0, tzinfo=MINUS_SEVEN)
    assert list(hours_walltime.split_by_local_day([(start, end)], MINUS_SEVEN)) == [
        (date(2026, 6, 1), 3600.0)
    ]


def test_split_counts_elapsed_hours_on_spring_forward_day():
    zone = ZoneInfo("America/New_York")
    start = datetime(2026, 3, 7, 23, tzinfo=zone)
    end = datetime(2026, 3, 9, 1, tzinfo=zone)
    assert list(hours_walltime.split_by_local_day([(start, end)], zone)) == [
        (date(2026, 3, 7), 3600),
        (date(2026, 3, 8), 23 * 3600),
        (date(2026, 3, 9), 3600),
    ]


def test_midnight_split_uses_injected_timezone(workspace_directory, capsys):
    root = workspace_directory / "projects"
    # 06:55Z to 07:05Z is 23:55 to 00:05 at UTC-7, but all on one UTC day.
    write_session(
        root / "p" / "a.jsonl", ["2026-06-02T06:55:00Z", "2026-06-02T07:05:00Z"]
    )
    local = run_report(capsys, [str(root)], tzinfo=MINUS_SEVEN)
    assert hours_for(local, "2026-06-01") == pytest.approx(5 / 60, abs=0.005)
    assert hours_for(local, "2026-06-02") == pytest.approx(6 / 60, abs=0.005)
    utc = run_report(capsys, [str(root)], tzinfo=UTC)
    assert "  2026-06-01 " not in utc


def test_repeated_hour_at_midnight_stays_on_one_local_day(workspace_directory, capsys):
    root = workspace_directory / "projects"
    write_session(root / "p" / "a.jsonl", ["2019-02-17T01:59:30Z"])
    output = run_report(
        capsys,
        [str(root)],
        today=date(2019, 2, 17),
        tzinfo=ZoneInfo("America/Sao_Paulo"),
    )
    assert hours_for(output, "2019-02-16") == 0.02
    assert "  2019-02-17 " not in output
    assert "(1 active days" in output


# ---- date-range filter ----------------------------------------------------


def make_three_days(workspace_directory: Path) -> Path:
    root = workspace_directory / "projects"
    for day in ("2026-06-01", "2026-06-02", "2026-06-03"):
        write_session(root / "p" / f"{day}.jsonl", [f"{day}T10:00:00Z"])
    return root


def test_since_and_until_filter_rows_and_window_total(workspace_directory, capsys):
    root = make_three_days(workspace_directory)
    output = run_report(
        capsys, [str(root), "--since", "2026-06-02", "--until", "2026-06-02"]
    )
    assert "  2026-06-02 " in output
    assert "  2026-06-01 " not in output
    assert "  2026-06-03 " not in output
    assert "WINDOW 2026-06-02 to 2026-06-02" in output
    assert "(1 active days" in output
    assert "ALL-TIME: 0.1h over 3 active days" in output


def test_since_only_and_until_only(workspace_directory, capsys):
    root = make_three_days(workspace_directory)
    since_only = run_report(capsys, [str(root), "--since", "2026-06-03"])
    assert "  2026-06-03 " in since_only and "  2026-06-02 " not in since_only
    until_only = run_report(capsys, [str(root), "--until", "2026-06-01"])
    assert "  2026-06-01 " in until_only and "  2026-06-02 " not in until_only


def test_no_window_means_no_all_time_extra_line(workspace_directory, capsys):
    root = make_three_days(workspace_directory)
    output = run_report(capsys, [str(root)])
    assert "WINDOW" not in output and "ALL-TIME" not in output


def test_window_with_no_matching_days(workspace_directory, capsys):
    root = make_three_days(workspace_directory)
    output = run_report(capsys, [str(root), "--since", "2027-01-01"])
    assert "no activity found in window" in output
    assert "ALL-TIME: 0.1h over 3 active days" in output


def test_window_covering_all_activity_still_prints_all_time(
    workspace_directory, capsys
):
    root = make_three_days(workspace_directory)
    output = run_report(capsys, [str(root), "--since", "2026-06-01"])
    assert "ALL-TIME: 0.1h over 3 active days" in output


# ---- last 30 days and per-week table -------------------------------------


def test_last_thirty_days_uses_injected_today(workspace_directory, capsys):
    root = workspace_directory / "projects"
    write_session(
        root / "p" / "old.jsonl",
        ["2026-05-31T10:00:00Z", "2026-05-31T10:10:00Z"],
    )
    write_session(
        root / "p" / "new.jsonl",
        ["2026-06-01T10:00:00Z", "2026-06-01T10:05:00Z"],
    )
    output = run_report(capsys, [str(root)], today=date(2026, 6, 30))
    assert "Last 30 days wall-clock: 0.1h" in output
    both = [line for line in output.splitlines() if line.startswith("Last 30 days")]
    assert len(both) == 1


def test_last_thirty_days_respects_requested_window(workspace_directory, capsys):
    root = workspace_directory / "projects"
    write_session(root / "p" / "old.jsonl", ["2026-05-01T10:00:00Z"])
    write_session(
        root / "p" / "recent.jsonl",
        ["2026-06-20T10:00:00Z", "2026-06-20T10:10:00Z"],
    )
    write_session(
        root / "p" / "shown.jsonl",
        ["2026-06-29T10:00:00Z", "2026-06-29T10:04:00Z"],
    )
    output = run_report(
        capsys,
        [str(root), "--since", "2026-06-29"],
        today=date(2026, 6, 30),
    )
    assert "Last 30 days wall-clock: 0.1h" in output


def test_per_week_table_starts_on_monday(workspace_directory, capsys):
    root = workspace_directory / "projects"
    # 2026-06-01 is a Monday; 06-07 is the Sunday that closes that week.
    write_session(root / "p" / "a.jsonl", ["2026-06-01T10:00:00Z"])
    write_session(root / "p" / "b.jsonl", ["2026-06-07T10:00:00Z"])
    write_session(root / "p" / "c.jsonl", ["2026-06-08T10:00:00Z"])
    output = run_report(capsys, [str(root)])
    assert "Per-week wall-clock hours (Mon start):" in output
    assert "  week of 2026-06-01    0.03h" in output
    assert "  week of 2026-06-08    0.02h" in output


def test_hours_bars_scale_with_time(workspace_directory, capsys):
    root = workspace_directory / "projects"
    stamps = [
        (datetime(2026, 6, 1, 8, 0, tzinfo=UTC) + timedelta(minutes=10 * step))
        .isoformat()
        .replace("+00:00", "Z")
        for step in range(25)
    ]  # 08:00 to 12:00 in 10 minute steps: one burst of 4h01m
    write_session(root / "p" / "a.jsonl", stamps)
    output = run_report(capsys, [str(root)])
    day_line = next(
        line for line in output.splitlines() if line.startswith("  2026-06-01")
    )
    assert day_line.endswith("#" * 8)
    week_line = next(line for line in output.splitlines() if "week of" in line)
    assert week_line.endswith("#" * 4)
