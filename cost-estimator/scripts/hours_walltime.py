"""Wall-clock active hours from Claude Code transcripts (multi-root).

Answers "how many hours was I actually working with Claude Code?" without
double counting parallel sessions:

- per PARENT session (subagent transcripts are excluded because they run
  inside the parent's wall time), detect engagement bursts: runs of events
  where each consecutive gap is at most 15 minutes;
- each burst becomes an interval [first event, last event + 60 seconds]
  (a single-event burst gets 60 seconds);
- the intervals are unioned across all sessions so parallel sessions count
  once, then split at local midnight for the per-day and per-week tables.

Roots resolve like the other cost-estimator scripts: positional paths, else
the AGENTS_COST_ROOTS environment variable, else ~/.claude/projects.
--since / --until (YYYY-MM-DD, inclusive) window every table and total; the
all-time total is still printed when a window is given.

Usage:
    python hours_walltime.py [ROOT ...] [--since YYYY-MM-DD] [--until YYYY-MM-DD]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone, tzinfo
from pathlib import Path

from roots import _resolve_roots

GAP_CAP = timedelta(minutes=15)  # a longer gap starts a new burst
TRAILING_FUDGE = timedelta(seconds=60)  # added after the last event of a burst
LAST_DAYS_WINDOW = 30


def parse_timestamp(value):
    """Parse an ISO-8601 transcript timestamp, or return None."""
    if not isinstance(value, str):
        return None
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def session_bursts(path: Path):
    """Return the (start, end) burst intervals of one session transcript."""
    timestamps = []
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if '"timestamp"' not in line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                moment = parse_timestamp(record.get("timestamp"))
                if moment is not None:
                    timestamps.append(moment.astimezone(timezone.utc))
    except OSError as error:
        print(f"warning: could not read {path}: {error}", file=sys.stderr)
        return []
    if not timestamps:
        return []
    timestamps.sort()
    bursts = []
    burst_start = previous = timestamps[0]
    for moment in timestamps[1:]:
        if moment - previous > GAP_CAP:
            bursts.append((burst_start, previous + TRAILING_FUDGE))
            burst_start = moment
        previous = moment
    bursts.append((burst_start, previous + TRAILING_FUDGE))
    return bursts


def merge_intervals(intervals):
    """Union overlapping or touching intervals."""
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def split_by_local_day(intervals, report_timezone: tzinfo | None = None):
    """Yield (local date, seconds) chunks, splitting intervals at midnight."""
    for start, end in intervals:
        cursor = start.astimezone(timezone.utc)
        end = end.astimezone(timezone.utc)
        day = cursor.astimezone(report_timezone).date()
        end_day = end.astimezone(report_timezone).date()
        while day < end_day:
            midnight = datetime.combine(
                day + timedelta(days=1), datetime.min.time(), tzinfo=report_timezone
            )
            next_midnight = midnight.astimezone(timezone.utc)
            yield day, (next_midnight - cursor).total_seconds()
            cursor = next_midnight
            day = cursor.astimezone(report_timezone).date()
        seconds = (end - cursor).total_seconds()
        if seconds > 0:
            yield day, seconds


def seconds_per_day(
    intervals, report_timezone: tzinfo | None = None
) -> dict[date, float]:
    totals: dict[date, float] = defaultdict(float)
    for day, seconds in split_by_local_day(intervals, report_timezone):
        totals[day] += seconds
    return dict(totals)


def seconds_per_week(per_day: dict[date, float]) -> dict[date, float]:
    """Group per-day seconds by the Monday that starts each week."""
    totals: dict[date, float] = defaultdict(float)
    for day, seconds in per_day.items():
        totals[day - timedelta(days=day.weekday())] += seconds
    return dict(totals)


def in_window(day: date, since: date | None, until: date | None) -> bool:
    return (since is None or day >= since) and (until is None or day <= until)


def collect_intervals(projects_roots):
    """Walk every root; return (raw per-session bursts, parent session count)."""
    raw_intervals = []
    parent_count = 0
    for label, projects_root in projects_roots:
        if not projects_root.is_dir():
            sys.exit(f"error: {projects_root} not found")
        parents = [
            path
            for path in projects_root.rglob("*.jsonl")
            if "subagents" not in path.parts
        ]
        parent_count += len(parents)
        print(
            f"{label}: {projects_root}: {len(parents)} parent sessions", file=sys.stderr
        )
        for path in parents:
            raw_intervals.extend(session_bursts(path))
    return raw_intervals, parent_count


def format_report(union_days, raw_days, since, until, today) -> list[str]:
    """Build the report lines from per-day union and raw second totals."""
    shown_union = {d: s for d, s in union_days.items() if in_window(d, since, until)}
    shown_raw = {d: s for d, s in raw_days.items() if in_window(d, since, until)}
    lines = [
        f"gap cap: {GAP_CAP.total_seconds() / 60:.0f} minutes, "
        f"trailing fudge {TRAILING_FUDGE.total_seconds():.0f}s, parent sessions only"
    ]
    windowed = since is not None or until is not None
    all_time = (
        f"ALL-TIME: {sum(union_days.values()) / 3600:.1f}h over "
        f"{len(union_days)} active days"
    )
    if not shown_union:
        message = "no activity found in window" if union_days else "no activity found"
        return lines + [message] + ([all_time] if windowed else [])

    union_total = sum(shown_union.values())
    raw_total = sum(shown_raw.values())
    overlap = raw_total - union_total
    first_day, last_day = min(shown_union), max(shown_union)
    label = "WALL-CLOCK active hours"
    if windowed:
        label = (
            f"WINDOW {since.isoformat() if since else 'start'} to "
            f"{until.isoformat() if until else 'end'}: {label}"
        )
    lines += [
        "",
        f"{label} (parallel sessions counted once): {union_total / 3600:.1f}h",
        f"Raw sum across sessions (parallel counted N times):       {raw_total / 3600:.1f}h",
        f"Overlap collapsed: {overlap / 3600:.1f}h "
        f"({100 * overlap / raw_total:.0f}% of raw)",
        f"({len(shown_union)} active days, {first_day.isoformat()} to "
        f"{last_day.isoformat()})",
    ]
    if windowed:
        lines.append(all_time)

    cutoff = today - timedelta(days=LAST_DAYS_WINDOW - 1)
    last_days = sum(s for d, s in shown_union.items() if cutoff <= d <= today)
    lines += ["", f"Last {LAST_DAYS_WINDOW} days wall-clock: {last_days / 3600:.1f}h"]

    lines += ["", "Per-day wall-clock hours:"]
    for day in sorted(shown_union):
        hours = shown_union[day] / 3600
        lines.append(f"  {day.isoformat()}  {hours:5.2f}h  {'#' * int(hours * 2)}")

    lines += ["", "Per-week wall-clock hours (Mon start):"]
    weeks = seconds_per_week(shown_union)
    for monday in sorted(weeks):
        hours = weeks[monday] / 3600
        lines.append(
            f"  week of {monday.isoformat()}  {hours:6.2f}h  {'#' * int(hours)}"
        )
    return lines


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "roots",
        nargs="*",
        type=Path,
        help="projects roots to walk (default: AGENTS_COST_ROOTS, "
        "else ~/.claude/projects)",
    )
    parser.add_argument(
        "--since",
        type=date.fromisoformat,
        default=None,
        help="first day to include (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--until",
        type=date.fromisoformat,
        default=None,
        help="last day to include (YYYY-MM-DD)",
    )
    return parser


def main(argv=None, today: date | None = None, tzinfo: tzinfo | None = None) -> None:
    """Run the report. `today` and `tzinfo` are injectable for tests."""
    arguments = build_parser().parse_args(argv)
    if today is None:
        today = datetime.now(tzinfo).date()
    projects_roots = _resolve_roots(
        arguments.roots, [], os.environ.get("AGENTS_COST_ROOTS")
    )
    raw_intervals, _ = collect_intervals(projects_roots)
    merged = merge_intervals(raw_intervals)
    print(
        f"bursts: {len(raw_intervals)} before union, {len(merged)} after",
        file=sys.stderr,
    )
    for line in format_report(
        seconds_per_day(merged, tzinfo),
        seconds_per_day(raw_intervals, tzinfo),
        arguments.since,
        arguments.until,
        today,
    ):
        print(line)


if __name__ == "__main__":
    main()
