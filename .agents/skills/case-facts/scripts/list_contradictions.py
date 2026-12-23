#!/usr/bin/env python3
"""
List contradictions recorded in `facts.yaml`, with the page of each side.

By default shows statements made by the opponent. The script lists what is recorded;
it does not look for new contradictions.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "repo-audit/scripts"))
import verify_repo as vr  # noqa: E402


def cell(value: object) -> str:
    return " ".join(str(value or "").split()).replace("|", "\\|")


def contradictions(facts: list[dict], party: str) -> list[tuple[dict, str, str]]:
    """(statement by `party`, contradicting text, its citation). A link counts both ways."""
    by_id = {str(f.get("id")): f for f in facts}
    pairs: list[tuple[str, str]] = []
    for f in facts:
        for ref in vr._as_list(f.get("contradicts")):
            pairs.append((str(f.get("id")), ref))
            if ref in by_id:
                pairs.append((ref, str(f.get("id"))))
    found = []
    for fid, ref in dict.fromkeys(pairs):
        fact = by_id[fid]
        if party != "all" and fact.get("by") != party:
            continue
        other = by_id.get(ref)
        if other is None:
            found.append((fact, "Document", ref))
        else:
            text = f"{ref} ({other.get('by')}): {other.get('claim')}"
            found.append((fact, text, str(other.get("source"))))
    order = {fid: i for i, fid in enumerate(by_id)}
    return sorted(found, key=lambda item: order[str(item[0].get("id"))])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--case-dir", type=Path, required=True)
    parser.add_argument(
        "--by", default="opponent", choices=sorted(vr.ALLOWED_PARTIES) + ["all"],
        help="Whose statements to list (default: opponent)",
    )
    args = parser.parse_args()
    path = args.case_dir / "facts.yaml"
    if not path.is_file():
        print(f"Not found: {path}", file=sys.stderr)
        return 1

    # A wrong page would make the list useless, so check the register first.
    errors: list[str] = []
    pages = vr.load_source_pages(args.case_dir / "sources_md")
    facts = vr.verify_facts(path, vr.CitationChecker(args.case_dir, pages, errors, []), "", errors)
    if errors:
        print("Fix facts.yaml first:\n" + "\n".join(f"- {e}" for e in errors), file=sys.stderr)
        return 1

    found = contradictions(facts, args.by)
    if not found:
        print("No contradictions recorded.")
        return 0
    print("| ID | Statement | Source | Contradicted by | Source | Status |")
    print("| :--- | :--- | :--- | :--- | :--- | :--- |")
    for fact, text, source in found:
        row = (fact["id"], fact["claim"], fact["source"], text, source, fact["status"])
        print("| " + " | ".join(cell(v) for v in row) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
