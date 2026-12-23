# Fictional Sample Case (`examples/acme-v-doe/`)

`examples/acme-v-doe/` mirrors the exact portable directory layout of `cases/<case-slug>/` using a 100% fictional commercial discovery order (`M01`):

* `CASE_PROFILE.md` — Case passport (docket number, court, parties, Google Drive root).
* `sources_md/2026-01-15_M01_Sample_Discovery_Order.full.md` — Verbatim transcription with physical page anchors (`<!-- page: N -->`), `[Stamp: ...]`, `[Seal: ...]`, `[ILLEGIBLE]` marker, and a preserved original typo (`tweny` instead of `twenty`).
* `cards/2026-01-15_M01_Sample_Discovery_Order.md` — Analytical YAML card with verified quotes and structured `deadlines`.
* `registry.csv` & `TIMELINE.md` — Synchronized flat index and chronological log (using case-relative paths).

Run both deterministic auditors directly against this sample case:

```bash
python3 .agents/skills/deadline-audit/scripts/check_deadlines.py \
  --case-dir examples/acme-v-doe --as-of 2026-01-25

python3 .agents/skills/repo-audit/scripts/verify_repo.py \
  --case-dir examples/acme-v-doe
```
