# Fictional Sample Case (`Acme Corp. v. Doe Consulting LLC`)

This directory demonstrates the **1 PDF = 2 Markdown Files** pattern using a 100% fictional commercial discovery order (`M01`).

* `sources_md/2026-01-15_M01_Sample_Discovery_Order.full.md` — Verbatim transcription with physical page anchors (`<!-- page: N -->`), `[Stamp: ...]`, `[Seal: ...]`, `[ILLEGIBLE]` marker, and a preserved original typo (`tweny` instead of `twenty`).
* `docs/2026-01-15_M01_Sample_Discovery_Order.md` — Analytical YAML card with verified quotes and structured `deadlines`.
* `registry.csv` & `TIMELINE.md` — Synchronized flat index and chronological log.

Run the deterministic deadline auditor against this sample:

```bash
python3 .agents/skills/deadline-audit/scripts/check_deadlines.py --docs-dir examples/docs --as-of 2026-01-25
```
