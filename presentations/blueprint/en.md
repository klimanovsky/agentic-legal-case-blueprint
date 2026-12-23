---
marp: true
theme: case-blueprint
paginate: true
header: "Agentic Legal Case Blueprint — Custom Architecture"
footer: "© 2026 Leonid Klimanovsky · [github.com/klimanovsky/agentic-legal-case-blueprint](https://github.com/klimanovsky/agentic-legal-case-blueprint) · CC BY 4.0"
---

<!-- _class: lead -->

# Agentic Legal Case Blueprint
## A Platform-Agnostic "Digital Twin" for Legal Case Management

**Google Drive + Private GitHub + Markdown + Open Agent Skills (`AGENTS.md` / `SKILL.md`)**

> Designed to eliminate operational chaos across filings, judicial orders, deadlines, and exhibits—without vendor lock-in and with zero technical friction for legal counsel.

---

## 1. Three Decoupled Layers

```text
[Layer 1: Google Drive — Immutable Binary Vault]
  • Original stamped PDFs, scans, photos, audio (Unified ID: YYYY-MM-DD_M42_Decision.pdf)
  • Mobile access & one-click sharing with legal counsel
          │
          ▼  (Skill `case-intake`: 4-page PDF batches + multimodal AI reading)
[Layer 2: Private GitHub — Canonical Text Core (Markdown Only)]
  ├── sources_md/   -> Verbatim full text with physical page anchors (<!-- page: N -->)
  ├── docs/         -> Structured YAML cards (summary, status, deadlines, verified quotes)
  ├── drafts/       -> Version-controlled working drafts & memos (`git diff`)
  └── registry.csv & TIMELINE.md -> Master flat index & case chronology
          │
          ▼  (Deterministic search `rg` + Python validators)
[Layer 3: Platform-Agnostic Agent Layer]
  • `AGENTS.md` + `.agents/skills/` (open `SKILL.md` standard) + `.agents/roles/`
  • Portable across Antigravity, Claude Code, Codex, Gemini CLI, Cursor, or local LLMs
```

---

## 2. Data Integrity: The "1 PDF = 2 Markdown Files" Rule

Traditional OCR frequently breaks on stamped court scans, tables, and mixed-language filings. This system separates **verbatim capture** from **case analysis**:

1. **Integrity Hash & 4-Page Batching (`split_pdf.py`):** Computes SHA-256 of the original PDF and splits long filings into 4-page batches so AI never skips pages or drifts into summarizing.
2. **Immutable Verbatim Snapshot (`sources_md/*.full.md`):**
   * 100% verbatim multimodal transcription in the original language—**zero auto-correction** (source typos and opponent errors are preserved).
   * Explicit physical page anchors (`<!-- page: N -->`) and inline markers (`[Stamp: ...]`, `[Seal: ...]`, `[Handwritten: ...]`, `[ILLEGIBLE]`).
3. **Analytical Case Card (`docs/*.md`):**
   * Machine-readable YAML frontmatter (`date`, `received_date`, `type`, `party`, `status`, `deadlines`, `drive_url`).
   * Key quotes cited strictly as `(M42, p. 3)` and character-verified via `ripgrep` (`rg`).

---

## 3. Repeatable Skills & Bias-Resistant Subagent Roles

All operational intelligence lives as plain text inside the repository and moves across AI engines in minutes:

| Component | Path | Responsibility |
| :--- | :--- | :--- |
| **`case-intake` Skill** | `.agents/skills/case-intake/` | Splits PDF, produces `.full.md` + YAML card, updates `registry.csv` & `TIMELINE.md` |
| **`deadline-audit` Skill** | `.agents/skills/deadline-audit/` | Deterministically parses YAML `deadlines` across `docs/`—zero date hallucinations |
| **`fact-checker` Role** | `.agents/roles/fact-checker.md` | Read-only isolated search returning strictly verified facts, dates & page citations |
| **`opposing-counsel` Role** | `.agents/roles/opposing-counsel.md` | Adversarial Red-Team reviewer attacking contradictions, gaps & weak claims |
| **`drafter` Role** | `.agents/roles/drafter.md` | Compiles verified facts & Red-Team fixes into structured working memos in `drafts/` |

---

## 4. Privacy, Security & Human-in-the-Loop Boundaries

* **Strict Binary Separation:** `.gitignore` blocks `inbox/`, case `.pdf`, image, and audio files from ever entering Git history. Originals remain solely in Google Drive (with 2FA) and local temporary staging.
* **Template, Never Fork:** Public blueprint uses GitHub's **Template Repository** mode so real cases always start as clean **Private** repositories.
* **Closed AI Contours Only:** Process case text strictly via Business/Enterprise Zero Data Retention (ZDR) tiers, opted-out APIs, or local LLMs—never consumer training tiers.
* **Clear Division of Responsibility:**
  * System handles **fact indexing, deadline tracking, and contradiction detection**.
  * Every deadline is mirrored into an external calendar with dual reminders.
  * Legal analysis, strategy, original quote verification, and court filings remain **100% with legal counsel**.

---

## 5. Concrete Value for Legal Counsel

* **Zero Technical Barrier:** Counsel never needs Git, Markdown, or terminal tools—they work with standard PDFs in Google Drive and clean exported briefs.
* **Instant Case Navigation:** Unified `registry.csv` and `TIMELINE.md` link every ruling, filing, and obligation directly to its Drive PDF and exact physical page number.
* **Focused Billable Time:** Replaces hours of manual digging across email attachments with:
  * verified chronological fact summaries,
  * explicit lists of `[ILLEGIBLE]` pages needing human inspection, and
  * pre-indexed contradictions ready for legal evaluation.

> **Open Blueprint:** [github.com/klimanovsky/agentic-legal-case-blueprint](https://github.com/klimanovsky/agentic-legal-case-blueprint) — Code: MIT · Slides: CC BY 4.0 · © 2026 Leonid Klimanovsky. Ready to clone as a private template and adapt to any litigation or arbitration workflow.
