---
name: deadline-audit
description: >
  Deterministically parse YAML frontmatter across all analytical cards in docs/
  to list open, upcoming, and overdue procedural deadlines and flag any cards
  with unverified [ILLEGIBLE] pages. Zero date hallucinations.
---

# Skill: Procedural Deadline Audit (`deadline-audit`)

## Execution
Run the deterministic Python script (never manually scan dates by memory):

```bash
python3 .agents/skills/deadline-audit/scripts/check_deadlines.py --docs-dir docs
```

Optional flags:
- `--include-done` — include completed deadlines in the report.
- `--as-of YYYY-MM-DD` — evaluate overdue status against a specific reference date.

## Output Handling
1. Present the script's Markdown table verbatim to the user.
2. Highlight any **OVERDUE** items or deadlines due within the next **7 days**.
3. Call out any estimated deadlines tagged `[NEEDS COUNSEL CONFIRMATION]` (relative timeframes calculated from `date` vs. `received_date`, calendar vs. court/business days, or potential court recesses must always be confirmed by counsel).
4. Remind the user to mirror all upcoming deadlines into their external calendar with dual reminders.
