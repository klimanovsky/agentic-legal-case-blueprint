"""Structural parity, RTL, attribution, and font asset tests for `presentations/`."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PRESENTATIONS_DIR = REPO_ROOT / "presentations"
EXPECTED_DECKS = ("blueprint", "israel-legaltech")
EXPECTED_LANGS = ("en", "ru", "he")
ODCANIT_YOUTUBE_URL = "https://www.youtube.com/watch?v=y06eQUpCRSA"
REPO_URL = "https://github.com/klimanovsky/agentic-legal-case-blueprint"


def count_marp_slides(markdown_text: str) -> int:
    parts = markdown_text.split("---", 2)
    if len(parts) < 3:
        return 0
    body = parts[2]
    return len(re.findall(r"(?m)^---\s*$", body)) + 1


class TestPresentationsParity(unittest.TestCase):
    def test_all_decks_have_en_ru_he_with_exact_six_slides_and_attribution(self) -> None:
        for deck in EXPECTED_DECKS:
            for lang in EXPECTED_LANGS:
                deck_file = PRESENTATIONS_DIR / deck / f"{lang}.md"
                self.assertTrue(deck_file.is_file(), f"Missing deck file: {deck_file}")
                text = deck_file.read_text(encoding="utf-8")

                self.assertEqual(
                    count_marp_slides(text),
                    6,
                    f"{deck_file} must have exactly 6 slides",
                )
                self.assertIn("theme: case-blueprint", text)
                self.assertIn("© 2026 Leonid Klimanovsky", text, f"Missing copyright in {deck_file}")
                self.assertIn(REPO_URL, text, f"Missing repo link in {deck_file}")
                self.assertIn("CC BY 4.0", text, f"Missing CC BY 4.0 notice in {deck_file}")

                if lang == "he":
                    self.assertIn("class: rtl", text, f"Missing `class: rtl` in {deck_file}")
                    self.assertIn(
                        "<!-- _class: lead rtl -->",
                        text,
                        f"Missing `<!-- _class: lead rtl -->` in {deck_file}",
                    )

                if deck == "israel-legaltech":
                    self.assertIn(
                        ODCANIT_YOUTUBE_URL,
                        text,
                        f"Missing Odcanit MCP YouTube URL in {deck_file}",
                    )

    def test_tokens_css_bundled_fonts_exist(self) -> None:
        tokens_css = PRESENTATIONS_DIR / "tokens.css"
        self.assertTrue(tokens_css.is_file())
        css_text = tokens_css.read_text(encoding="utf-8")
        font_refs = re.findall(r"url\(['\"]\.\./fonts/([^'\"]+\.woff2)['\"]\)", css_text)
        self.assertGreaterEqual(len(font_refs), 7, "Expected bundled .woff2 font rules in tokens.css")
        for font_name in font_refs:
            font_path = PRESENTATIONS_DIR / "fonts" / font_name
            self.assertTrue(font_path.is_file(), f"Missing bundled font referenced in tokens.css: {font_path}")


if __name__ == "__main__":
    unittest.main()
