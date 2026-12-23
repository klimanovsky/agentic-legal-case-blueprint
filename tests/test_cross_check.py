"""Tests for `cross_check.py`: comparing a transcription with a second reading of the PDF."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / ".agents/skills/case-intake/scripts/cross_check.py"
sys.path.insert(0, str(SCRIPT.parent))
import cross_check as cc  # noqa: E402

HAS_PYPDF = importlib.util.find_spec("pypdf") is not None

PAGE_1 = [
    "Case No. CV-2026-0001",
    "Respondent shall pay 14,500 dollars within 14 calendar days.",
    "Costs of 2,340 are payable by February 28, 2026.",
]
PAGE_2 = ["The request is denied."]


def make_pdf(pages: list[list[str]], scan: bool = False) -> bytes:
    """A small PDF. With `scan`, the text is drawn but cannot be extracted as text."""
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", ""]
    objects.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    kids = []
    for lines in pages:
        text = "BT /F1 14 Tf 50 780 Td 24 TL " + " ".join(f"({ln}) Tj T*" for ln in lines) + " ET"
        if scan:  # the drawing sits in a form that pypdf's text extraction never reaches
            objects.append(
                "<< /Type /Pattern /PatternType 1 /PaintType 1 /TilingType 1 /BBox [0 0 595 842] "
                "/XStep 595 /YStep 842 /Resources << /Font << /F1 3 0 R >> >> "
                f"/Length {len(text)} >>\nstream\n{text}\nendstream"
            )
            pattern = len(objects)
            resources = f"<< /Pattern << /P1 {pattern} 0 R >> >>"
            text = "/Pattern cs /P1 scn 0 0 595 842 re f"
        else:
            resources = "<< /Font << /F1 3 0 R >> >>"
        objects.append(f"<< /Length {len(text)} >>\nstream\n{text}\nendstream")
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources {resources} "
            f"/Contents {len(objects)} 0 R >>"
        )
        kids.append(f"{len(objects)} 0 R")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = b"%PDF-1.4\n", []
    for num, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{num} 0 obj\n{obj}\nendobj\n".encode("latin-1")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer << /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()
    return out


class NumberTests(unittest.TestCase):
    def test_numbers_are_compared_as_digit_groups(self) -> None:
        self.assertEqual(cc.compare_page("due 3.2.2026", "due 3/2/2026"), [])
        self.assertEqual(cc.compare_page("\u200f14,500\u200f ש\"ח", "14,500"), [])
        self.assertEqual(
            cc.compare_page("due 3.2.2025", "due 3.2.2026"),
            ["only in the transcription: 3.2.2025", "only in the second reading: 3.2.2026"],
        )

    def test_repeated_number_must_appear_as_often(self) -> None:
        self.assertEqual(cc.compare_page("5", "5 and 5"), ["only in the second reading: 5"])

    def test_skipped_passage_is_reported(self) -> None:
        result = cc.compare_page("one two three", "word " * 30)
        self.assertIn("text may be missing", result[0])

    def test_poor_reading_is_named_as_such(self) -> None:
        result = cc.compare_page("11 22 33 44", "1 2 3 4")
        self.assertEqual(len(result), 1)
        self.assertIn("too poor to compare", result[0])


@unittest.skipUnless(HAS_PYPDF, "pypdf is not installed")
class CrossCheckTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.pdf = self.dir / "doc.pdf"
        self.md = self.dir / "doc.full.md"

    def write(self, pages=(PAGE_1, PAGE_2), scan: bool = False) -> None:
        self.pdf.write_bytes(make_pdf(list(pages), scan))
        body = "".join(
            f"<!-- page: {n} -->\n###### [M42 | p. {n}]\n\n" + "\n".join(lines) + "\n\n---\n\n"
            for n, lines in enumerate(pages, start=1)
        )
        sha = hashlib.sha256(self.pdf.read_bytes()).hexdigest()
        self.md.write_text(
            f'---\ndoc_id: "M42"\nsource_sha256: "{sha}"\ntotal_pages: {len(pages)}\n---\n\n{body}',
            encoding="utf-8",
        )

    def edit(self, old: str, new: str) -> None:
        text = self.md.read_text(encoding="utf-8")
        self.assertIn(old, text)
        self.md.write_text(text.replace(old, new), encoding="utf-8")

    def run_script(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(self.md), *args],
            capture_output=True, text=True, encoding="utf-8",
        )

    def pages(self, *args: str) -> list[dict]:
        proc = self.run_script("--pdf", str(self.pdf), *args)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads((self.dir / "doc.check.json").read_text(encoding="utf-8"))["pages"]

    def test_matching_page_and_page_without_numbers(self) -> None:
        self.write()
        first, second = self.pages()
        self.assertEqual((first["status"], first["method"]), ("cross-checked", "text-layer"))
        self.assertEqual(second["status"], "unverified")
        self.assertIn("no numbers", second["differences"][0])

    def test_changed_number_is_listed(self) -> None:
        self.write()
        self.edit("14,500", "11,500")
        first = self.pages()[0]
        self.assertEqual(first["status"], "unverified")
        self.assertEqual(
            first["differences"],
            ["only in the transcription: 11,500", "only in the second reading: 14,500"],
        )

    def second_reading(self, *pages: tuple[int, list[str]]) -> Path:
        path = self.dir / "second_reading.md"
        path.write_text(
            "".join(f"<!-- page: {n} -->\n" + "\n".join(ls) + "\n---\n" for n, ls in pages),
            encoding="utf-8",
        )
        return path

    def test_scan_needs_a_second_reading(self) -> None:
        self.write([PAGE_1, PAGE_1], scan=True)
        first = self.pages()[0]
        self.assertEqual((first["status"], first["method"]), ("unverified", "none"))

        second = str(self.second_reading((1, PAGE_1)))
        first, other = self.pages("--second-reading", second)
        self.assertEqual((first["status"], first["method"]), ("read-twice", "second-reading"))
        self.assertEqual(other["status"], "unverified")
        self.assertEqual(self.pages()[0]["status"], "read-twice")  # kept on a later run

        self.edit("14,500", "11,500")
        first = self.pages("--second-reading", second)[0]
        self.assertEqual(first["status"], "unverified")
        self.assertIn("only in the transcription: 11,500", first["differences"])

    def test_text_in_the_pdf_wins_over_a_second_reading(self) -> None:
        self.write([PAGE_1])
        self.edit("14,500", "11,500")
        wrong = [ln.replace("14,500", "11,500") for ln in PAGE_1]
        first = self.pages("--second-reading", str(self.second_reading((1, wrong))))[0]
        self.assertEqual((first["status"], first["method"]), ("unverified", "text-layer"))

    def test_unusable_second_reading_is_refused(self) -> None:
        self.write([PAGE_1], scan=True)
        copy = self.dir / "copy.md"
        copy.write_bytes(self.md.read_bytes())
        for path in (self.md, copy, self.second_reading((2, PAGE_1)), self.second_reading()):
            with self.subTest(path=path.name):
                proc = self.run_script("--pdf", str(self.pdf), "--second-reading", str(path))
                self.assertEqual(proc.returncode, 1, proc.stdout)

    def test_draft_citing_a_page_read_only_by_ai_needs_a_person(self) -> None:
        self.write([PAGE_1], scan=True)
        self.pages("--second-reading", str(self.second_reading((1, PAGE_1))))
        warnings: list[str] = []
        cc.vr.verify_transcription_checks(self.dir, "", [], warnings)
        self.assertEqual(warnings, [])
        self.assertEqual(cc.vr.load_confirmed_pages(self.dir), {"M42": set()})

    def test_other_pdf_is_refused(self) -> None:
        self.write()
        self.pdf.write_bytes(make_pdf([PAGE_2, PAGE_1]))
        proc = self.run_script("--pdf", str(self.pdf))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("SHA-256", proc.stderr)
        self.assertFalse((self.dir / "doc.check.json").exists())

    def test_human_confirmation_is_kept_until_the_text_changes(self) -> None:
        self.write()
        self.edit("14,500", "11,500")
        self.pages()
        self.assertEqual(self.run_script("--confirm", "1").returncode, 1)  # no name
        self.assertEqual(self.run_script("--confirm", "1", "--by", "Dana").returncode, 0)
        self.assertEqual(self.pages()[0]["status"], "human-verified")
        self.assertEqual(self.pages()[0]["confirmed_by"], "Dana")

        self.edit("11,500", "12,500")
        valid, problems = cc.vr.read_page_checks(self.md)
        self.assertNotIn(1, valid)
        self.assertIn("page 1 was changed after its check", problems[0])
        self.assertEqual(self.run_script("--confirm", "1", "--by", "Dana").returncode, 1)
        self.assertEqual(self.pages()[0]["status"], "unverified")

    def test_validator_reports_edits_after_the_check(self) -> None:
        self.write()
        self.pages()
        errors: list[str] = []
        warnings: list[str] = []
        cc.vr.verify_transcription_checks(self.dir, "", errors, warnings)
        self.assertEqual(errors, [])
        self.assertIn("page(s): 2", warnings[0])
        self.edit("denied", "granted")
        cc.vr.verify_transcription_checks(self.dir, "", errors, [])
        self.assertEqual(len(errors), 1)


if __name__ == "__main__":
    unittest.main()
