# AGENTS.md — Case Repository Operating Constitution

This file defines mandatory rules for any AI agent, coding assistant, or subagent operating in this repository. Follow these rules strictly regardless of platform (Google Antigravity, Claude Code, OpenAI Codex, Gemini CLI, Cursor, or local LLM).

---

## 1. Mission & Non-Negotiable Ground Rules

This repository is the **canonical textual record** of a legal case. Original binary files (PDFs, scans, audio) live exclusively in Google Drive and temporarily in `inbox/`.

1. **Zero Hallucinations:** Never invent facts, dates, sums, case citations, procedural rules, or document contents. If information is missing from the repository, state clearly: `"Not found in repository records."`
2. **Mandatory Page-Level Citations:** Every factual assertion, deadline, obligation, or quote must cite its source using the exact format `(<DOC_ID>, p. N)` or `(<DOC_ID>, pp. N-M)` (e.g., `(M42, p. 3)`).
3. **Zero Auto-Correction of Originals:** When transcribing or quoting source documents, preserve typos, grammatical errors, misstated dates, and formatting quirks verbatim. Errors by a party or court may be legally significant.
4. **No Case Binaries in Git:** Never stage, commit, or move case `.pdf`, `.png`, `.jpg`, `.heic`, or audio files into tracked folders (including `assets/`, which is reserved strictly for public blueprint media). All raw case files stay in `inbox/` (gitignored).
5. **Human-in-the-Loop Boundary:** You assist with indexing, fact-checking, Red-Team critique, and drafting. Never claim to provide formal legal advice, and never execute external actions (sending emails, uploading files, modifying calendars) without explicit human confirmation.

---

## 2. Repository Layout & Single Source of Truth

| Path | Role | Edit Policy |
| :--- | :--- | :--- |
| `inbox/` | Temporary local staging for raw PDFs and batches | Gitignored; delete temporary `.batches/` after intake |
| `sources_md/` | Verbatim full-text Markdown (`<stem>.full.md`) with page anchors | **Immutable** once verified; do not summarize or edit wording |
| `docs/` | Analytical YAML case cards (`<stem>.md`), 1 per significant PDF | Update statuses, links, and cross-references as case evolves |
| `drafts/` | Version-controlled motions, outlines, responses, talking points | Actively edited; track revisions via `git diff` |
| `registry.csv` | Flat machine-readable index of all ingested documents | Update on every intake or status change |
| `TIMELINE.md` | Chronological log of filings, orders, and key events | Append/maintain in strict date order (`YYYY-MM-DD`) |
| `.agents/skills/` | Reusable procedural workflows (`SKILL.md` + scripts + templates) | Load progressively only when relevant to the task |
| `.agents/roles/` | Isolated subagent role specifications | Adopt in clean context to prevent confirmation bias |
| `assets/` | Public blueprint media (OG cards, slides, styles) | Template-only; delete and remove `!assets/**` for real cases |

---

## 3. Naming & Identifier Conventions

* **File Stem Format:** `YYYY-MM-DD_<DOC_ID>_<Short_Title>` (ASCII or clean UTF-8, underscores instead of spaces).
  * Original PDF in Drive / `inbox/`: `2026-05-14_M42_Decision.pdf`
  * Verbatim transcription: `sources_md/2026-05-14_M42_Decision.full.md`
  * Analytical card: `docs/2026-05-14_M42_Decision.md`
* **Document ID Prefixes (`doc_id`):**
  * `M##` — Motions, applications, and corresponding court decisions (share the same number or link via `related_ids`)
  * `C##` — Primary claims, statements of defense, counterclaims
  * `D##` — Standalone court orders, judgments, protocols
  * `E##` — Exhibits, contracts, financial records, expert reports
  * `L##` — Formal correspondence and notices between counsel/parties
* **Dates:** Always use ISO 8601 (`YYYY-MM-DD`) in filenames, YAML frontmatter, `registry.csv`, and `TIMELINE.md`.

---

## 4. Retrieval & Fact-Verification Protocol

Do not load entire directories into context when searching. Use deterministic text search first:

