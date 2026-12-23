"""Tests for the citation and quote checks of `verify_repo.py` in cards and drafts."""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / ".agents/skills/repo-audit/scripts/verify_repo.py"
BUILD_INDEX = SCRIPT_PATH.with_name("build_index.py")
SAMPLE_CASE_SRC = REPO_ROOT / "examples/acme-v-doe"
CARD = "cards/2026-01-15_M01_Sample_Discovery_Order.md"

HEBREW_SOURCE = """---
doc_id: "D05"
total_pages: 3
---

<!-- page: 1 -->
###### [D05 | p. 1]

עו"ד כהן הגיש את הבקשה. הנתבע ישלם לתובע סך של 14,500 ש"ח בתוך 14 ימים.

---

<!-- page: 2 -->
###### [D05 | p. 2]

החוזה בוטל כדין ביום 3.2.2025. The parties agreed that

---

<!-- page: 3 -->
###### [D05 | p. 3]

the lease ends in May. See (E07, p. 2) for the "Schedule A" list.

---
"""


def load_module():
    spec = importlib.util.spec_from_file_location("verify_repo", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class CitationTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = load_module()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.case = self.root / "cases/main"
        shutil.copytree(SAMPLE_CASE_SRC, self.case)
        # A transcription without a card: minor papers do not need one.
        (self.case / "sources_md/2026-02-01_D05_Decision.full.md").write_text(
            HEBREW_SOURCE, encoding="utf-8"
        )
        for full_md in (self.case / "sources_md").glob("*.full.md"):
            self.mark_cross_checked(full_md)
        self.rebuild_indexes()

    def mark_cross_checked(self, full_md: Path) -> None:
        meta, body = self.mod.split_frontmatter(full_md.read_text(encoding="utf-8"))
        pages = [
            {"page": n, "status": "cross-checked", "text_sha256": self.mod.page_text_sha256(text)}
            for n, text in self.mod.parse_full_md_pages(body)[1].items()
        ]
        self.mod.check_file_for(full_md).write_text(
            json.dumps({"source_sha256": meta.get("source_sha256"), "pages": pages}),
            encoding="utf-8",
        )

    def rebuild_indexes(self) -> None:
        subprocess.run(
            [sys.executable, str(BUILD_INDEX), "--case-dir", str(self.case)],
            check=True, capture_output=True,
        )

    def run_draft(self, text: str) -> tuple[list[str], list[str]]:
        """Errors and warnings that come from one draft."""
        (self.case / "drafts/memo.md").write_text(text, encoding="utf-8")
        res = self.mod.verify_repository(root=self.root, case_dir=self.case)
        self.assertEqual(res["stats"]["drafts_checked"], 1)
        return (
            [e for e in res["errors"] if "drafts/memo.md" in e],
            [w for w in res["warnings"] if "drafts/memo.md" in w],
        )

    def assert_clean(self, text: str) -> None:
        self.assertEqual(self.run_draft(text), ([], []))

    def assert_error(self, text: str, expected: str) -> None:
        errors, _ = self.run_draft(text)
        self.assertTrue(any(expected in e for e in errors), errors)

    def assert_only_warning(self, text: str, expected: str) -> None:
        errors, warnings = self.run_draft(text)
        self.assertEqual(errors, [])
        self.assertTrue(any(expected in w for w in warnings), warnings)

    # --- Page citations ---

    def test_invented_document_and_page_are_errors(self) -> None:
        self.assert_error('The court said "you win" (M77, p. 400).', "unknown doc_id 'M77'")
        self.assert_error("Invoices are due (M01, p. 99).", "non-existent physical page(s) 99-99")
        self.assert_error("Invoices are due (M01, p. 0).", "non-existent physical page(s)")
        self.assert_error("Invoices are due (M01, pp. 2-1).", "non-existent physical page(s)")
        self.assert_error("Invoices are due (M01, pp. 1-3).", "non-existent physical page(s)")

    def test_error_names_the_line_of_the_draft(self) -> None:
        self.assert_error(
            '---\ntitle: "A long title in quotes"\n---\n\n# Memo\n\nDue (M77, p. 1).\n',
            "drafts/memo.md:7]",
        )

    def test_valid_citation_forms(self) -> None:
        self.assert_clean(
            "Granted in part (M01, p. 1). Both pages (M01, pp. 1-2), (M01, pp. 1–2), "
            "(M01, p. 1; D05, p. 2), (M01, p. 1; emphasis added), (**M01**, p. 1).\n\n"
            "| Fact | Source |\n| :--- | :--- |\n| Invoices | (D05, p. 3) |\n"
        )

    def test_unparsable_citations_are_errors_not_skipped(self) -> None:
        for text in (
            "Due (M77 p. 4).",
            "Due (M77, page 4).",
            "Due (see M77, p. 4).",
            "Due (M01, p. X).",
            "Due (M01, pp. 1, 2).",
            "Due (M77, עמ' 4).",
            "Due [M77, p. 4].",
            "As M77, p. 4 shows, it is due.",
        ):
            with self.subTest(text=text):
                self.assert_error(text, "Unrecognized citation")

    def test_reference_to_outside_authority_is_only_a_warning(self) -> None:
        self.assert_only_warning("See (Smith v. Jones, p. 45).", "does not name a case document")

    def test_cross_case_citation(self) -> None:
        shutil.copytree(self.case, self.root / "cases/appeal-01")
        self.assert_clean('It was "GRANTED IN PART" (appeal-01: M01, p. 1).')
        self.assert_error("Due (appeal-01: M01, p. 9).", "non-existent physical page(s)")
        self.assert_error("Due (appeal-01: M77, p. 1).", "in case 'appeal-01'")
        self.assert_error("Due (appeal-02: M01, p. 1).", "unknown case 'appeal-02'")

    # --- Quotes ---

    def test_invented_or_altered_quote_is_an_error(self) -> None:
        for text in (
            'The court held that "Respondent acted in bad faith" (M01, p. 1).',
            "The court held that “Respondent acted in bad faith” (M01, p. 1).",
            "The court held that «Respondent acted in bad faith» (M01, p. 1).",
            'As (M01, p. 1) states, "Respondent acted in bad faith".',
            '"Respondent acted in bad faith (M01, p. 1)."',
            'The request was a "fishing expedition" (M01, p. 1).',
            "> Respondent acted in bad faith\n> — (M01, p. 1)",
            "> Respondent acted in bad faith\n\n— (M01, p. 1)",
            '- The order says "Within eleven (11) calendar days" (M01, p. 1).',
            '| "Within eleven (11) calendar days" | (M01, p. 1) |',
        ):
            with self.subTest(text=text):
                self.assert_error(text, "Verbatim quote mismatch")

    def test_partial_number_or_word_does_not_match(self) -> None:
        self.assert_error('Due in "4 ימים" (D05, p. 1).', "Verbatim quote mismatch")
        self.assert_error('He pays "14" ש"ח, or "500" (D05, p. 1).', "'500'")
        self.assert_error('Costs are "reserve" (M01, p. 2).', "Verbatim quote mismatch")

    def test_true_quote_passes(self) -> None:
        self.assert_clean(
            'The Motion is "GRANTED IN PART" (M01, p. 1). As (M01, p. 2) puts it, '
            '“Costs on this motion are reserved.”\n\n'
            '"Within fourteen (14) calendar days ... complete copies" (M01, p. 1)\n\n'
            "> Costs on this motion are reserved to the final disposition of the action.\n"
            "> — **(M01, p. 2)**\n"
        )

    def test_omission_must_keep_the_order_of_the_source(self) -> None:
        self.assert_error(
            '"complete copies ... Within fourteen (14) calendar days" (M01, p. 1)',
            "Verbatim quote mismatch",
        )

    def test_quote_right_before_its_citation_is_not_saved_by_a_neighbour(self) -> None:
        self.assert_error(
            'Granted (M01, p. 1). "Costs on this motion are reserved" (M01, p. 1), see (M01, p. 2).',
            "found on physical page(s) [2] instead",
        )

    def test_quote_across_a_page_break(self) -> None:
        self.assert_clean('"The parties agreed that the lease ends in May" (D05, pp. 2-3)')
        self.assert_clean('"The parties agreed that the lease ends in May" (D05, pp. 2–3)')
        self.assert_error(
            '"The parties agreed that the lease ends in May" (D05, p. 2)',
            "found across physical pages 2-3",
        )

    def test_reference_inside_a_true_quote_belongs_to_the_source(self) -> None:
        self.assert_clean('The decision says “ends in May. See (E07, p. 2) for the” (D05, p. 3).')

    def test_hebrew_abbreviations_and_quotes(self) -> None:
        self.assert_clean('לפי עו"ד כהן, "הנתבע ישלם לתובע סך של 14,500 ש"ח" (D05, p. 1).')
        self.assert_clean('בית המשפט קבע ש"החוזה בוטל כדין" \u200f(D05, p. 2)\u200f.')
        self.assert_error('נקבע ש"החוזה בוטל שלא כדין" (D05, p. 2).', "Verbatim quote mismatch")
        self.assert_error('"הנתבע ישלם לתובע סך של 11,500 ש"ח" (D05, p. 1)', "mismatch")

    def test_unchecked_text_is_always_reported(self) -> None:
        self.assert_only_warning('He said "I never signed that paper".', "no page citation")
        self.assert_only_warning('He said "I never signed (M01, p. 1).', "never closed")
        self.assert_only_warning("The claim was admitted (M77).", "has no page")
        self.assert_only_warning("> Invoices are due (M01, p. 1)", "no quotation marks")
        self.assert_only_warning(
            'Working Translation: "The contract was cancelled" (D05, p. 2)', "was not checked"
        )
        self.assert_only_warning('The "fishing" request was denied (M01, p. 1).', "mismatch")

    def test_non_markdown_and_nested_drafts(self) -> None:
        (self.case / "drafts/old").mkdir()
        (self.case / "drafts/old/a.md").write_text("Due (M77, p. 1).", encoding="utf-8")
        (self.case / "drafts/notes.txt").write_text("Due (M77, p. 1).", encoding="utf-8")
        res = self.mod.verify_repository(root=self.root, case_dir=self.case)
        self.assertTrue(any("drafts/old/a.md:1]" in e for e in res["errors"]), res["errors"])
        self.assertTrue(any("notes.txt" in w for w in res["warnings"]), res["warnings"])

    def test_html_comments_are_ignored(self) -> None:
        self.assert_clean("Text.\n<!-- old: (M77, p. 1)\n -->\n")

    # --- Cards ---

    def edit_card(self, old: str, new: str) -> dict:
        path = self.case / CARD
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new), encoding="utf-8")
        return self.mod.verify_repository(root=self.root, case_dir=self.case)

    def test_card_facts_are_checked_like_drafts(self) -> None:
        res = self.edit_card(
            "- Motion for specific discovery granted in part (M01, p. 1).",
            "- Respondent admitted the debt (M01, p. 99).",
        )
        self.assertTrue(any("non-existent physical page(s) 99" in e for e in res["errors"]))

    def test_card_quote_across_pages_with_long_dash(self) -> None:
        res = self.edit_card(
            '> "Any confidentiality',
            '> "between January 1, 2025 and December 31, 2025. 3. The Applicant\'s broader request '
            'covering internal emails from 2023 is DENIED at this stage as overbroad. 4. Any '
            'confidentiality designations shall be submitted jointly"\n> — **(M01, pp. 1–2)**\n\n'
            '> "Any confidentiality',
        )
        self.assertEqual(res["errors"], [])
        self.assertEqual(res["stats"]["quotes_checked"], 6)

    def test_card_without_a_verified_quote_gets_a_warning(self) -> None:
        path = self.case / CARD
        text = path.read_text(encoding="utf-8")
        head, _, tail = text.partition("## Verbatim Quotes")
        notes = "## Notes" + tail.partition("## Notes")[2]
        path.write_text(head + notes, encoding="utf-8")
        res = self.mod.verify_repository(root=self.root, case_dir=self.case)
        self.assertEqual(res["errors"], [])
        self.assertTrue(any("no verified quote" in w for w in res["warnings"]), res["warnings"])

    def test_command_line_fails_on_an_invented_quote_in_a_draft(self) -> None:
        cmd = [sys.executable, str(SCRIPT_PATH), "--root", str(self.root)]
        cmd += ["--cases-root", str(self.root / "cases")]
        self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
        (self.case / "drafts/memo.md").write_text('"You win" (M77, p. 400)', encoding="utf-8")
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("M77", proc.stdout)


if __name__ == "__main__":
    unittest.main()
