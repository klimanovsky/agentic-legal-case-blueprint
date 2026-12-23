---
doc_id: ""                    # e.g., M42
date: ""                      # Document date (YYYY-MM-DD)
received_date: ""             # Actual receipt/service date (important for statutory deadlines)
type: ""                      # decision | motion | claim | response | protocol | evidence | correspondence
party: ""                     # court | self | opponent | expert | third_party
status: "active"              # active | pending | fulfilled | appealed | superseded | info
title: ""                     # Short descriptive title
related_ids: []               # Linked doc_ids, e.g., ["M41", "E03"]
topics: []                    # Issue tags, e.g., ["discovery", "deadlines"]
deadlines: []
  # Example entry:
  # - date: "2026-05-28"
  #   owner: "opponent"       # self | opponent | court | third_party
  #   action: "Produce requested 2025 bank statements"
  #   done: false
language: ""                  # Original language ISO code: en | he | ru, etc.
total_pages: 0
source_file: ""               # Original PDF filename
source_sha256: ""             # SHA-256 hash of original PDF
full_text_md: ""              # Path to verbatim file: sources_md/<stem>.full.md
drive_url: ""                 # Direct Google Drive link to original PDF
illegible_pages: []           # Physical PDF page numbers containing [ILLEGIBLE]
---

# {{doc_id}} — {{title}} ({{date}})

## Executive Summary
Concise 3-5 sentence summary: who filed/issued the document, what was decided or demanded, and how it impacts the current case posture.

## Key Facts & Rulings
- Fact or ruling 1 ({{doc_id}}, p. X)
- Fact or ruling 2 ({{doc_id}}, p. Y)

## Obligations & Procedural Deadlines
| Deadline | Owner | Required Action | Source | Status |
| :--- | :--- | :--- | :--- | :--- |
| YYYY-MM-DD | Party | Action description | ({{doc_id}}, p. X) | Open |

## Verbatim Quotes
> "Exact character-for-character quote from the original without corrections."
> — **({{doc_id}}, p. X)**

> "Second material quote."
> — **({{doc_id}}, p. Y)**

## Notes, Risks & Potential Contradictions
- Note source typos, discrepancies with prior filings (`related_ids`), or items requiring manual review against the original PDF in Google Drive.
