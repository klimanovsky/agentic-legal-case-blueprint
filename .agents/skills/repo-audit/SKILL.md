---
name: repo-audit
description: >
  Deterministically verify repository integrity across docs/, sources_md/,
  registry.csv, TIMELINE.md, and tracked Git files: checks verbatim quotes
  against exact physical page anchors, sequential page numbering, [ILLEGIBLE]
  synchronization, YAML schemas, cross-index consistency, and zero-binary Git
  hygiene. Zero LLM guesswork.
---

# Skill: Deterministic Repository Integrity Audit (`repo-audit`)

## Execution
Run the deterministic Python validator after every `case-intake`, card update, or before finishing a task:

```bash
python3 .agents/skills/repo-audit/scripts/verify_repo.py --check-git
```

### Useful Flags
- `--docs-dir <path>` — analytical cards directory (default: `docs`).
- `--sources-dir <path>` — verbatim `.full.md` directory (default: `sources_md`).
- `--registry <path>` — registry CSV file (default: `registry.csv`).
- `--timeline <path>` — timeline Markdown file (default: `TIMELINE.md`).
- `--check-git` — verify `git ls-files` contains zero case binaries, `inbox/` files, or secrets.
- `--allow-template-assets` — permit `assets/**` and public blueprint PDFs (for the public template repository only; omit for real legal cases).

### Validating the Sample Case
```bash
python3 .agents/skills/repo-audit/scripts/verify_repo.py \
  --docs-dir examples/docs \
  --sources-dir examples/sources_md \
  --registry examples/registry.csv \
  --timeline examples/TIMELINE.md
```

## Output Handling
- Exit code `0`: all deterministic checks passed. Report the verified counts and any warnings.
- Exit code `1`: one or more hard guardrail violations were found. Fix every reported error before committing or presenting final work to the user.
