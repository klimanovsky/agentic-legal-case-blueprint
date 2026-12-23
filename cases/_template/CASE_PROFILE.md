---
case_slug: ""                 # Folder name under cases/, e.g., 2026-main-claim
case_name: ""                 # e.g., Acme Corp. v. Doe Consulting LLC
case_number: ""               # Court docket / proceeding number
court: ""                     # Court / tribunal & branch
jurisdiction: ""              # Country / state / procedural ruleset
parties:
  self: ""                    # Applicant / Plaintiff / Respondent name
  opponent: ""                # Opposing party name
counsel:
  self: ""                    # Lead counsel name & firm
  opponent: ""                # Opposing counsel name & firm
drive_root_url: ""            # Root Google Drive folder containing immutable originals
deadline_basis_notes: ""      # e.g., Calendar days vs. court days, recess rules, timezone
status: "active"              # active | stayed | appeal | closed
---

# Case Profile — {{case_name}}

## Overview
Brief 2–4 line factual background of the proceeding, core relief sought, and current procedural posture.

## Key Contacts & Access
- **Google Drive Binary Vault:** `<drive_root_url>`
- **Primary Counsel:** `<counsel.self>`
- **Opposing Counsel:** `<counsel.opponent>`

## Procedural Notes
- Record jurisdiction-specific service rules, court recess windows, or standing judicial orders that govern deadline calculations.
