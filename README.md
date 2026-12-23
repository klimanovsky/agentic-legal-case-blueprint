# Agentic Legal Case Blueprint

A **platform-agnostic, vendor-free architecture** for organizing court filings, judicial orders, evidence, deadlines, and case strategy using **Google Drive + Private GitHub + Markdown + Open Agent Skills (`AGENTS.md` / `SKILL.md`)**.

> [!CAUTION]
> **DO NOT FORK THIS REPOSITORY FOR REAL CASES.**
> On GitHub, forks of public repositories **cannot be made private**. Pushing confidential legal records to a public fork will expose sensitive data.
> Always click **"Use this template" -> "Create a new repository"** and set visibility to **Private**.

---

## Why This Architecture?

Most legal workflows either lock your files into expensive proprietary silos or scatter PDFs, emails, and notes across unindexed folders. This blueprint separates **immutable originals**, **searchable structured text**, and **AI execution** into three decoupled layers—and cleanly isolates **repository tooling** (Control Plane) from **live case knowledge bases** under `cases/<case-slug>/` (Data Plane):

1. **Google Drive (Binary Vault):** Stores immutable original PDFs, stamped scans, photos, and audio. Easy mobile access and one-click sharing with counsel.
2. **Private GitHub (Canonical Text Core — `cases/<case-slug>/`):** Stores lightweight Markdown only—a `CASE_PROFILE.md` passport, verbatim transcriptions with physical page anchors, structured YAML case cards, a flat `registry.csv`, a master `TIMELINE.md`, and version-controlled drafts (`git diff`). Scales seamlessly from one case to multiple related proceedings (claim, counterclaim, appeal, enforcement).
3. **Platform-Agnostic Agent Layer (`AGENTS.md` + `.agents/`):** Encodes repeatable procedures as open-standard Agent Skills (`SKILL.md`), deterministic Python validators (`verify_repo.py`, `check_deadlines.py`), and bias-resistant subagent roles (`fact-checker`, `opposing-counsel`, `drafter`). Switch freely between Google Antigravity, Claude Code, OpenAI Codex, Gemini CLI, Cursor, or local LLMs without migrating your data.

---

## System Architecture

```mermaid
flowchart TD
    subgraph L1["Layer 1: Binary Vault (Google Drive)"]
        PDF["Original PDFs, Stamped Scans & Audio<br/>Unified ID: YYYY-MM-DD_DOCID_Title.pdf"]
    end

    subgraph L2["Layer 2: Canonical Text Core (Private Git: cases/&lt;slug&gt;/)"]
        PROFILE["CASE_PROFILE.md<br/>Docket #, court, parties, Drive root"]
        FULL["sources_md/*.full.md<br/>Verbatim AI transcription + SHA-256<br/>Physical page anchors: page N"]
        CARDS["cards/*.md<br/>YAML metadata, summary, deadlines,<br/>verified verbatim quotes"]
        INDEX["registry.csv & TIMELINE.md<br/>Flat index & chronology"]
        DRAFTS["drafts/*.md<br/>Version-controlled filings & notes"]
    end

    subgraph L3["Layer 3: Platform-Agnostic Agent Layer (Control Plane)"]
        RULES["AGENTS.md<br/>Zero-hallucination, citation & anti-injection rules"]
        SKILLS[".agents/skills/<br/>case-intake | deadline-audit | repo-audit"]
        ROLES[".agents/roles/<br/>fact-checker | opposing-counsel | drafter"]
        ENGINE["Any AI Engine<br/>Antigravity / Claude Code / Codex / Gemini CLI / Cursor / Local LLM"]
    end

    PDF -->|"1. cases/&lt;slug&gt;/inbox/ + split_pdf.py (4-page batches)"| FULL
    FULL -->|"2. Extract & verify quotes (rg + verify_repo.py)"| CARDS
    CARDS -->|"3. Deterministic updates"| INDEX
    PROFILE & FULL & CARDS -->|"4. Scoped read-only lookup (rg)"| ROLES
    RULES & SKILLS & ROLES --> ENGINE
    ENGINE -->|"5. Verified drafts & Red-Team review"| DRAFTS
```

