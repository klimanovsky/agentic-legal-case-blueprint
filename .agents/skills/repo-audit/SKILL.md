---
name: repo-audit
description: >
  Deterministically verify repository integrity across all active cases in
  `cases/*/` (or a single `--case-dir`) and tracked Git files: checks verbatim
  quotes against exact physical page anchors, sequential page numbering,
  [ILLEGIBLE] synchronization, YAML schemas, cross-index consistency, and
  zero-binary Git hygiene. Zero LLM guesswork.
---

# Skill: Deterministic Repository Integrity Audit (`repo-audit`)

## Execution
Run the deterministic Python validator after every `case-intake`, card update, or before finishing a task:

```bash
# Audit ALL active cases under cases/*/ plus tracked Git hygiene
python3 .agents/skills/repo-audit/scripts/verify_repo.py --check-git

# Audit a single case directory
python3 .agents/skills/repo-audit/scripts/verify_repo.py --case-dir cases/<case-slug> --check-git
```

### Useful Flags
- `--case-dir <path>` — verify one portable case directory (e.g., `examples/acme-v-doe`).
- `--cases-root <path>` — root folder containing isolated cases (default: `cases`; skips `_template`).
- `--check-git` — verify `git ls-files` contains zero case binaries, `inbox/` files at any depth, or secrets.
- `--allow-template-assets` — permit `assets/**` when running `--check-git` (template repository only; omit for real legal cases).

### Validating the Sample Case
```bash
python3 .agents/skills/repo-audit/scripts/verify_repo.py --case-dir examples/acme-v-doe
```

## Output Handling
- Exit code `0`: all deterministic checks passed. Report the verified counts and any warnings.
- Exit code `1`: one or more hard guardrail violations were found. Fix every reported error before committing or presenting final work to the user.
