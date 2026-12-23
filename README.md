# Agentic Legal Case Blueprint

A **platform-agnostic, vendor-free architecture** for organizing court filings, judicial orders, evidence, deadlines, and case strategy using **Google Drive + Private GitHub + Markdown + Open Agent Skills (`AGENTS.md` / `SKILL.md`)**.

> [!CAUTION]
> **DO NOT FORK THIS REPOSITORY FOR REAL CASES.**
> On GitHub, forks of public repositories **cannot be made private**. Pushing confidential legal records to a public fork will expose sensitive data.
> Always click **"Use this template" -> "Create a new repository"** and set visibility to **Private**.

---

## Why This Architecture?

Most legal workflows either lock your files into expensive proprietary silos or scatter PDFs, emails, and notes across unindexed folders. This blueprint separates **immutable originals**, **searchable structured text**, and **AI execution** into three decoupled layers:

1. **Google Drive (Binary Vault):** Stores immutable original PDFs, stamped scans, photos, and audio. Easy mobile access and one-click sharing with counsel.
2. **Private GitHub (Canonical Text Core):** Stores lightweight Markdown only—verbatim transcriptions with physical page anchors, structured YAML case cards, a flat `registry.csv`, a master `TIMELINE.md`, and version-controlled drafts (`git diff`).
3. **Platform-Agnostic Agent Layer (`AGENTS.md` + `.agents/`):** Encodes repeatable procedures as open-standard Agent Skills (`SKILL.md`) and bias-resistant subagent roles (`fact-checker`, `opposing-counsel`, `drafter`). Switch freely between Google Antigravity, Claude Code, OpenAI Codex, Gemini CLI, Cursor, or local LLMs without migrating your data.

---

## System Architecture

```mermaid
flowchart TD
    subgraph L1["Layer 1: Binary Vault (Google Drive)"]
        PDF["Original PDFs, Stamped Scans & Audio<br/>Unified ID: YYYY-MM-DD_DOCID_Title.pdf"]
    end

    subgraph L2["Layer 2: Canonical Text Core (Private Git Repo)"]
        FULL["sources_md/*.full.md<br/>Verbatim AI transcription + SHA-256<br/>Physical page anchors: page N"]
        CARDS["docs/*.md<br/>YAML metadata, summary, deadlines,<br/>verified verbatim quotes"]
        INDEX["registry.csv & TIMELINE.md<br/>Flat index & chronology"]
        DRAFTS["drafts/*.md<br/>Version-controlled filings & notes"]
    end

    subgraph L3["Layer 3: Platform-Agnostic Agent Layer"]
        RULES["AGENTS.md<br/>Zero-hallucination & citation rules"]
        SKILLS[".agents/skills/<br/>case-intake, deadline-audit"]
        ROLES[".agents/roles/<br/>fact-checker | opposing-counsel | drafter"]
        ENGINE["Any AI Engine<br/>Antigravity / Claude Code / Codex / Gemini CLI / Cursor / Local LLM"]
    end

    PDF -->|"1. Local inbox/ + split_pdf.py (4-page batches)"| FULL
    FULL -->|"2. Extract & verify quotes via rg"| CARDS
    CARDS -->|"3. Deterministic updates"| INDEX
    FULL & CARDS -->|"4. Read-only lookup (rg)"| ROLES
    RULES & SKILLS & ROLES --> ENGINE
    ENGINE -->|"5. Verified drafts & Red-Team review"| DRAFTS
```

---

## Core Design Principles

* **1 PDF = 2 Markdown Files:**
  * `sources_md/<stem>.full.md` — immutable, verbatim multimodal AI transcription (no traditional OCR libraries) with `<!-- page: N -->` anchors, explicit `[Stamp: ...]` / `[ILLEGIBLE]` markers, and zero auto-correction of source typos.
  * `docs/<stem>.md` — concise analytical card with structured YAML frontmatter and verbatim quotes verified via `ripgrep` (`rg`).