---

## Core Design Principles

* **Clean Control Plane vs. Data Plane Separation:** All case data lives inside isolated, portable `cases/<case-slug>/` directories with case-relative paths—never mixed with repository tooling, CI, or policies at root.
* **1 PDF = 2 Markdown Files:**
  * `cases/<slug>/sources_md/<stem>.full.md` — immutable, verbatim multimodal AI transcription (no traditional OCR libraries) with `<!-- page: N -->` anchors, explicit `[Stamp: ...]` / `[ILLEGIBLE]` markers, and zero auto-correction of source typos.
  * `cases/<slug>/cards/<stem>.md` — concise analytical card with structured YAML frontmatter and verbatim quotes verified deterministically by `verify_repo.py` and `ripgrep` (`rg`).
* **Multi-Case Ready, Client-Isolated:** Manage one case or multiple related proceedings (`cases/main/`, `cases/appeal-01/`) with unified cross-case deadline audits—while keeping unrelated clients in separate private repositories.
* **Isolated Subagent Roles:** Separate fact retrieval (`fact-checker`), adversarial Red-Team critique (`opposing-counsel`), and drafting (`drafter`) into clean contexts to prevent AI confirmation bias.
* **Zero Case Binaries in Git:** `.gitignore`, `.githooks/pre-commit`, and `verify_repo.py --check-git` block `inbox/` (at any depth) and all case `.pdf`, image, Office, and audio files from ever entering Git history.

---

## Repository Structure

```text
.                                      # ── CONTROL PLANE (Blueprint, Rules & Tooling) ──
├── README.md                          # Project overview & quick start
├── AGENTS.md                          # Root constitution for any AI agent
├── LICENSE                            # MIT License (code & templates)
├── SECURITY.md                        # Privacy, prompt-injection defense & 5-min checklist
├── requirements.txt                   # Lightweight Python dependencies (pypdf, pyyaml)
├── .gitignore                         # Blocks inbox/ at any depth, case binaries & secrets
├── .agents/
│   ├── skills/
│   │   ├── case-intake/               # Multimodal PDF ingestion & card creation + split_pdf.py
│   │   ├── deadline-audit/            # Multi-case & single-case deadline auditor
│   │   ├── repo-audit/                # Deterministic quote, page-anchor & Git hygiene auditor
│   │   └── sync-decks/                # Multilingual Marp deck sync (en -> ru, he)
│   └── roles/
│       ├── fact-checker.md            # Read-only evidence & page locator
│       ├── opposing-counsel.md        # Adversarial Red-Team reviewer
│       └── drafter.md                 # Fact-grounded document drafter
├── .githooks/
│   └── pre-commit                     # Optional local Git guardrail (blocks leaks + runs verify_repo)
├── .github/
│   └── workflows/
│       ├── ci.yml                     # Automated CI guardrails & unit/security tests
│       └── build-decks.yml            # Automated Marp PDF build & GitHub Releases publishing
├── assets/                            # Public blueprint media (OG cards; template-only)
├── presentations/                     # Marp SSoT decks (en/ru/he), tokens.css, theme.css & .woff2 fonts
├── examples/
│   └── acme-v-doe/                    # Fictional sample case mirroring cases/<slug>/
├── evals/                             # Behavioral LLM trap evals + deterministic grader
├── tests/                             # Automated unit, security & deck-parity tests
│
└── cases/                             # ── DATA PLANE (Live Case Knowledge Bases) ──
    ├── README.md                      # Guide to creating and organizing cases
    ├── _template/                     # Clean skeleton for new cases (ignored by auditors)
    │   ├── CASE_PROFILE.md            # Case passport (court, docket #, parties, Drive root)
    │   ├── registry.csv               # Master document index (case-relative paths)
    │   ├── TIMELINE.md                # Chronological case log
    │   ├── cards/                     # Analytical YAML case cards
    │   ├── sources_md/                # Verbatim .full.md transcriptions
    │   └── drafts/                    # Versioned motions, outlines & responses
    └── <case-slug>/                   # Your isolated case(s), each with local gitignored inbox/
```

