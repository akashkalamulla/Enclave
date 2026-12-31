# Review report template

---

# <App name>: quality review

**Scope:** repos/paths reviewed · **Commit:** · **Date:** · **Lenses applied:**

## Executive summary
Five lines max: overall health, the biggest risk, the biggest drag on development speed, and the one thing to do this week.

## Top 5 actions
| # | Action | Fixes findings | Severity | Effort |
|---|---|---|---|---|
| 1 | | | | S/M/L |

## Findings

Group by severity (CRITICAL → LOW); within a group, order by change frequency of the affected code. One entry per root cause:

```
### [SEVERITY] <Short, specific title>
- Where: path:line (symbol); other occurrences: …
- Lens/principle: <named principle, smell, antipattern, red flag> (<skill>), and secondary lens if any
- Evidence: what in the code/scanner/git history shows it (a concrete timeline for races)
- Impact: the concrete consequence (outage, data loss, bug risk, cost of change)
- Fix: specific change, the refactoring sequence if structural, and tests needed first
- Effort: S (< 1 day) / M (days) / L (week+)
```

## Phased fix plan
1. **Stabilise (this week):** CRITICAL runtime, data and security fixes, each with a test.
2. **Make it safe to change (next 2–4 weeks):** characterization tests around hotspots; break testability obstacles.
3. **Restructure (ongoing, alongside features):** architectural and design fixes in small refactoring steps, hotspots first; preparatory refactoring before each related feature.
4. **Polish (continuous):** code-level cleanups as each area is touched.

## Metrics to track
- Scanner counts (long functions, cycles, resilience candidates) per release.
- Test coverage of hotspot files.
- Incident count and MTTR; p99 latency; error rate.
- Lead time for changes in hotspot areas.

## Appendix
- Scanner outputs (or summaries).
- Things reviewed and found fine, so readers know they were checked.
