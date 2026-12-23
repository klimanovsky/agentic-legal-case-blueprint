"""Unit tests for `.agents/skills/deadline-audit/scripts/check_deadlines.py`."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / ".agents/skills/deadline-audit/scripts/check_deadlines.py"


def load_module():
    spec = importlib.util.spec_from_file_location("check_deadlines", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


SAMPLE_CARD = """---
doc_id: "M99"
date: "2026-01-01"
deadlines:
  - date: "2026-01-10"
    owner: "opponent"
    action: "Overdue production"
    done: false
  - date: "2026-01-20"
    owner: "self"
    action: "Due today filing"
    done: false
  - date: "2026-01-25"
    owner: "self"
    action: "Due soon response"
    done: false
  - date: "2026-02-10"
    owner: "court"
    action: "Open conference"
    done: false
  - date: "2026-01-05"
    owner: "self"
    action: "Completed notice"
    done: true
  - date: "not-a-date"
    owner: "self"
    action: "Broken date test"
    done: false
illegible_pages: [2, 5]
---

# M99 — Test Card
"""

SECOND_CASE_CARD = """---
doc_id: "A01"
date: "2026-01-15"
deadlines:
  - date: "2026-01-22"
    owner: "self"
    action: "File notice of appeal"
    done: false
illegible_pages: []
---

# A01 — Appeal Notice
"""


class TestCheckDeadlines(unittest.TestCase):
    def test_extract_frontmatter_with_and_without_pyyaml(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            card = Path(tmp) / "2026-01-01_M99_Test.md"
            card.write_text(SAMPLE_CARD, encoding="utf-8")

            meta_native = mod.extract_frontmatter(card)
            self.assertEqual(meta_native["doc_id"], "M99")
            self.assertEqual(len(meta_native["deadlines"]), 6)
            self.assertEqual([int(x) for x in meta_native["illegible_pages"]], [2, 5])

            with mock.patch.object(mod, "yaml", None):
                meta_fallback = mod.extract_frontmatter(card)
            self.assertEqual(meta_fallback["doc_id"], "M99")
            self.assertEqual(len(meta_fallback["deadlines"]), 6)
            self.assertEqual([int(x) for x in meta_fallback["illegible_pages"]], [2, 5])
            self.assertTrue(meta_fallback["deadlines"][4]["done"])
            self.assertFalse(meta_fallback["deadlines"][0]["done"])

    def test_cli_statuses_and_include_done(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            case_dir = Path(tmp) / "main-claim"
            cards_dir = case_dir / "cards"
            cards_dir.mkdir(parents=True)
            (cards_dir / "2026-01-01_M99_Test.md").write_text(SAMPLE_CARD, encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, str(SCRIPT_PATH), "--case-dir", str(case_dir), "--as-of", "2026-01-20"],
                check=True,
                capture_output=True,
                text=True,
            )
            out = proc.stdout
            self.assertIn("`main-claim`", out)
            self.assertIn("**OVERDUE (10d)**", out)
            self.assertIn("**DUE TODAY**", out)
            self.assertIn("**DUE SOON (5d)**", out)
            self.assertIn("**OPEN (21d)**", out)
            self.assertIn("**INVALID DATE**", out)
            self.assertNotIn("Completed notice", out)
            self.assertIn("verify original PDF pages", out)

            proc_done = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--case-dir",
                    str(case_dir),
                    "--as-of",
                    "2026-01-20",
                    "--include-done",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertIn("**DONE**", proc_done.stdout)
            self.assertIn("Completed notice", proc_done.stdout)

    def test_multi_case_scan_aggregates_and_skips_template(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cases_root = Path(tmp) / "cases"
            (cases_root / "_template/cards").mkdir(parents=True)
            (cases_root / "_template/cards/ignored.md").write_text(SAMPLE_CARD, encoding="utf-8")

            (cases_root / "civil-claim/cards").mkdir(parents=True)
            (cases_root / "civil-claim/cards/2026-01-01_M99_Test.md").write_text(
                SAMPLE_CARD, encoding="utf-8"
            )
            (cases_root / "appeal-01/cards").mkdir(parents=True)
            (cases_root / "appeal-01/cards/2026-01-15_A01_Appeal.md").write_text(
                SECOND_CASE_CARD, encoding="utf-8"
            )

            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT_PATH),
                    "--cases-root",
                    str(cases_root),
                    "--as-of",
                    "2026-01-20",
                ],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertIn("`civil-claim`", proc.stdout)
            self.assertIn("`appeal-01`", proc.stdout)
            self.assertIn("File notice of appeal", proc.stdout)
            self.assertNotIn("_template", proc.stdout)

    def test_cli_on_examples_acme_v_doe_and_empty_cases_root(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT_PATH),
                "--case-dir",
                str(REPO_ROOT / "examples/acme-v-doe"),
                "--as-of",
                "2026-01-25",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn("`acme-v-doe`", proc.stdout)
        self.assertIn("DUE SOON (4d)", proc.stdout)
        self.assertIn("2026-01-29", proc.stdout)
        self.assertIn("[2]", proc.stdout)

        # Default cases/ in template repo has only _template/ -> clean exit 0
        empty_proc = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "--cases-root", str(REPO_ROOT / "cases")],
            check=True,
            capture_output=True,
            text=True,
        )
        self.assertIn("No active cases found", empty_proc.stdout)

    def test_cli_invalid_date_and_missing_dir(self) -> None:
        bad_date = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "--as-of", "2026-99-99"],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(bad_date.returncode, 0)

        missing_case = subprocess.run(
            [sys.executable, str(SCRIPT_PATH), "--case-dir", "/nonexistent_legal_case_xyz"],
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(missing_case.returncode, 0)


if __name__ == "__main__":
    unittest.main()
