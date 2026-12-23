---
name: repo-audit
description: >
  Deterministically verify repository integrity across all active cases in
  `cases/*/` (or a single `--case-dir`) and tracked Git files: checks page
  citations and quotes in cards, drafts, and facts.yaml, sequential page
  numbering, results of the comparison with the PDF,
  [ILLEGIBLE] synchronization, YAML schemas, cross-index consistency, and
  zero-binary Git hygiene. Also rebuilds `registry.csv` and `TIMELINE.md`.
---

# Skill: Deterministic Repository Integrity Audit (`repo-audit`)

## Execution
Run the deterministic Python validator after every `case-intake`, card or draft update, or before finishing a task:

```bash
# Audit ALL active cases under cases/*/ plus tracked Git hygiene
python3 .agents/skills/repo-audit/scripts/verify_repo.py --check-git

# Audit a single case directory
python3 .agents/skills/repo-audit/scripts/verify_repo.py --case-dir cases/<case-slug> --check-git
```

### Useful Flags
- `--case-dir <path>` — verify one portable case directory (e.g., `examples/acme-v-doe`).
- `--cases-root <path>` — root folder containing isolated cases (default: `cases`; skips `_template`).
- `--check-git` — verify `git ls-files` contains zero binaries, `inbox/` files at any depth, or secrets (zero exceptions).

### Validating the Sample Case
```bash
python3 .agents/skills/repo-audit/scripts/verify_repo.py --case-dir examples/acme-v-doe
```

## Citations and Quotes
The script checks `cards/*.md`, `facts.yaml`, `events.yaml`, and every Markdown file under `drafts/`.

- **Citation format:** `(M42, p. 3)`, `(M42, pp. 3-4)`, `(<case-slug>: M42, p. 3)`. Put several in one pair of parentheses with `;`, e.g. `(M42, p. 3; E07, p. 1)`. A citation in any other wording is an error.
- **Every citation** must lead to an existing document and physical page. A document with a transcription but no card can be cited.
- **Quoted text** (`"..."`, `“...”`, `«...»`, `״...״`, or a `>` block followed by `— (M42, p. 3)`) must be on the cited page word for word. In drafts, mark an omission with `...`. Do not change words or letters inside the quote.
- **Translations:** start the paragraph or block with `Working Translation:`. The script checks its page, not its wording.

**What the script cannot check:**
- whether a paraphrase is faithful to the document: use the `fact-checker` role and a human;
- whether the transcription matches the original PDF: it only reads the results of `cross_check.py` (see `case-intake`);
- text in single quotation marks.

## Generated Indexes
`registry.csv` and `TIMELINE.md` are built from the cards and `events.yaml`. The validator reports any difference as an error. Rebuild them instead of editing:

```bash
python3 .agents/skills/repo-audit/scripts/build_index.py --case-dir cases/<case-slug>
```

## Comparison with the PDF
- **Error:** the text of a page changed after it was compared with the PDF. Run `cross_check.py` again.
- **Warning:** a transcription was never compared, a page is still `unverified`, or a draft cites a page that is `unverified` or `read-twice` (a scan that only the AI has read).

## Output Handling
- Exit code `0`: all deterministic checks passed. Report the counts and repeat every warning: a warning marks text the script could not check or a page to check by hand.
- Exit code `1`: one or more hard guardrail violations were found. Fix every reported error before committing or presenting final work to the user.