---

## Quick Start

### 1. Create Your Private Repository
1. Click **"Use this template"** -> **"Create a new repository"**.
2. Set visibility to **Private** and enable **2FA** on your GitHub and Google accounts.
3. Clone your new private repository locally:
   ```bash
   git clone git@github.com:klimanovsky/<your-private-case-repo>.git
   cd <your-private-case-repo>
   ```
4. **First-5-Minutes Cleanup for Real Cases:** Remove template-only assets, decks, demos, and tests, delete `!assets/**` from `.gitignore`, enable the local Git guardrail, and initialize your first case:
   ```bash
   rm -rf assets presentations examples evals tests .agents/skills/sync-decks .github/workflows/build-decks.yml
   git config core.hooksPath .githooks
   cp -r cases/_template cases/2026-main-claim
   mkdir -p cases/2026-main-claim/inbox
   ```
   See [`SECURITY.md`](SECURITY.md) for the complete private setup checklist.

### 2. Install Lightweight Local Dependencies
No vector databases or heavy OCR stacks are required:

```bash
# Required for batching long PDFs and hashing originals
pip install -r requirements.txt

# Recommended for instant deterministic search across Markdown files
brew install ripgrep      # macOS
# sudo apt install ripgrep  # Ubuntu / Debian

# Optional: only if your AI client needs PNG images instead of direct PDF input
brew install poppler      # provides pdftoppm
```

### 3. Optional Platform Compatibility Symlinks
Most modern agents read `AGENTS.md` and `.agents/skills/` natively. If you use **Claude Code**, add two lightweight symlinks instead of duplicating files:

```bash
ln -s AGENTS.md CLAUDE.md
mkdir -p .claude && ln -s ../.agents/skills .claude/skills
```

### 4. Ingest Your First Document
1. Upload the original PDF to your Google Drive case folder using the naming convention `YYYY-MM-DD_<DOC_ID>_<Short_Title>.pdf` (e.g., `2026-05-14_M42_Decision.pdf`) and copy its Drive link.
2. Drop a temporary local copy into `cases/2026-main-claim/inbox/` (ignored by Git).
3. Prompt your AI agent of choice:
   > *"Run the `case-intake` skill for case `2026-main-claim` on `cases/2026-main-claim/inbox/2026-05-14_M42_Decision.pdf` with `doc_id: M42` and Drive URL `https://drive.google.com/...`."*
4. Review any `[ILLEGIBLE]` flags reported by the agent and transfer all extracted procedural deadlines into your calendar with dual reminders.

### 5. Try the Sample Case & Guardrails
Test the deterministic deadline auditor, repository verifier, and automated test suite immediately against the fictional sample case in `examples/acme-v-doe/`:

```bash
# Audit sample deadlines (or omit --case-dir to audit ALL active cases under cases/*/)
python3 .agents/skills/deadline-audit/scripts/check_deadlines.py \
  --case-dir examples/acme-v-doe --as-of 2026-01-25

# Deterministically verify verbatim quotes, page anchors, [ILLEGIBLE] sync, and indexes
python3 .agents/skills/repo-audit/scripts/verify_repo.py \
  --case-dir examples/acme-v-doe

# Run the full automated unit, security & presentation-parity test suite
python3 -m unittest discover -s tests -v
```

To benchmark how well your chosen AI model (Antigravity, Claude Code, Codex, Gemini CLI, Cursor, or a local LLM) obeys `AGENTS.md` under adversarial traps (typos, printed vs. physical page mismatch, prompt injection in exhibits, Red-Team contradiction detection), see [`evals/README.md`](evals/README.md).

---

## Presentations (Auto-Built PDFs)

