# Fictional Sample Case (`examples/acme-v-doe/`)

`examples/acme-v-doe/` mirrors the exact portable directory layout of `cases/<case-slug>/` using two fictional documents: a discovery order (`M01`) and the opponent's letter that misstates it (`L02`):

* `CASE_PROFILE.md` — Case profile (docket number, court, parties, Google Drive root).
* `sources_md/2026-01-15_M01_Sample_Discovery_Order.full.md` — Verbatim transcription with physical page anchors (`<!-- page: N -->`), `[Stamp: ...]`, `[Seal: ...]`, `[ILLEGIBLE]` marker, and a preserved original typo (`tweny` instead of `twenty`).
* `cards/2026-01-15_M01_Sample_Discovery_Order.md` — Analytical YAML card with page citations and quotes checked against the transcription.
* `sources_md/` and `cards/` for `L02` — The letter claims a longer period than the order gives.
* `facts.yaml` — Records both statements and the contradiction between them.
* `events.yaml` — An event without a document.
* `registry.csv` & `TIMELINE.md` — Generated from the cards and `events.yaml` by `build_index.py`.

Run the deterministic auditor directly against this sample case:

```bash
python3 .agents/skills/repo-audit/scripts/verify_repo.py \
  --case-dir examples/acme-v-doe
```

It passes with warnings that no PDF comparison was done: the sample documents are fictional and have no PDF.

List the opponent's contradictions:

```bash
python3 .agents/skills/case-facts/scripts/list_contradictions.py \
  --case-dir examples/acme-v-doe
```
