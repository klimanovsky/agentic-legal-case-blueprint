"""Unit tests for `.agents/skills/repo-audit/scripts/verify_repo.py`."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / ".agents/skills/repo-audit/scripts/verify_repo.py"


def load_module():
    spec = importlib.util.spec_from_file_location("verify_repo", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


def copy_sample_case(dest: Path) -> dict[str, Path]:
    shutil.copytree(REPO_ROOT / "examples/docs", dest / "docs")
    shutil.copytree(REPO_ROOT / "examples/sources_md", dest / "sources_md")
    # Adjust example paths inside the isolated temp root so they point to local sources_md/
    card = dest / "docs/2026-01-15_M01_Sample_Discovery_Order.md"
    card.write_text(
        card.read_text(encoding="utf-8").replace("examples/sources_md/", "sources_md/"),
        encoding="utf-8",
    )
    reg = dest / "registry.csv"
    reg.write_text(
        (REPO_ROOT / "examples/registry.csv")
        .read_text(encoding="utf-8")
        .replace("examples/docs/", "docs/")
        .replace("examples/sources_md/", "sources_md/"),
        encoding="utf-8",
    )
    timeline = dest / "TIMELINE.md"
    shutil.copy2(REPO_ROOT / "examples/TIMELINE.md", timeline)
    return {
        "root": dest,
        "docs": dest / "docs",
        "sources": dest / "sources_md",
        "registry": reg,
        "timeline": timeline,
        "card": card,
        "full": dest / "sources_md/2026-01-15_M01_Sample_Discovery_Order.full.md",
    }


class TestVerifyRepo(unittest.TestCase):
    def test_examples_pass_with_and_without_pyyaml(self) -> None:
        mod = load_module()
        kwargs = {
            "root": REPO_ROOT,
            "docs_dir": REPO_ROOT / "examples/docs",
            "sources_dir": REPO_ROOT / "examples/sources_md",
            "registry_path": REPO_ROOT / "examples/registry.csv",
            "timeline_path": REPO_ROOT / "examples/TIMELINE.md",
        }
        res_native = mod.verify_repository(**kwargs)
        self.assertEqual(res_native["errors"], [])
        self.assertEqual(res_native["stats"]["cards_checked"], 1)
        self.assertEqual(res_native["stats"]["quotes_checked"], 3)

        with mock.patch.object(mod, "yaml", None):
            res_fallback = mod.verify_repository(**kwargs)
        self.assertEqual(res_fallback["errors"], [])
        self.assertEqual(res_fallback["stats"]["quotes_checked"], 3)

    def test_root_repo_git_check_passes_with_template_assets(self) -> None:
        mod = load_module()
        res = mod.verify_repository(
            root=REPO_ROOT,
            docs_dir=REPO_ROOT / "docs",
            sources_dir=REPO_ROOT / "sources_md",
            registry_path=REPO_ROOT / "registry.csv",
            timeline_path=REPO_ROOT / "TIMELINE.md",
            check_git=True,
            allow_template_assets=True,
        )
        self.assertEqual(res["errors"], [])
        self.assertGreater(res["stats"]["git_files_checked"], 10)

    def test_detects_autocorrected_typo_in_verbatim_quote(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp))
            # Corrupt verbatim quote by "fixing" the source typo tweny -> twenty
            paths["card"].write_text(
                paths["card"].read_text(encoding="utf-8").replace("tweny (20)", "twenty (20)"),
                encoding="utf-8",
            )
            res = mod.verify_repository(
                root=paths["root"],
                docs_dir=paths["docs"],
                sources_dir=paths["sources"],
                registry_path=paths["registry"],
                timeline_path=paths["timeline"],
            )
            self.assertTrue(any("Verbatim quote mismatch" in e for e in res["errors"]), res["errors"])

    def test_detects_wrong_physical_page_citation(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp))
            # Cite p. 1 instead of p. 2 for the tweny quote
            card_text = paths["card"].read_text(encoding="utf-8")
            card_text = card_text.replace(
                '> "Any confidentiality designations shall be submitted jointly no later than tweny (20) days from the date of service of this Order."\n> — **(M01, p. 2)**',
                '> "Any confidentiality designations shall be submitted jointly no later than tweny (20) days from the date of service of this Order."\n> — **(M01, p. 1)**',
            )
            paths["card"].write_text(card_text, encoding="utf-8")
            res = mod.verify_repository(
                root=paths["root"],
                docs_dir=paths["docs"],
                sources_dir=paths["sources"],
                registry_path=paths["registry"],
                timeline_path=paths["timeline"],
            )
            self.assertTrue(
                any("found on physical page(s) [2] instead" in e for e in res["errors"]),
                res["errors"],
            )

    def test_detects_missing_page_anchor(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp))
            paths["full"].write_text(
                paths["full"].read_text(encoding="utf-8").replace("<!-- page: 2 -->", ""),
                encoding="utf-8",
            )
            res = mod.verify_repository(
                root=paths["root"],
                docs_dir=paths["docs"],
                sources_dir=paths["sources"],
                registry_path=paths["registry"],
                timeline_path=paths["timeline"],
            )
            self.assertTrue(any("Physical page anchors" in e for e in res["errors"]), res["errors"])

    def test_detects_unrecorded_illegible_and_accepts_human_verification_note(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp))
            # Remove page 2 from illegible_pages without noting human verification
            card_text = paths["card"].read_text(encoding="utf-8").replace(
                "illegible_pages:\n  - 2", "illegible_pages: []"
            )
            paths["card"].write_text(card_text, encoding="utf-8")

            res_fail = mod.verify_repository(
                root=paths["root"],
                docs_dir=paths["docs"],
                sources_dir=paths["sources"],
                registry_path=paths["registry"],
                timeline_path=paths["timeline"],
            )
            self.assertTrue(any("[ILLEGIBLE]" in e for e in res_fail["errors"]), res_fail["errors"])

            # Now record human verification note per AGENTS.md protocol
            card_text += "\n- Verified by human on 2026-01-20 against Google Drive original (page 2): Courtroom 4B.\n"
            paths["card"].write_text(card_text, encoding="utf-8")
            res_pass = mod.verify_repository(
                root=paths["root"],
                docs_dir=paths["docs"],
                sources_dir=paths["sources"],
                registry_path=paths["registry"],
                timeline_path=paths["timeline"],
            )
            self.assertEqual(res_pass["errors"], [])

    def test_detects_registry_and_timeline_desync_and_bad_date(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp))
            paths["registry"].write_text(
                "doc_id,date,type,party,status,title,card_path,full_md_path,drive_url\n",
                encoding="utf-8",
            )
            paths["timeline"].write_text("# Empty Timeline\n", encoding="utf-8")
            paths["card"].write_text(
                paths["card"].read_text(encoding="utf-8").replace('date: "2026-01-15"', 'date: "15/01/2026"'),
                encoding="utf-8",
            )
            res = mod.verify_repository(
                root=paths["root"],
                docs_dir=paths["docs"],
                sources_dir=paths["sources"],
                registry_path=paths["registry"],
                timeline_path=paths["timeline"],
            )
            self.assertTrue(any("Invalid ISO date" in e for e in res["errors"]), res["errors"])
            self.assertTrue(any("[registry]" in e for e in res["errors"]), res["errors"])
            self.assertTrue(any("[timeline]" in e for e in res["errors"]), res["errors"])

    def test_detects_forbidden_binary_tracked_in_git(self) -> None:
        mod = load_module()
        with tempfile.TemporaryDirectory() as tmp:
            paths = copy_sample_case(Path(tmp))
            subprocess.run(["git", "-C", str(paths["root"]), "init", "-q"], check=True)
            leak = paths["root"] / "docs/leaked_scan.pdf"
            leak.write_bytes(b"%PDF-1.4\n")
            subprocess.run(
                ["git", "-C", str(paths["root"]), "add", "-f", "docs/leaked_scan.pdf"],
                check=True,
            )
            res = mod.verify_repository(
                root=paths["root"],
                docs_dir=paths["docs"],
                sources_dir=paths["sources"],
                registry_path=paths["registry"],
                timeline_path=paths["timeline"],
                check_git=True,
                allow_template_assets=False,
            )
            self.assertTrue(
                any("Forbidden binary file tracked in Git: docs/leaked_scan.pdf" in e for e in res["errors"]),
                res["errors"],
            )


if __name__ == "__main__":
    unittest.main()
