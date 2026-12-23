#!/usr/bin/env python3
"""
Compare a transcription (`<stem>.full.md`) with a second, independent reading of the PDF.

The second reading is the PDF text layer or, for a scan, OCR (`pdftoppm` + `tesseract`).
Only numbers are compared: dates, amounts, case numbers. A page with much less text than the
second reading is also reported, because a passage may have been skipped.

Results go to `<stem>.check.json` next to the transcription, with one status per page:
  unverified      a difference was found, or there was nothing to compare
  cross-checked   all numbers agree in both readings
  human-verified  a person compared the page with the PDF (`--confirm`)

`verify_repo.py` reports a page whose text changes after its check.

Not detected: wrong words, numbers written as words, and two numbers swapped within one page.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import tempfile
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
        except Exception:  # pypdf raises many types on malformed pages; OCR is the fallback
            readings.append("")
    return max(readings, key=words)


def ocr_page(pdf: Path, page: int, lang: str) -> list[str]:
    """Read a scan twice with different layout settings, because OCR itself misreads digits."""
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "page"
        subprocess.run(
            ["pdftoppm", "-r", "300", "-f", str(page), "-l", str(page), "-png", "-singlefile",
             str(pdf), str(prefix)],
            check=True, capture_output=True,
        )
        readings = []
        for options in (["-l", lang], ["-l", "eng", "--psm", "6"]):
            proc = subprocess.run(
                ["tesseract", f"{prefix}.png", "stdout", *options], capture_output=True
            )
            if proc.returncode != 0:
                raise RuntimeError(
                    f"tesseract failed for '{' '.join(options)}': "
                    + proc.stderr.decode("utf-8", errors="replace").strip()[:300]
                )
            readings.append(proc.stdout.decode("utf-8", errors="replace"))
    return readings


def compare_page(transcribed: str, readings: list[str]) -> list[str]:
    """Differences between the transcription and the PDF readings.

    A transcribed number is confirmed if any reading has it. A number missing from the
    transcription is reported only if every reading has it.
    """
    ours = numbers(transcribed)
    counts = [numbers(r) for r in readings]
    confirmed_by = counts[0]
    seen_by_all = counts[0]
    for c in counts[1:]:
        confirmed_by, seen_by_all = confirmed_by | c, seen_by_all & c
    unconfirmed, missed = ours - confirmed_by, seen_by_all - ours

    differences: list[str] = []
    if sum(unconfirmed.values()) > MAX_SHARE_UNCONFIRMED * sum(ours.values()) and (
        sum(ours.values()) >= 4
    ):
        differences.append(
            f"PDF reading is too poor to compare: it confirms "
            f"{sum((ours - unconfirmed).values())} of {sum(ours.values())} numbers"
        )
    else:
        our_form, their_form = shown_numbers(transcribed), shown_numbers(readings[0])
        for label, extra, form in (
            ("only in the transcription", unconfirmed, our_form),
            ("only in the PDF reading", missed, their_form),
        ):
            differences += [
                f"{label}: {form[k]}" + (f" (x{n})" if n > 1 else "") for k, n in extra.items()
            ]
    if words(readings[0]) >= 20 and words(transcribed) < MIN_SHARE_OF_WORDS * words(readings[0]):
        differences.append(
            f"text may be missing: {words(transcribed)} words transcribed, "
            f"{words(readings[0])} in the PDF reading"
        )
    return differences


def cross_check(pdf: Path, full_md: Path, lang: str) -> dict:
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
    can_ocr = bool(shutil.which("pdftoppm") and shutil.which("tesseract"))
    results = []
    for num in page_numbers:
        text_hash = vr.page_text_sha256(page_map[num])
        if old.get(num, {}).get("status") == "human-verified":
            results.append(old[num])
            continue
        ours = transcription_text(page_map[num])
        text_layer = text_layer_of(reader.pages[num - 1])
        readings, method = [text_layer], "text-layer"
        # A scan often has a small text layer, such as an electronic filing stamp.
        if words(text_layer) < MIN_SHARE_OF_WORDS * words(ours) or not text_layer.strip():
            readings, method = (ocr_page(pdf, num, lang), "ocr") if can_ocr else ([], "none")
        entry = {"page": num, "status": "unverified", "method": method, "text_sha256": text_hash}
        if method == "none":
            entry["differences"] = ["no text layer; install tesseract and poppler to read the scan"]
        else:
            entry["differences"] = compare_page(ours, readings)
            if not entry["differences"] and not numbers(ours):
                entry["differences"] = ["no numbers on this page to compare"]
        if not entry["differences"]:
            entry["status"] = "cross-checked"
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
        "--lang", default="eng", help="Tesseract languages for scans, e.g. heb+eng (default: eng)"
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
            data = cross_check(args.pdf, args.full_md, args.lang)
        else:
            raise ValueError("Give --pdf to compare, or --confirm to record a manual check")
    except ImportError:
        print("Missing dependency 'pypdf': pip install -r requirements.txt", file=sys.stderr)
        return 1
    except Exception as exc:  # unreadable or encrypted PDF, failed OCR, wrong arguments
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
