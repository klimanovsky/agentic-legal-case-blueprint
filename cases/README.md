# Case Knowledge Bases (`cases/`)

All live case data lives inside isolated case directories under `cases/<case-slug>/`, cleanly separated from repository tooling, agent skills, tests, and blueprint assets.

## Starting a New Case

Copy the clean skeleton from `_template/` to a descriptive lowercase slug (e.g., `main`, `2026-civil-claim`, `appeal-01`):

```bash
cp -r cases/_template cases/2026-main-claim
mkdir -p cases/2026-main-claim/inbox
```

Then fill in `cases/2026-main-claim/CASE_PROFILE.md` with the case number, court, parties, counsel contacts, and root Google Drive folder link.

## Directory Layout per Case

```text
cases/<case-slug>/
├── CASE_PROFILE.md   # Case passport (Court, Case #, Parties, Google Drive root, deadline rules)
├── registry.csv      # Flat machine-readable document index
├── TIMELINE.md       # Chronological case log
├── inbox/            # Temporary local staging for raw PDFs & batches (gitignored!)
├── cards/            # Analytical YAML case cards (`<stem>.md`)
├── sources_md/       # Immutable verbatim transcriptions (`<stem>.full.md`)
└── drafts/           # Version-controlled motions, outlines & working memos
```

> [!IMPORTANT]
> **Multi-case scope:** Hosting multiple `cases/<slug>/` directories inside a single private repository is designed for **related proceedings belonging to the same client/owner** (e.g., primary claim, counterclaim, appeal, enforcement). For unrelated clients with distinct privilege and access boundaries, create **one separate private repository per client** from this template.
