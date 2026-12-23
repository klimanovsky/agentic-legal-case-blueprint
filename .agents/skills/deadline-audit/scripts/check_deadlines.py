#!/usr/bin/env python3
"""
Deterministically audit procedural deadlines and illegible pages from YAML
frontmatter in analytical case cards (`docs/*.md`).

Uses PyYAML when installed, with a built-in zero-dependency stdlib fallback
for the standard card schema.
"""

import argparse
import datetime as dt
import re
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

        # Top-level key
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


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit open/overdue procedural deadlines across YAML case cards."
    )
    parser.add_argument(
        "--docs-dir", type=Path, default=Path("docs"), help="Directory with .md cards"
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

    if not args.docs_dir.is_dir():
        print(f"Directory not found: {args.docs_dir}", file=sys.stderr)
        sys.exit(1)

    rows = []
    illegible_warnings = []

    for md_file in sorted(args.docs_dir.glob("*.md")):
        meta = extract_frontmatter(md_file)
        if not meta:
            continue

        doc_id = str(meta.get("doc_id") or md_file.stem)
        illegible = meta.get("illegible_pages") or []
        if illegible:
            illegible_warnings.append((doc_id, md_file.name, illegible))

        for item in meta.get("deadlines") or []:
            if not isinstance(item, dict):
                continue
            done = bool(item.get("done", False))
            if done and not args.include_done:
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
                    "date": raw_date,
                    "status": status,
                    "doc_id": doc_id,
                    "owner": str(item.get("owner") or ""),
                    "action": str(item.get("action") or ""),
                    "card": md_file.name,
                }
            )

    rows.sort(key=lambda r: r["date"])

    print(f"# Procedural Deadline Audit (as of {ref_date.isoformat()})\n")
    if not rows:
        print("No matching deadlines found.")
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
        for doc_id, fname, pages in illegible_warnings:
            print(f"- **{doc_id}** (`{fname}`): verify original PDF pages `{pages}`")


if __name__ == "__main__":
    main()