1. **Search Cards First (`docs/`):** Run `rg -i "<term>" docs/` to locate relevant `doc_id`s, dates, statuses, and summaries.
2. **Verify Exact Wording in `sources_md/`:** Before inserting any verbatim quote into a card or draft, verify it character-for-character against `sources_md/*.full.md` using `rg`.
3. **Resolve Physical Page Numbers:** Every `.full.md` file marks physical PDF pages with two anchors:
   ```markdown
   <!-- page: N -->
   ###### [<DOC_ID> | p. N]
   ```
   Always resolve a citation to the nearest preceding `<!-- page: N -->` marker. If a quoted passage crosses a `---` page separator, inspect both sides and cite `(<DOC_ID>, pp. N-N+1)`.
4. **Never Confuse Printed vs. Physical Page Numbers:** Citations must always reference the **physical PDF page number** recorded in `<!-- page: N -->`.

---

## 5. PDF Ingestion Standard (No OCR Libraries)

Whenever asked to ingest a new PDF, load and execute `.agents/skills/case-intake/SKILL.md`. Key non-negotiable rules:

* **Always batch long PDFs** via `.agents/skills/case-intake/scripts/split_pdf.py --batch-size 4` to prevent skipped pages, summary drift, or misaligned page numbers.
* **Transcribe verbatim** using multimodal vision/PDF reading in the document's **original language** (never translate inside `sources_md/*.full.md`; working translations belong inside `docs/*.md` clearly labeled as *Working Translation*).
* **Mark non-text artifacts explicitly:** `[Letterhead: ...]`, `[Seal: ...]`, `[Stamp: ...]`, `[Signature: ...]`, `[Handwritten: ...]`, `[Crossed out: ...]`.
* **Never guess unclear text:** Mark unreadable text strictly as `[ILLEGIBLE]` (or `[ILLEGIBLE: possibly "..."]`) and record the page number in the card's `illegible_pages` YAML array for manual human review.

---

## 6. Metadata & Index Schemas

### Analytical Card YAML (`docs/*.md`)
Every card must follow `.agents/skills/case-intake/assets/card-template.md` and contain:
* `doc_id`, `date`, `received_date`, `type`, `party`, `status`, `title`
* `related_ids`, `topics`, `deadlines` (array of `{date, owner, action, done}`)
* `language`, `total_pages`, `source_file`, `source_sha256`, `full_text_md`, `drive_url`, `illegible_pages`

### Master Registry (`registry.csv`)
Maintain strict column order:
```csv
doc_id,date,type,party,status,title,card_path,full_md_path,drive_url
```

---

## 7. Skills & Subagent Roles

### Skills (`.agents/skills/`)
* `case-intake` — Ingest a PDF from `inbox/` into `sources_md/`, `docs/`, `registry.csv`, and `TIMELINE.md`.
* `deadline-audit` — Deterministically parse YAML `deadlines` across `docs/` and report open/overdue items.

### Subagent Roles (`.agents/roles/`)
When the platform supports subagents, spawn them in **isolated context** using the corresponding role file. Otherwise, explicitly adopt one role at a time:

* **`fact-checker` (`.agents/roles/fact-checker.md`):** Read-only access to `docs/` and `sources_md/`. Returns verified facts, dates, and exact page citations only—no strategic opinions.
* **`opposing-counsel` (`.agents/roles/opposing-counsel.md`):** Adversarial Red-Team reviewer. Receives a draft from `drafts/` plus verified facts, and attacks logical gaps, weak evidence, and contradictions with prior filings.
* **`drafter` (`.agents/roles/drafter.md`):** Produces or revises documents in `drafts/` grounded strictly in verified citations and Red-Team feedback.

---

## 8. End-of-Task Safety Checklist

Before finishing any intake, audit, or drafting task, verify and report to the user:
1. `git status` confirms **zero** case `.pdf`, `.png`, or `inbox/` files are staged or tracked.
2. Every quote in new or modified `docs/` or `drafts/` files matches `sources_md/` verbatim with an accurate `(<DOC_ID>, p. N)` citation.
3. All `[ILLEGIBLE]` pages are listed explicitly for manual check against the original PDF in Google Drive.
4. All newly discovered **procedural deadlines** are highlighted at the end of the response so the human can add them to a calendar.
