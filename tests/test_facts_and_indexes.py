"""Tests for `facts.yaml`, `events.yaml`, generated indexes and the list of contradictions."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
AUDIT = REPO_ROOT / ".agents/skills/repo-audit/scripts"
LIST_SCRIPT = REPO_ROOT / ".agents/skills/case-facts/scripts/list_contradictions.py"
SAMPLE = REPO_ROOT / "examples/acme-v-doe"


def load_module():
    spec = importlib.util.spec_from_file_location("verify_repo", AUDIT / "verify_repo.py")
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class CaseTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.mod = load_module()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.case = self.root / "cases/main"
        shutil.copytree(SAMPLE, self.case)

    def errors(self) -> list[str]:
        return self.mod.verify_repository(root=self.root, case_dir=self.case)["errors"]

    def replace(self, name: str, old: str, new: str) -> None:
        path = self.case / name
        text = path.read_text(encoding="utf-8")
        self.assertIn(old, text)
        path.write_text(text.replace(old, new), encoding="utf-8")

    def assert_error(self, expected: str) -> None:
        errors = self.errors()
        self.assertTrue(any(expected in e for e in errors), errors)

    def run_script(self, script: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(script), "--case-dir", str(self.case), *args],
            capture_output=True, text=True, encoding="utf-8",
        )


class FactsTests(CaseTestCase):
    def test_citation_and_quote_in_a_fact_are_checked(self) -> None:
        self.replace("facts.yaml", '"(L02, p. 1)"', '"(L02, p. 9)"')
        self.assert_error("non-existent physical page(s) 9")

    def test_altered_quote_in_a_claim_is_an_error(self) -> None:
        self.replace("facts.yaml", "fourteen (14)", "eleven (11)")
        self.assert_error("Verbatim quote mismatch")

    def test_unknown_fact_or_field_is_an_error(self) -> None:
        self.replace("facts.yaml", '["F01"]', '["F09"]')
        self.assert_error("F09")
        self.replace("facts.yaml", "status: disputed", "statsu: disputed")
        self.assert_error("statsu")

    def test_list_shows_both_sides_with_pages(self) -> None:
        out = self.run_script(LIST_SCRIPT)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("(L02, p. 1)", out.stdout)
        self.assertIn("(M01, p. 1)", out.stdout)
        self.assertIn("No contradictions recorded.", self.run_script(LIST_SCRIPT, "--by", "self").stdout)

    def test_list_refuses_a_register_with_wrong_pages(self) -> None:
        self.replace("facts.yaml", '"(L02, p. 1)"', '"(L02, p. 9)"')
        self.assertEqual(self.run_script(LIST_SCRIPT).returncode, 1)

    @unittest.skipIf(load_module().yaml is None, "PyYAML is not installed")
    def test_reading_without_pyyaml_gives_the_same_records(self) -> None:
        for name, key in (("facts.yaml", "facts"), ("events.yaml", "events")):
            path = self.case / name
            native = self.mod.load_records(path, key)
            self.assertTrue(native)
            with mock.patch.object(self.mod, "yaml", None):
                self.assertEqual(self.mod.load_records(path, key), native)

    def test_reading_without_pyyaml_never_skips_content(self) -> None:
        self.replace("facts.yaml", "claim: \"The Order gave", "claim: >\n      \"The Order gave")
        with mock.patch.object(self.mod, "yaml", None), self.assertRaises(ValueError):
            self.mod.load_records(self.case / "facts.yaml", "facts")


class IndexTests(CaseTestCase):
    BUILD = AUDIT / "build_index.py"

    def test_rebuild_changes_nothing(self) -> None:
        before = [(self.case / n).read_bytes() for n in ("registry.csv", "TIMELINE.md")]
        self.assertEqual(self.run_script(self.BUILD).returncode, 0)
        after = [(self.case / n).read_bytes() for n in ("registry.csv", "TIMELINE.md")]
        self.assertEqual(before, after)
        self.assertEqual(self.run_script(self.BUILD, "--check").returncode, 0)

    def test_manual_edit_is_detected_and_undone_by_a_rebuild(self) -> None:
        for name in ("registry.csv", "TIMELINE.md"):
            with self.subTest(name=name):
                path = self.case / name
                path.write_text(path.read_text(encoding="utf-8") + "x\n", encoding="utf-8")
                self.assertEqual(self.run_script(self.BUILD, "--check").returncode, 1)
                self.assert_error(f"[main/{name}]")
                self.run_script(self.BUILD)
                self.assertEqual(self.errors(), [])

    def test_changed_card_and_new_event_need_a_rebuild(self) -> None:
        (self.case / "events.yaml").write_text(
            'events:\n  - date: "2026-01-20"\n    title: "Call with my lawyer"\n', encoding="utf-8"
        )
        self.assert_error("[main/TIMELINE.md]")
        self.run_script(self.BUILD)
        self.assertEqual(self.errors(), [])
        timeline = (self.case / "TIMELINE.md").read_text(encoding="utf-8")
        self.assertIn("[PDF](https://drive.google.com/", timeline)
        order = [timeline.index(d) for d in ("2026-01-15", "2026-01-20", "2026-02-05")]
        self.assertEqual(order, sorted(order))

    def test_event_with_a_bad_date_is_an_error(self) -> None:
        (self.case / "events.yaml").write_text(
            'events:\n  - date: "20/01/2026"\n    title: "Call"\n', encoding="utf-8"
        )
        self.assert_error("20/01/2026")


if __name__ == "__main__":
    unittest.main()
