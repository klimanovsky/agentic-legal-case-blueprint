"""Unit tests for `.agents/skills/repo-audit/scripts/verify_repo.py`."""

from __future__ import annotations

import hashlib
import importlib.util
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / ".agents/skills/repo-audit/scripts/verify_repo.py"
SAMPLE_CASE_SRC = REPO_ROOT / "examples/acme-v-doe"


def load_module():
    spec = importlib.util.spec_from_file_location("verify_repo", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def copy_sample_case(dest_case_dir: Path) -> dict[str, Path]:
    shutil.copytree(SAMPLE_CASE_SRC, dest_case_dir)
    return {
        "case": dest_case_dir,
        "cards": dest_case_dir / "cards",
        "sources": dest_case_dir / "sources_md",
        "registry": dest_case_dir / "registry.csv",
        "timeline": dest_case_dir / "TIMELINE.md",
        "card": dest_case_dir / "cards/2026-01-15_M01_Sample_Discovery_Order.md",
        "full": dest_case_dir / "sources_md/2026-01-15_M01_Sample_Discovery_Order.full.md",
    }


class TestVerifyRepo(unittest.TestCase):
    def test_sample_case_passes_with_and_without_pyyaml(self) -> None:
        mod = load_module()
        res_native = mod.verify_repository(root=REPO_ROOT, case_dir=SAMPLE_CASE_SRC)
        self.assertEqual(res_native["errors"], [])
        self.assertEqual(res_native["stats"]["cases_checked"], 1)
        self.assertEqual(res_native["stats"]["cards_checked"], 2)
        self.assertEqual(res_native["stats"]["quotes_checked"], 5)

        with mock.patch.object(mod, "yaml", None):
            res_fallback = mod.verify_repository(root=REPO_ROOT, case_dir=SAMPLE_CASE_SRC)
        self.assertEqual(res_fallback["errors"], [])
        self.assertEqual(res_fallback["stats"]["quotes_checked"], 5)

    def test_multi_case_root_validates_all_active_cases_and_skips_template(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cases_root = root / "cases"
            shutil.copytree(REPO_ROOT / "cases/_template", cases_root / "_template")
            copy_sample_case(cases_root / "main-claim")
            copy_sample_case(cases_root / "appeal-01")

            res = mod.verify_repository(root=root, cases_root=cases_root)
            self.assertEqual(res["errors"], [])
            self.assertEqual(res["stats"]["cases_checked"], 2)
            self.assertEqual(res["stats"]["cards_checked"], 4)
            self.assertEqual(res["stats"]["quotes_checked"], 10)

    def test_root_repo_git_check_passes_with_zero_binaries(self) -> None:
        mod = load_module()
        res = mod.verify_repository(
            root=REPO_ROOT,
            cases_root=REPO_ROOT / "cases",
            check_git=True,
        )
        self.assertEqual(res["errors"], [])
        self.assertGreater(res["stats"]["git_files_checked"], 10)

    def test_detects_autocorrected_typo_in_verbatim_quote(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp) / "acme")
            paths["card"].write_text(
                paths["card"].read_text(encoding="utf-8").replace("tweny (20)", "twenty (20)"),
                encoding="utf-8",
            )
            res = mod.verify_repository(root=Path(tmp), case_dir=paths["case"])
            self.assertTrue(
                any("Verbatim quote mismatch" in e for e in res["errors"]), res["errors"]
            )

    def test_detects_wrong_physical_page_citation(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp) / "acme")
            card_text = paths["card"].read_text(encoding="utf-8").replace(
                '> "Any confidentiality designations shall be submitted jointly no later than tweny (20) days from the date of service of this Order."\n> — **(M01, p. 2)**',
                '> "Any confidentiality designations shall be submitted jointly no later than tweny (20) days from the date of service of this Order."\n> — **(M01, p. 1)**',
            )
            paths["card"].write_text(card_text, encoding="utf-8")
            res = mod.verify_repository(root=Path(tmp), case_dir=paths["case"])
            self.assertTrue(
                any("found on physical page(s) [2] instead" in e for e in res["errors"]),
                res["errors"],
            )

    def test_detects_missing_page_anchor(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp) / "acme")
            paths["full"].write_text(
                paths["full"].read_text(encoding="utf-8").replace("<!-- page: 2 -->", ""),
                encoding="utf-8",
            )
            res = mod.verify_repository(root=Path(tmp), case_dir=paths["case"])
            self.assertTrue(
                any("Physical page anchors" in e for e in res["errors"]), res["errors"]
            )

    def test_detects_unrecorded_illegible_and_accepts_human_verification_note(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp) / "acme")
            card_text = paths["card"].read_text(encoding="utf-8").replace(
                "illegible_pages:\n  - 2", "illegible_pages: []"
            )
            paths["card"].write_text(card_text, encoding="utf-8")

            res_fail = mod.verify_repository(root=Path(tmp), case_dir=paths["case"])
            self.assertTrue(
                any("[ILLEGIBLE]" in e for e in res_fail["errors"]), res_fail["errors"]
            )

            card_text += "\n- Verified by human on 2026-01-20 against Google Drive original (page 2): Courtroom 4B.\n"
            paths["card"].write_text(card_text, encoding="utf-8")
            res_pass = mod.verify_repository(root=Path(tmp), case_dir=paths["case"])
            self.assertEqual(res_pass["errors"], [])

    def test_detects_registry_and_timeline_desync_and_bad_date(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp) / "acme")
            paths["registry"].write_text(
                "doc_id,date,type,party,status,title,card_path,full_md_path,drive_url\n",
                encoding="utf-8",
            )
            paths["timeline"].write_text("# Empty Timeline\n", encoding="utf-8")
            paths["card"].write_text(
                paths["card"]
                .read_text(encoding="utf-8")
                .replace('date: "2026-01-15"', 'date: "15/01/2026"'),
                encoding="utf-8",
            )
            res = mod.verify_repository(root=Path(tmp), case_dir=paths["case"])
            self.assertTrue(any("Invalid ISO date" in e for e in res["errors"]), res["errors"])
            self.assertTrue(any("acme/registry.csv]" in e for e in res["errors"]), res["errors"])
            self.assertTrue(any("acme/TIMELINE.md]" in e for e in res["errors"]), res["errors"])

    def test_git_check_sees_binaries_with_hebrew_names(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "\u05d4\u05d7\u05dc\u05d8\u05d4.pdf").write_bytes(b"%PDF-1.4\n")
            subprocess.run(["git", "-C", tmp, "init", "-q"], check=True)
            subprocess.run(["git", "-C", tmp, "add", "-f", "-A"], check=True)
            errors: list[str] = []
            mod.check_git_tracked_files(root, errors)
            self.assertTrue(any("\u05d4\u05d7\u05dc\u05d8\u05d4.pdf" in e for e in errors), errors)

    def test_empty_file_hash_and_shared_id_are_errors(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp) / "acme")
            empty = hashlib.sha256(b"").hexdigest()
            for key in ("card", "full"):
                text = paths[key].read_text(encoding="utf-8")
                text = re.sub(r'source_sha256: "[0-9a-f]{64}"', f'source_sha256: "{empty}"', text)
                paths[key].write_text(text, encoding="utf-8")
            letter = next(paths["cards"].glob("*L02*"))
            letter.write_text(
                letter.read_text(encoding="utf-8").replace('doc_id: "L02"', 'doc_id: "M01"'),
                encoding="utf-8",
            )
            errors = mod.verify_repository(root=Path(tmp), case_dir=paths["case"])["errors"]
            self.assertTrue(any("empty file" in e for e in errors), errors)
            self.assertTrue(any("related_ids" in e for e in errors), errors)

    def test_detects_forbidden_binary_and_nested_inbox_in_git(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = copy_sample_case(root / "cases/main")
            subprocess.run(["git", "-C", str(root), "init", "-q"], check=True)

            leak_pdf = paths["cards"] / "leaked_scan.pdf"
            leak_pdf.write_bytes(b"%PDF-1.4\n")
            nested_inbox = root / "cases/main/inbox"
            nested_inbox.mkdir(parents=True)
            (nested_inbox / "raw.txt").write_text("temp", encoding="utf-8")

            subprocess.run(
                [
                    "git",
                    "-C",
                    str(root),
                    "add",
                    "-f",
                    "cases/main/cards/leaked_scan.pdf",
                    "cases/main/inbox/raw.txt",
                ],
                check=True,
            )
            res = mod.verify_repository(
                root=root,
                cases_root=root / "cases",
                check_git=True,
            )
            self.assertTrue(
                any("cases/main/cards/leaked_scan.pdf" in e for e in res["errors"]),
                res["errors"],
            )
            self.assertTrue(
                any("cases/main/inbox/raw.txt" in e for e in res["errors"]),
                res["errors"],
            )


if __name__ == "__main__":
    unittest.main()
