# Cost + wall-clock-time breakdown prompt

Paste the block below into Claude Code on a machine that has the
`cost-estimator` skill installed. Its `scripts/hours_walltime.py` computes the
wall-clock half, and both halves just walk `~/.claude/projects/**/*.jsonl` (or
the roots in `AGENTS_COST_ROOTS`), so they run on any machine that has your
session transcripts.

---

```text
Two-part breakdown of my Claude Code usage, like the talk's cost+time slide.

Date range: <e.g. "last 30 days" or "2026-05-01 to 2026-05-31">

PART 1 - COST: invoke the cost-estimator skill for that range.

PART 2 - WALL-CLOCK TIME: reuse the exact project roots selected for Part 1.
Pass the same positional paths for [ROOT ...], or omit them if Part 1 used
the environment or default root. Run
`python3 <skill-root>/scripts/hours_walltime.py [ROOT ...] --since <start> --until <end>`
(<skill-root> is the installed cost-estimator skill directory). It computes
active hours with parallel sessions counted once (union of engagement
bursts), not summed session durations. Fold its output in.

OUTPUT: one markdown summary - headline (total spend, wall-clock active
hours, active days, requested date range) up top, per-day/per-session detail
below. In the headline and per-day detail, label cost as whole sessions
selected by first timestamp against UTC bounds, and time as engagement-burst
time clipped to local calendar days. Do not describe the two windows as
identical. Note coverage caveats so the $ figure reads as a floor, not exact.
```

---

## Notes

- `hours_walltime.py` reports your **whole** history unless you pass
  `--since` and `--until` (YYYY-MM-DD, inclusive). Pass the requested range
  to both parts, while preserving their distinct cost and time bases in the
  report; the all-time total is still printed as a separate line.
- The two halves measure different things, and that contrast is the point:
  wall-clock collapses parallel sessions, while cost sums token usage. The
  headline tells a leverage story, not a usage tally.
- Consult `scripts/pricing.py` for the estimator's applicable model and cache
  rates, and the cost report's model breakdown for the observed cost mix.
  Sanity-check against current pricing if the numbers feed anything
  load-bearing.
