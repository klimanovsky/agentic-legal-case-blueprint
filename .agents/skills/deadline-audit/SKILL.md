---
name: deadline-audit
description: >
  Deterministically parse YAML frontmatter across all analytical cards in
  `cases/*/cards/` (or a single `--case-dir`) to list open, upcoming, and
  overdue procedural deadlines and flag any cards with unverified [ILLEGIBLE]
  pages. Zero date hallucinations.
---

# Skill: Procedural Deadline Audit (`deadline-audit`)

## Execution
Run the deterministic Python script (never manually scan dates by memory):

```bash
# Unified audit across ALL active cases under cases/*/
python3 .agents/skills/deadline-audit/scripts/check_deadlines.py

# Single-case audit
python3 .agents/skills/deadline-audit/scripts/check_deadlines.py --case-dir cases/<case-slug>
```

Optional flags:
- `--case-dir <path>` — audit a single portable case directory (e.g., `examples/acme-v-doe`).
- `--cases-root <path>` — override root folder containing case directories (default: `cases`).
- `--include-done` — include completed deadlines in the report.
- `--as-of YYYY-MM-DD` — evaluate overdue status against a specific reference date.

## Output Handling
1. Present the script's Markdown table verbatim to the user.
2. Highlight any **OVERDUE** items or deadlines due within the next **7 days**.
3. Call out any estimated deadlines tagged `[NEEDS COUNSEL CONFIRMATION]` (relative timeframes calculated from `date` vs. `received_date`, calendar vs. court/business days, or potential court recesses must always be confirmed by counsel).
4. Remind the user to mirror all upcoming deadlines into their external calendar with dual reminders.
