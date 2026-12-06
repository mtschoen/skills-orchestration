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

PART 2 - WALL-CLOCK TIME: run
`python <skill-root>/scripts/hours_walltime.py --since <start> --until <end>`
(<skill-root> is the installed cost-estimator skill directory). It computes
active hours with parallel sessions counted once (union of engagement
bursts), not summed session durations. Fold its output in.

OUTPUT: one markdown summary - headline (total spend, wall-clock active
hours, active days, date range) up top, per-day/per-session detail below.
Note coverage caveats so the $ figure reads as a floor, not exact.
```

---

## Notes

- `hours_walltime.py` reports your **whole** history unless you pass
  `--since` and `--until` (YYYY-MM-DD, inclusive). Pass the same range as
  Part 1 so the cost number and the hours cover the same window; the
  all-time total is still printed as a separate line.
- The two halves measure different things, and that contrast is the point:
  cost is dominated by cheap cache reads (0.1x input rate), while wall-clock
  collapses parallel sessions. The headline tells a leverage story, not a
  usage tally.
- Pricing in cost-estimator drifts with Anthropic's rate table; the skill
  prices per the canonical Opus/Sonnet/Haiku rates (flat across the
  1M-context tier, cache read 0.1x, cache write 1.25x). Sanity-check against
  current pricing if the numbers feed anything load-bearing.
