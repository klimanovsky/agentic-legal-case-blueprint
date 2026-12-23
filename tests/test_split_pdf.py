"""Unit tests for `.agents/skills/case-intake/scripts/split_pdf.py`."""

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
SCRIPT_PATH = REPO_ROOT / ".agents/skills/case-intake/scripts/split_pdf.py"

try:
    from pypdf import PdfReader, PdfWriter
    HAS_PYPDF = True
except ImportError:
    HAS_PYPDF = False


def load_module():
    spec = importlib.util.spec_from_file_location("split_pdf", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class TestSplitPdf(unittest.TestCase):
    def test_help_runs_cleanly_without_pypdf(self) -> None:
        # Block `pypdf` even if installed in the environment to verify lazy import
        code = (
            "import sys; sys.modules['pypdf'] = None; "
            f"import runpy; sys.argv = [{str(SCRIPT_PATH)!r}, '--help']; "
            "runpy.run_path(sys.argv[0], run_name='__main__')"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        self.assertIn("--batch-size", proc.stdout)
        self.assertIn("--out-dir", proc.stdout)

    def test_missing_pdf_and_invalid_batch_size(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out"
            with self.assertRaises(FileNotFoundError):
                mod.split_pdf(Path(tmp) / "missing.pdf", out_dir, batch_size=4)

            dummy = Path(tmp) / "dummy.pdf"
            dummy.write_bytes(b"%PDF-1.4\n")
            with self.assertRaises(ValueError):
                mod.split_pdf(dummy, out_dir, batch_size=0)

    @unittest.skipUnless(HAS_PYPDF, "pypdf not installed in this Python environment")
    def test_split_ten_page_pdf_batches_and_sha256(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            src_pdf = tmp_path / "2026-03-01_M10_Sample.pdf"
            writer = PdfWriter()
            for _ in range(10):
                writer.add_blank_page(width=612, height=792)
            with src_pdf.open("wb") as f:
                writer.write(f)

            expected_sha = hashlib.sha256(src_pdf.read_bytes()).hexdigest()
            out_dir = tmp_path / "batches"

            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    str(src_pdf),
                    "--batch-size",
                    "4",
                    "--out-dir",
                    str(out_dir),
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            manifest = json.loads(proc.stdout)
            self.assertEqual(manifest["source_file"], src_pdf.name)
            self.assertEqual(manifest["sha256"], expected_sha)
            self.assertEqual(manifest["total_pages"], 10)
            self.assertEqual(len(manifest["batches"]), 3)
            self.assertEqual(
                [(b["start_page"], b["end_page"], b["page_count"]) for b in manifest["batches"]],
                [(1, 4, 4), (5, 8, 4), (9, 10, 2)],
            )
            for batch in manifest["batches"]:
                batch_pdf = Path(batch["file"])
                self.assertTrue(batch_pdf.is_file())
                self.assertEqual(len(PdfReader(str(batch_pdf)).pages), batch["page_count"])

    @unittest.skipUnless(HAS_PYPDF, "pypdf not installed in this Python environment")
    def test_zero_page_pdf_rejected(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            empty_pdf = tmp_path / "empty.pdf"
            writer = PdfWriter()
            with empty_pdf.open("wb") as f:
                writer.write(f)
            with self.assertRaises(ValueError):
                mod.split_pdf(empty_pdf, tmp_path / "out", batch_size=4)


if __name__ == "__main__":
    unittest.main()
