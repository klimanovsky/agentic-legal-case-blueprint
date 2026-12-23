#!/usr/bin/env python3
"""
Deterministically audit procedural deadlines and illegible pages from YAML
frontmatter in analytical case cards (`cases/<slug>/cards/*.md`).

Supports:
  - Multi-case scan across `cases/*/` (default, skips `_template` and hidden dirs)
  - Single-case audit via `--case-dir <path>` (e.g., `examples/acme-v-doe`)
  - Direct cards folder override via `--docs-dir <path>` (legacy compatibility)

Uses PyYAML when installed, with a built-in zero-dependency stdlib fallback
for the standard card schema.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

try:
    import yaml  # type: ignore
except ImportError:
    yaml = None


def _strip_quotes(val: str) -> str:
    val = val.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1]
    return val


def _fallback_parse_frontmatter(fm_text: str) -> dict:
    """Zero-dependency fallback parser for doc_id, illegible_pages, and deadlines."""
    data: dict = {"deadlines": [], "illegible_pages": []}
    lines = fm_text.splitlines()
    section = None
    current_dl = None

    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if not raw.startswith((" ", "\t")):
            if current_dl is not None:
                data["deadlines"].append(current_dl)
                current_dl = None
            section = None

            if ":" in stripped:
                key, _, val = stripped.partition(":")
                key = key.strip()
                val = val.split("#", 1)[0].strip()
                if key == "doc_id":
                    data["doc_id"] = _strip_quotes(val)
                elif key == "deadlines":
                    section = "deadlines"
                elif key == "illegible_pages":
                    if val.startswith("[") and val.endswith("]"):
                        inner = val[1:-1].strip()
                        if inner:
                            data["illegible_pages"] = [
                                _strip_quotes(x) for x in inner.split(",") if x.strip()
                            ]
                    else:
                        section = "illegible_pages"
            continue

        if section == "illegible_pages" and stripped.startswith("-"):
            item = _strip_quotes(stripped[1:].split("#", 1)[0].strip())
            if item:
                data["illegible_pages"].append(int(item) if item.isdigit() else item)
        elif section == "deadlines":
            if stripped.startswith("-"):
                if current_dl is not None:
                    data["deadlines"].append(current_dl)
                current_dl = {}
                rest = stripped[1:].strip()
                if ":" in rest:
                    k, _, v = rest.partition(":")
                    v_clean = _strip_quotes(v.split("#", 1)[0].strip())
                    current_dl[k.strip()] = (
                        v_clean.lower() == "true" if k.strip() == "done" else v_clean
                    )
            elif current_dl is not None and ":" in stripped:
                k, _, v = stripped.partition(":")
                v_clean = _strip_quotes(v.split("#", 1)[0].strip())
                current_dl[k.strip()] = (
                    v_clean.lower() == "true" if k.strip() == "done" else v_clean
                )

    if current_dl is not None:
        data["deadlines"].append(current_dl)

    return data


def extract_frontmatter(md_path: Path) -> dict:
    text = md_path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}
    fm_text = parts[1]
    if yaml is not None:
        data = yaml.safe_load(fm_text)
        return data if isinstance(data, dict) else {}
    return _fallback_parse_frontmatter(fm_text)


def resolve_cards_dir(case_dir: Path) -> Path | None:
    cards = case_dir / "cards"
    if cards.is_dir():
        return cards
    legacy_docs = case_dir / "docs"
    if legacy_docs.is_dir():
        return legacy_docs
    return None


def discover_case_dirs(cases_root: Path) -> list[Path]:
    if not cases_root.is_dir():
        return []
    result = []
    for entry in sorted(cases_root.iterdir()):
        if not entry.is_dir():
            continue
        if entry.name.startswith((".", "_")):
            continue
        if resolve_cards_dir(entry) is not None:
            result.append(entry)
    return result


def collect_deadlines(
    targets: list[tuple[str, Path]],
    ref_date: dt.date,
    include_done: bool,
) -> tuple[list[dict], list[tuple[str, str, str, list]]]:
    rows = []
    illegible_warnings = []

    for case_slug, cards_dir in targets:
        for md_file in sorted(cards_dir.glob("*.md")):
            meta = extract_frontmatter(md_file)
            if not meta:
                continue

            doc_id = str(meta.get("doc_id") or md_file.stem)
            illegible = meta.get("illegible_pages") or []
            if illegible:
                illegible_warnings.append((case_slug, doc_id, md_file.name, illegible))

            for item in meta.get("deadlines") or []:
                if not isinstance(item, dict):
                    continue
                done = bool(item.get("done", False))
                if done and not include_done:
                    continue

                raw_date = str(item.get("date") or "")
                try:
                    due = dt.date.fromisoformat(raw_date)
                    delta = (due - ref_date).days
                    if done:
                        status = "DONE"
                    elif delta < 0:
                        status = f"OVERDUE ({abs(delta)}d)"
                    elif delta == 0:
                        status = "DUE TODAY"
                    elif delta <= 7:
                        status = f"DUE SOON ({delta}d)"
                    else:
                        status = f"OPEN ({delta}d)"
                except ValueError:
                    status = "INVALID DATE"

                rows.append(
                    {
                        "case": case_slug,
                        "date": raw_date,
                        "status": status,
                        "doc_id": doc_id,
                        "owner": str(item.get("owner") or ""),
                        "action": str(item.get("action") or ""),
                        "card": md_file.name,
                    }
                )

    rows.sort(key=lambda r: (r["date"], r["case"], r["doc_id"]))
    return rows, illegible_warnings


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit open/overdue procedural deadlines across YAML case cards."
    )
    parser.add_argument(
        "--cases-root",
        type=Path,
        default=Path("cases"),
        help="Root folder containing case subdirectories (default: cases)",
    )
    parser.add_argument(
        "--case-dir",
        type=Path,
        default=None,
        help="Audit a single case directory (e.g., cases/main or examples/acme-v-doe)",
    )
    parser.add_argument(
        "--docs-dir",
        type=Path,
        default=None,
        help="Direct path to a cards/docs directory (legacy override)",
    )
    parser.add_argument(
        "--include-done", action="store_true", help="Include completed deadlines"
    )
    parser.add_argument(
        "--as-of",
        type=str,
        default=dt.date.today().isoformat(),
        help="Reference date (YYYY-MM-DD, default: today)",
    )
    args = parser.parse_args()

    try:
        ref_date = dt.date.fromisoformat(args.as_of)
    except ValueError:
        print(f"Invalid --as-of date: {args.as_of}", file=sys.stderr)
        sys.exit(1)

    targets: list[tuple[str, Path]] = []
    show_case_col = True

    if args.docs_dir is not None:
        if not args.docs_dir.is_dir():
            print(f"Directory not found: {args.docs_dir}", file=sys.stderr)
            sys.exit(1)
        targets.append((args.docs_dir.parent.name or args.docs_dir.name, args.docs_dir))
        show_case_col = False
    elif args.case_dir is not None:
        if not args.case_dir.is_dir():
            print(f"Case directory not found: {args.case_dir}", file=sys.stderr)
            sys.exit(1)
        cards_dir = resolve_cards_dir(args.case_dir)
        if cards_dir is None:
            print(
                f"No cards/ (or legacy docs/) directory found inside: {args.case_dir}",
                file=sys.stderr,
            )
            sys.exit(1)
        targets.append((args.case_dir.name, cards_dir))
    else:
        case_dirs = discover_case_dirs(args.cases_root)
        if not case_dirs:
            print(f"# Procedural Deadline Audit (as of {ref_date.isoformat()})\n")
            print(
                f"No active cases found under `{args.cases_root}` "
                f"(copy `{args.cases_root}/_template` to `{args.cases_root}/<case-slug>` to start)."
            )
            return
        for cdir in case_dirs:
            cards_dir = resolve_cards_dir(cdir)
            if cards_dir is not None:
                targets.append((cdir.name, cards_dir))

    rows, illegible_warnings = collect_deadlines(targets, ref_date, args.include_done)

    print(f"# Procedural Deadline Audit (as of {ref_date.isoformat()})\n")
    if not rows:
        print("No matching deadlines found.")
    elif show_case_col:
        print("| Case | Deadline | Status | Doc ID | Owner | Action | Card |")
        print("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")
        for r in rows:
            print(
                f"| `{r['case']}` | {r['date']} | **{r['status']}** | {r['doc_id']} | "
                f"{r['owner']} | {r['action']} | `{r['card']}` |"
            )
    else:
        print("| Deadline | Status | Doc ID | Owner | Action | Card |")
        print("| :--- | :--- | :--- | :--- | :--- | :--- |")
        for r in rows:
            print(
                f"| {r['date']} | **{r['status']}** | {r['doc_id']} | "
                f"{r['owner']} | {r['action']} | `{r['card']}` |"
            )

    if illegible_warnings:
        print("\n## Manual Verification Flags (`[ILLEGIBLE]` pages)\n")
        for case_slug, doc_id, fname, pages in illegible_warnings:
            prefix = f"[`{case_slug}`] " if show_case_col else ""
            print(f"- {prefix}**{doc_id}** (`{fname}`): verify original PDF pages `{pages}`")


if __name__ == "__main__":
    main()
