#!/usr/bin/env python3
"""
Generate `registry.csv` and `TIMELINE.md` from the cards, the transcriptions and `events.yaml`.

Never edit the two generated files by hand: change the card or `events.yaml` and run this script.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_repo as vr  # noqa: E402


def build_case(case_dir: Path, check: bool = False) -> list[str]:
    """Write the two files, or with `check` only compare. Returns names that were out of date."""
    rows = vr.collect_index_rows(case_dir, vr.resolve_cards_dir(case_dir), case_dir / "sources_md")
    events = vr.load_records(case_dir / "events.yaml", "events")
    changed: list[str] = []
    for name, content in (
        ("registry.csv", vr.render_registry(rows)),
        ("TIMELINE.md", vr.render_timeline(rows, events)),
    ):
        path = case_dir / name
        if path.is_file() and path.read_text(encoding="utf-8") == content:
            continue
        changed.append(name)
        if not check:
            path.write_text(content, encoding="utf-8", newline="\n")
    return changed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--case-dir", type=Path, help="One case (default: all under --cases-root)")
    parser.add_argument("--cases-root", type=Path, default=Path("cases"))
    parser.add_argument("--check", action="store_true", help="Compare only, change nothing")
    args = parser.parse_args()

    if args.case_dir and not args.case_dir.is_dir():
        print(f"Case directory not found: {args.case_dir}", file=sys.stderr)
        return 1
    cases = [args.case_dir] if args.case_dir else vr.discover_case_dirs(args.cases_root)
    failed = False
    for case_dir in cases:
        try:
            changed = build_case(case_dir, args.check)
        except ValueError as exc:
            print(f"{case_dir}/events.yaml: {exc}", file=sys.stderr)
            failed = True
            continue
        if args.check and changed:
            failed = True
        state = "out of date" if args.check else "updated"
        print(f"{case_dir}: " + (f"{state}: {', '.join(changed)}" if changed else "up to date"))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
