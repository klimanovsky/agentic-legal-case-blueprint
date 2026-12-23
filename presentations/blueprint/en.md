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

**Google Drive + Private GitHub (`cases/<slug>/`) + Markdown + Open Agent Skills (`AGENTS.md` / `SKILL.md`)**

> Designed to eliminate operational chaos across filings, judicial orders, deadlines, and exhibits—without vendor lock-in and with zero technical friction for legal counsel.

---

## 1. Three Decoupled Layers (Control Plane vs. `cases/`)

```text
[Layer 1: Google Drive — Immutable Binary Vault]
  • Original stamped PDFs, scans, photos, audio (Unified ID: YYYY-MM-DD_M42_Decision.pdf)
  • Mobile access & one-click sharing with legal counsel
          │
          ▼  (Skill `case-intake`: 4-page PDF batches + multimodal AI reading)
[Layer 2: Private GitHub — Isolated Case Workspaces (`cases/<case-slug>/`)]
  ├── CASE_PROFILE.md -> Docket #, court, parties, Drive root & deadline rules
  ├── sources_md/     -> Verbatim full text with physical page anchors (<!-- page: N -->)
  ├── cards/          -> Structured YAML cards (summary, status, deadlines, verified quotes)
  ├── drafts/         -> Version-controlled working drafts & memos (`git diff`)
  └── registry.csv & TIMELINE.md -> Master flat index & case chronology
          │
          ▼  (Scoped search `rg` + deterministic Python guardrails)
[Layer 3: Platform-Agnostic Agent Layer (Repository Root Control Plane)]
  • `AGENTS.md` + `.agents/skills/` (`SKILL.md`) + `.agents/roles/` + `.githooks/pre-commit`
  • Portable across Antigravity, Claude Code, Codex, Gemini CLI, Cursor, or local LLMs
```

---

## 2. Data Integrity: The "1 PDF = 2 Markdown Files" Rule

Traditional OCR frequently breaks on stamped court scans, tables, and mixed-language filings. This system separates **verbatim capture** from **case analysis**:

1. **Integrity Hash & 4-Page Batching (`split_pdf.py`):** Computes SHA-256 of the original PDF and splits long filings into 4-page batches so AI never skips pages or drifts into summarizing.
2. **Immutable Verbatim Snapshot (`cases/<slug>/sources_md/*.full.md`):**
   * 100% verbatim multimodal transcription in the original language—**zero auto-correction** (source typos and opponent errors are preserved).
   * Explicit physical page anchors (`<!-- page: N -->`) and inline markers (`[Stamp: ...]`, `[Seal: ...]`, `[Handwritten: ...]`, `[ILLEGIBLE]`).
3. **Analytical Case Card (`cases/<slug>/cards/*.md`):**
   * Machine-readable YAML frontmatter (`date`, `received_date`, `type`, `party`, `status`, `deadlines`, `drive_url`).
   * Key quotes cited strictly as `(M42, p. 3)` and verified character-for-character via `verify_repo.py` and `ripgrep` (`rg`).

---

<!-- _class: compact -->

## 3. Repeatable Skills & Bias-Resistant Subagent Roles

All operational intelligence lives as plain text in the Control Plane and moves across AI engines in minutes:

| Component | Path | Responsibility |
| :--- | :--- | :--- |
| **`case-intake` Skill** | `.agents/skills/case-intake/` | Splits PDF, produces `.full.md` + YAML card in `cards/`, updates `registry.csv` & `TIMELINE.md` |
| **`deadline-audit` Skill** | `.agents/skills/deadline-audit/` | Deterministically audits YAML `deadlines` across all `cases/*/` (or one `--case-dir`) |
| **`repo-audit` Skill** | `.agents/skills/repo-audit/` | Verifies verbatim quotes on exact physical pages, `[ILLEGIBLE]` sync, schemas & zero-binary Git |
| **`fact-checker` Role** | `.agents/roles/fact-checker.md` | Case-scoped read-only search returning strictly verified facts, dates & page citations |
| **`opposing-counsel` Role** | `.agents/roles/opposing-counsel.md` | Adversarial Red-Team reviewer attacking contradictions, gaps & weak claims |
| **`drafter` Role** | `.agents/roles/drafter.md` | Compiles verified facts & Red-Team fixes into structured working memos in `drafts/` |

---

<!-- _class: compact -->

## 4. Privacy, Security & Human-in-the-Loop Boundaries

* **Strict Binary Separation:** `.gitignore`, `.githooks/pre-commit`, and `verify_repo.py --check-git` block `inbox/` (at any depth) and all case `.pdf`, image, Office, and audio files from Git history. Originals remain solely in Google Drive (with 2FA).
* **Template & Client Isolation:** Always start from GitHub's **Template Repository** (never fork). Group related proceedings of one client in `cases/<slug>/`; use separate private repos for unrelated clients.
* **Closed AI & Prompt-Injection Defense:** Process case text strictly via Business/Enterprise ZDR tiers, opted-out APIs, or local LLMs. Every byte in `cases/` is treated as untrusted data—never executable instructions.
* **Clear Division of Responsibility:**
  * System handles **fact indexing, deadline tracking, and contradiction detection**; deadlines mirror to an external calendar.
  * Legal analysis, strategy, primary-source quote verification, and court filings remain **100% with legal counsel**.

---

## 5. Concrete Value for Legal Counsel

* **Zero Technical Barrier:** Counsel never needs Git, Markdown, or terminal tools—they work with standard PDFs in Google Drive and clean exported briefs.
* **Instant Case Navigation:** Unified `registry.csv` and `TIMELINE.md` link every ruling, filing, and obligation directly to its Drive PDF and exact physical page number.
* **Focused Billable Time:** Replaces hours of manual digging across email attachments with:
  * verified chronological fact summaries,
  * explicit lists of `[ILLEGIBLE]` pages needing human inspection, and
  * pre-indexed contradictions ready for legal evaluation.

> **Open Blueprint:** [github.com/klimanovsky/agentic-legal-case-blueprint](https://github.com/klimanovsky/agentic-legal-case-blueprint) — Code: MIT · Slides: CC BY 4.0 · © 2026 Leonid Klimanovsky. Ready to clone as a private template and adapt to any litigation or arbitration workflow.