Executive presentation decks are maintained in Markdown under `presentations/` (using `en.md` as the Single Source of Truth, decoupled `tokens.css` + `theme.css`, and bundled offline `.woff2` fonts) and automatically compiled to PDF on every release via GitHub Actions:

| Deck | English | Russian | Hebrew (RTL) |
| :--- | :--- | :--- | :--- |
| **Architecture Blueprint** | [architecture-blueprint-en.pdf](https://github.com/klimanovsky/agentic-legal-case-blueprint/releases/latest/download/architecture-blueprint-en.pdf) | [architecture-blueprint-ru.pdf](https://github.com/klimanovsky/agentic-legal-case-blueprint/releases/latest/download/architecture-blueprint-ru.pdf) | [architecture-blueprint-he.pdf](https://github.com/klimanovsky/agentic-legal-case-blueprint/releases/latest/download/architecture-blueprint-he.pdf) |
| **Israel LegalTech Boutique** | [israel-legaltech-boutique-en.pdf](https://github.com/klimanovsky/agentic-legal-case-blueprint/releases/latest/download/israel-legaltech-boutique-en.pdf) | [israel-legaltech-boutique-ru.pdf](https://github.com/klimanovsky/agentic-legal-case-blueprint/releases/latest/download/israel-legaltech-boutique-ru.pdf) | [israel-legaltech-boutique-he.pdf](https://github.com/klimanovsky/agentic-legal-case-blueprint/releases/latest/download/israel-legaltech-boutique-he.pdf) |

Build any deck locally into `dist/` (gitignored):

```bash
mkdir -p dist
npx --yes @marp-team/marp-cli \
  --theme-set presentations/tokens.css \
  --theme-set presentations/theme.css \
  --allow-local-files --pdf \
  presentations/blueprint/en.md \
  -o dist/architecture-blueprint-en.pdf
```

---

## Privacy & Security Baseline

See [`SECURITY.md`](SECURITY.md) for the full operational security checklist. At minimum:

* **AI Provider Selection:** Never process confidential case records through consumer AI tiers that retain data for model training. Use enterprise/business tiers with **Zero Data Retention (ZDR)** agreements, API endpoints with training opted out, or fully local LLMs.
* **Human-in-the-Loop:** Keep AI workflows read-only with respect to external systems. Never grant autonomous agents permission to email counsel, file with courts, or modify original evidence.
* **Deadlines Belong in a Calendar:** Markdown files and Git do not send push alerts. Always mirror statutory and court-ordered deadlines into a dedicated calendar.

---

## Legal & Ethics Disclaimer

* **Not Legal Advice:** This repository and all accompanying blueprints, scripts, prompts, and templates are provided solely for informational and document-organization purposes. Nothing in this repository constitutes legal advice or creates an attorney-client relationship.
* **Mandatory Human Verification:** AI models can misread scans, omit context, or hallucinate legal citations. You (and your legal counsel) bear sole responsibility for verifying every quote, date, calculation, and legal citation directly against original court records before relying on them or submitting them to any court.
* **Privilege & Bar Compliance:** Before using any cloud-based AI tool with confidential legal materials, ensure compliance with applicable attorney-client privilege protections, data protection laws, and local Bar Association ethics rules regarding generative AI.

---

## License

This repository uses a clear dual-licensing model:

* **Code, scripts, skills, roles, tests & templates:** **MIT License** — see [`LICENSE`](LICENSE).
* **Presentations & visual assets (`presentations/`, `assets/`):** **Creative Commons Attribution 4.0 International (CC BY 4.0)** — © 2026 Leonid Klimanovsky — see [`presentations/LICENSE.md`](presentations/LICENSE.md). You may freely share and adapt the decks (including inside law firms) with attribution and a link back to this repository.
* **Bundled fonts (`presentations/fonts/`):** **SIL Open Font License 1.1** — see [`presentations/fonts/OFL.txt`](presentations/fonts/OFL.txt).