* **Deterministic Search First:** For tens or hundreds of case documents, `rg` + structured YAML + `registry.csv` outperforms naive vector RAG—it never misses exact motion numbers, dates, names, or statute references.
* **Isolated Subagent Roles:** Separate fact retrieval (`fact-checker`), adversarial Red-Team critique (`opposing-counsel`), and drafting (`drafter`) into clean contexts to prevent AI confirmation bias.
* **Zero Case Binaries in Git:** `.gitignore` strictly blocks `inbox/`, `*.pdf`, `*.png`, and audio files from ever entering Git history.

---

## Repository Structure

```text
.
├── README.md                          # Project overview & quick start
├── AGENTS.md                          # Root constitution for any AI agent
├── LICENSE                            # MIT License
├── SECURITY.md                        # Privacy & AI safety baseline
├── requirements.txt                   # Lightweight Python dependencies
├── .gitignore                         # Blocks inbox/, case PDFs, images, secrets
├── .agents/
│   ├── skills/
│   │   ├── case-intake/
│   │   │   ├── SKILL.md               # Multimodal PDF ingestion & card creation
│   │   │   ├── scripts/split_pdf.py   # 4-page batch splitter + SHA-256
│   │   │   └── assets/card-template.md
│   │   ├── deadline-audit/
│   │   │   ├── SKILL.md               # Deterministic deadline auditor
│   │   │   └── scripts/check_deadlines.py
│   │   ├── repo-audit/
│   │   │   ├── SKILL.md               # Deterministic repo & quote integrity guardrail
│   │   │   └── scripts/verify_repo.py
│   │   └── sync-decks/
│   │       └── SKILL.md               # Multilingual Marp deck sync (en -> ru, he)
│   └── roles/
│       ├── fact-checker.md            # Read-only evidence & page locator
│       ├── opposing-counsel.md        # Adversarial Red-Team reviewer
│       └── drafter.md                 # Fact-grounded document drafter
├── .githooks/
│   └── pre-commit                     # Optional local Git guardrail (blocks leaks + verifies repo)
├── .github/
│   └── workflows/
│       ├── ci.yml                     # Automated CI guardrails & unit/security tests
│       └── build-decks.yml            # Automated Marp PDF build & GitHub Releases publishing
├── presentations/                     # Marp SSoT decks (en/ru/he), tokens.css, theme.css & bundled .woff2 fonts
├── docs/                              # Analytical YAML case cards
├── sources_md/                        # Verbatim .full.md transcriptions (generated)
├── drafts/                            # Versioned motions, outlines & responses
├── assets/                            # Public blueprint media (OG cards, slides, styles)
├── examples/                          # Fictional sample case (Acme Corp. v. Doe)
├── evals/                             # Behavioral LLM trap evals + deterministic grader
├── tests/                             # Automated unit & security regression tests
├── registry.csv                       # Master document index with Drive links
└── TIMELINE.md                        # Chronological case log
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
4. **First-5-Minutes Cleanup for Real Cases:** Remove `examples/`, `assets/`, and `evals/`, remove the `!assets/**` rule from `.gitignore`, and enable the local Git pre-commit guardrail:
   ```bash
   git config core.hooksPath .githooks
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
2. Drop a temporary local copy into `inbox/` (ignored by Git).
3. Prompt your AI agent of choice:
   > *"Run the `case-intake` skill on `inbox/2026-05-14_M42_Decision.pdf` with `doc_id: M42` and Drive URL `https://drive.google.com/...`."*
4. Review any `[ILLEGIBLE]` flags reported by the agent and transfer all extracted procedural deadlines into your calendar with dual reminders.

### 5. Try the Sample Case & Guardrails
Test the deterministic deadline auditor, repository verifier, and automated test suite immediately against the fictional sample case in `examples/`:

```bash
# Audit sample deadlines
python3 .agents/skills/deadline-audit/scripts/check_deadlines.py --docs-dir examples/docs --as-of 2026-01-25

# Deterministically verify verbatim quotes, page anchors, [ILLEGIBLE] sync, and indexes
python3 .agents/skills/repo-audit/scripts/verify_repo.py \
  --docs-dir examples/docs --sources-dir examples/sources_md \
  --registry examples/registry.csv --timeline examples/TIMELINE.md

# Run the full automated unit & security regression test suite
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
