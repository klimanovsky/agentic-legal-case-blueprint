#!/usr/bin/env python3
"""
Compare a transcription (`<stem>.full.md`) with a second, independent reading of the PDF.

The second reading is the text stored in the PDF. A scan has none, so an agent that has not
seen the transcription reads the page again and passes its text with `--second-reading`. No OCR
program is used. Only numbers are compared: dates, amounts, case numbers. A page with much less
text than the second reading is also reported, because a passage may have been skipped.

Results go to `<stem>.check.json` next to the transcription, with one status per page:
  unverified      a difference was found, or there was nothing to compare
  cross-checked   all numbers agree with the text stored in the PDF
  read-twice      a scan: two separate AI readings agree. Weaker, because the AI can make the
                  same mistake twice, so `verify_repo.py` warns when a draft cites such a page
  human-verified  a person compared the page with the PDF (`--confirm`)

`verify_repo.py` reports a page whose text changes after its check.

Not detected: wrong words, numbers written as words, and two numbers swapped within one page.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "repo-audit/scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_repo as vr  # noqa: E402
from split_pdf import sha256_file  # noqa: E402

NUMBER_RE = re.compile(r"\d+(?:[.,:/\-\u2010-\u2015]\d+)*")
WORD_RE = re.compile(r"[^\W\d_]{2,}")
MIN_SHARE_OF_WORDS = 0.6
MAX_SHARE_UNCONFIRMED = 0.5
TOO_POOR = "second reading is too poor to compare"


def numbers(text: str) -> Counter:
    """Numbers as groups of digits, so that 3.2.2025 equals 3/2/2025 but not 3.2.2026."""
    text = vr.BIDI_MARKS_RE.sub("", text)
    return Counter("-".join(re.findall(r"\d+", m[0])) for m in NUMBER_RE.finditer(text))


def shown_numbers(text: str) -> dict[str, str]:
    """Key used for comparison -> the number as written."""
    text = vr.BIDI_MARKS_RE.sub("", text)
    return {next(iter(numbers(m[0]))): m[0] for m in NUMBER_RE.finditer(text)}


def words(text: str) -> int:
    return len(WORD_RE.findall(text))


def transcription_text(page_text: str) -> str:
    return "\n".join(
        ln for ln in page_text.splitlines() if not re.match(r"^\s*######\s*\[[^\]]*\|\s*p\.", ln)
    )


def text_layer_of(pdf_page) -> str:
    """The fuller of pypdf's two extractions: the plain one can drop the text that follows
    a number in a right-to-left line."""
    readings = []
    for mode in ("plain", "layout"):
        try:
            readings.append(pdf_page.extract_text(extraction_mode=mode) or "")
        except Exception:  # pypdf raises many types on malformed pages
            readings.append("")
    return max(readings, key=words)


def compare_page(transcribed: str, reading: str) -> list[str]:
    """Differences between the transcription and a second reading of the page."""
    ours, theirs = numbers(transcribed), numbers(reading)
    unconfirmed, missed = ours - theirs, theirs - ours

    differences: list[str] = []
    if sum(unconfirmed.values()) > MAX_SHARE_UNCONFIRMED * sum(ours.values()) and (
        sum(ours.values()) >= 4
    ):
        differences.append(
            f"{TOO_POOR}: it confirms "
            f"{sum((ours - unconfirmed).values())} of {sum(ours.values())} numbers"
        )
    else:
        for label, extra, form in (
            ("only in the transcription", unconfirmed, shown_numbers(transcribed)),
            ("only in the second reading", missed, shown_numbers(reading)),
        ):
            differences += [
                f"{label}: {form[k]}" + (f" (x{n})" if n > 1 else "") for k, n in extra.items()
            ]
    if words(reading) >= 20 and words(transcribed) < MIN_SHARE_OF_WORDS * words(reading):
        differences.append(
            f"text may be missing: {words(transcribed)} words transcribed, "
            f"{words(reading)} in the second reading"
        )
    return differences


def read_second_reading(path: Path, full_md: Path, total_pages: int) -> dict[int, str]:
    """Pages of a second transcription made by an agent that did not see the first one."""
    if path.resolve() == full_md.resolve() or path.read_bytes() == full_md.read_bytes():
        raise ValueError("The second reading is the transcription itself")
    page_numbers, page_map = vr.parse_full_md_pages(path.read_text(encoding="utf-8"))
    if not page_numbers:
        raise ValueError(f"No `<!-- page: N -->` anchors in {path.name}")
    wrong = sorted({n for n in page_numbers if page_numbers.count(n) > 1 or n > total_pages})
    if wrong:
        raise ValueError(f"{path.name}: repeated or non-existent page(s) {wrong}")
    return {n: transcription_text(page_map[n]) for n in page_numbers}


def cross_check(pdf: Path, full_md: Path, second_reading: Path | None = None) -> dict:
    from pypdf import PdfReader

    meta, body = vr.split_frontmatter(full_md.read_text(encoding="utf-8"))
    if meta is None:
        raise ValueError(f"No YAML frontmatter in {full_md}")
    sha = sha256_file(pdf)
    if sha != meta.get("source_sha256"):
        raise ValueError(f"{pdf.name} is not the PDF this transcription was made from (SHA-256)")
    reader = PdfReader(str(pdf))
    page_numbers, page_map = vr.parse_full_md_pages(body)
    if page_numbers != list(range(1, len(reader.pages) + 1)):
        raise ValueError(f"PDF has {len(reader.pages)} pages, transcription has {page_numbers}")

    old, _ = vr.read_page_checks(full_md)  # only pages whose text has not changed
    second = (
        read_second_reading(second_reading, full_md, len(reader.pages)) if second_reading else {}
    )
    results = []
    for num in page_numbers:
        text_hash = vr.page_text_sha256(page_map[num])
        old_status = old.get(num, {}).get("status")
        if old_status == "human-verified" or (old_status == "read-twice" and num not in second):
            results.append(old[num])
            continue
        ours = transcription_text(page_map[num])
        text_layer = text_layer_of(reader.pages[num - 1])
        entry = {"page": num, "status": "unverified", "method": "none", "text_sha256": text_hash}
        differences = ["a scan without text: read this page again and use --second-reading"]
        # A scan often has a small text layer, such as an electronic filing stamp.
        if text_layer.strip() and words(text_layer) >= MIN_SHARE_OF_WORDS * words(ours):
            entry["method"], differences = "text-layer", compare_page(ours, text_layer)
        # Some PDFs store unusable text. The page is then treated as a scan.
        usable = entry["method"] == "text-layer" and not any(
            d.startswith(TOO_POOR) for d in differences
        )
        if not usable and num in second:
            entry["method"], differences = "second-reading", compare_page(ours, second[num])
        if entry["method"] != "none" and not differences and not numbers(ours):
            differences = ["no numbers on this page to compare"]
        if not differences:
            entry["status"] = "cross-checked" if usable else "read-twice"
        entry["differences"] = differences
        results.append(entry)
    return {"doc_id": meta.get("doc_id"), "source_sha256": sha, "pages": results}


def confirm(full_md: Path, pages: list[int], person: str) -> dict:
    path = vr.check_file_for(full_md)
    if not path.is_file():
        raise ValueError("Run the comparison first")
    valid, problems = vr.read_page_checks(full_md)
    if problems:
        raise ValueError("; ".join(problems))
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = [p for p in pages if p not in valid]
    if missing:
        raise ValueError(f"No such page(s): {missing}")
    for entry in data["pages"]:
        if entry["page"] in pages:
            entry["status"] = "human-verified"
            entry["confirmed_by"] = person
            entry["confirmed_on"] = dt.date.today().isoformat()
    return data


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare the numbers in a transcription with a second reading of the PDF."
    )
    parser.add_argument("full_md", type=Path, help="sources_md/<stem>.full.md")
    parser.add_argument("--pdf", type=Path, help="Original PDF, e.g. from inbox/")
    parser.add_argument(
        "--second-reading",
        type=Path,
        help="Scan pages transcribed again by an agent that has not seen the transcription",
    )
    parser.add_argument("--confirm", help="Pages a person has compared with the PDF, e.g. 2,5")
    parser.add_argument("--by", help="Who compared them (required with --confirm)")
    args = parser.parse_args()

    try:
        if not args.full_md.name.endswith(".full.md") or not args.full_md.is_file():
            raise ValueError(f"Not a transcription: {args.full_md}")
        if args.confirm:
            if not args.by:
                raise ValueError("--confirm needs --by <name>")
            data = confirm(args.full_md, [int(p) for p in args.confirm.split(",")], args.by)
        elif args.pdf:
            data = cross_check(args.pdf, args.full_md, args.second_reading)
        else:
            raise ValueError("Give --pdf to compare, or --confirm to record a manual check")
    except ImportError:
        print("Missing dependency 'pypdf': pip install -r requirements.txt", file=sys.stderr)
        return 1
    except Exception as exc:  # unreadable or encrypted PDF, wrong arguments
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    out = vr.check_file_for(args.full_md)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"# {data['doc_id']}: comparison with the PDF\n")
    for entry in data["pages"]:
        print(f"- p. {entry['page']}: {entry['status']} ({entry['method']})")
        if entry["status"] == "unverified":
            for diff in entry["differences"]:
                print(f"  - {diff}")
    todo = [str(e["page"]) for e in data["pages"] if e["status"] == "unverified"]
    if todo:
        print(f"\nCompare with the PDF by hand, page(s): {', '.join(todo)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
