---
name: case-facts
description: >
  Record statements in dispute in a case's `facts.yaml` (who said what, on which
  page, what supports it, what it contradicts) and list the contradictions with
  page citations. Use when a new document conflicts with an earlier one, when
  the user asks what the opponent has contradicted, or before drafting.
---

# Skill: Statements and Contradictions (`case-facts`)

## What to Record
Add a statement only if it is disputed, contradicts another document, or the case depends on it. This is not a list of every fact: cards already hold those.

```yaml
facts:
  - id: "F02"
    claim: "The order gave 60 days to produce the invoices"
    by: opponent               # court | self | opponent | expert | third_party
    source: "(L02, p. 1)"      # where it was said
    supported_by: []           # citations, e.g. ["(E07, p. 2)"]
    contradicts: ["F01", "(M42, p. 3)"]   # fact ids or citations
    status: disputed           # open | disputed | admitted | decided
    note: ""
```

## Rules
1. **Read both pages** in `sources_md/` before recording a contradiction. Two statements about different periods, amounts, or documents may not conflict.
2. **Keep the claim neutral** and close to the source. Quoted words must match the cited page exactly.
3. **Include the user's own contradictions** (`by: self`). The opponent will look for them.
4. **Do not judge** who is right. Set `admitted` or `decided` only if a document says so, and cite it in `supported_by`.
5. If you are not sure that two statements conflict, say so in `note` and ask the user.

## List the Contradictions
```bash
# The opponent's contradictions
python3 .agents/skills/case-facts/scripts/list_contradictions.py --case-dir cases/<case-slug>

# Everyone's
python3 .agents/skills/case-facts/scripts/list_contradictions.py --case-dir cases/<case-slug> --by all
```
The script lists only what is recorded in `facts.yaml`. It does not search the documents for new contradictions.

## Finish
Run `repo-audit`. It checks that every citation leads to an existing page and that every quoted phrase is on it.
