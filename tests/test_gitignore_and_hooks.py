"""Security regression tests for `.gitignore` and `.githooks/pre-commit`."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
HOOK_SRC = REPO_ROOT / ".githooks/pre-commit"


def run_git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=check,
        capture_output=True,
        text=True,
    )


class TestGitignoreAndHooks(unittest.TestCase):
    def test_gitignore_blocks_case_binaries_inbox_dist_and_secrets(self) -> None:
        must_ignore = [
            "inbox/2026-05-14_M42_Decision.pdf",
            "cases/main/inbox/2026-05-14_M42_Decision.pdf",
            "cases/appeal-01/inbox/scan.png",
            "cases/main/cards/leaked.pdf",
            "cases/main/sources_md/scan.png",
            "docs/architecture-blueprint.pdf",
            "dist/architecture-blueprint-en.pdf",
            "leaked.pdf",
            "scan.png",
            "photo.heic",
            "recording.m4a",
            "spreadsheet.xlsx",
            ".env",
            ".env.local",
            "assets/.env",
            "assets/.DS_Store",
            "assets/private.key",
            "assets/cert.pem",
            "credentials.json",
            "token.json",
        ]
        for path in must_ignore:
            proc = run_git(REPO_ROOT, "check-ignore", path, check=False)
            self.assertEqual(
                proc.returncode,
                0,
                msg=f"Expected `.gitignore` to IGNORE `{path}`, but it was not ignored",
            )

        must_allow = [
            "assets/social/og-social-preview-dark.png",
            "presentations/fonts/NotoSans-Regular.woff2",
            "cases/main/cards/2026-05-14_M42_Decision.md",
            "cases/main/sources_md/2026-05-14_M42_Decision.full.md",
            "cases/main/CASE_PROFILE.md",
        ]
        for path in must_allow:
            proc = run_git(REPO_ROOT, "check-ignore", path, check=False)
            self.assertNotEqual(
                proc.returncode,
                0,
                msg=f"Expected `.gitignore` to ALLOW `{path}`, but it was ignored: {proc.stdout}",
            )

    def _init_temp_repo_with_hook(
        self, tmp_path: Path, keep_assets_rule: bool = True
    ) -> Path:
        run_git(tmp_path, "init", "-q")
        run_git(tmp_path, "config", "user.email", "test@example.com")
        run_git(tmp_path, "config", "user.name", "Test User")

        gi_text = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        if not keep_assets_rule:
            gi_text = (
                "\n".join(ln for ln in gi_text.splitlines() if ln.strip() != "!assets/**")
                + "\n"
            )
        (tmp_path / ".gitignore").write_text(gi_text, encoding="utf-8")

        hooks_dir = tmp_path / ".githooks"
        hooks_dir.mkdir()
        hook_dst = hooks_dir / "pre-commit"
        shutil.copy2(HOOK_SRC, hook_dst)
        os.chmod(hook_dst, os.stat(hook_dst).st_mode | stat.S_IEXEC)
        run_git(tmp_path, "config", "core.hooksPath", ".githooks")
        return tmp_path

    def test_pre_commit_blocks_forced_binaries_nested_inbox_and_secrets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._init_temp_repo_with_hook(Path(tmp), keep_assets_rule=True)

            # 1. Clean Markdown commit passes
            (repo / "notes.md").write_text("# Clean Note\n", encoding="utf-8")
            run_git(repo, "add", "notes.md")
            ok = run_git(repo, "commit", "-m", "clean markdown", check=False)
            self.assertEqual(ok.returncode, 0, msg=ok.stderr)

            # 2. Forced nested cases/<slug>/inbox/ file is blocked
            (repo / "cases/main/inbox").mkdir(parents=True)
            (repo / "cases/main/inbox/raw.pdf").write_bytes(b"%PDF-1.4\n")
            run_git(repo, "add", "-f", "cases/main/inbox/raw.pdf")
            blocked_inbox = run_git(repo, "commit", "-m", "leak inbox", check=False)
            self.assertNotEqual(blocked_inbox.returncode, 0)
            self.assertIn("inbox/", blocked_inbox.stderr)
            run_git(repo, "reset", "-q", "HEAD", "--", "cases/main/inbox/raw.pdf")

            # 3. Forced case PDF inside cases/<slug>/cards/ is blocked
            (repo / "cases/main/cards").mkdir(parents=True)
            (repo / "cases/main/cards/order.pdf").write_bytes(b"%PDF-1.4\n")
            run_git(repo, "add", "-f", "cases/main/cards/order.pdf")
            blocked_pdf = run_git(repo, "commit", "-m", "leak case pdf", check=False)
            self.assertNotEqual(blocked_pdf.returncode, 0)
            self.assertIn("Blocked binary file", blocked_pdf.stderr)
            run_git(repo, "reset", "-q", "HEAD", "--", "cases/main/cards/order.pdf")

            # 4. Secret content (private key marker) inside a markdown file is blocked
            fake_key = "-----BEGIN RSA " + "PRIVATE KEY-----\nMIIE...\n"
            (repo / "leak_key.md").write_text(fake_key, encoding="utf-8")
            run_git(repo, "add", "leak_key.md")
            blocked_key = run_git(repo, "commit", "-m", "leak key", check=False)
            self.assertNotEqual(blocked_key.returncode, 0)
            self.assertIn("Private Key", blocked_key.stderr)
            run_git(repo, "reset", "-q", "HEAD", "--", "leak_key.md")

            # 5. Secret file inside assets/ is still blocked
            (repo / "assets").mkdir()
            (repo / "assets/.env").write_text("SECRET=1\n", encoding="utf-8")
            run_git(repo, "add", "-f", "assets/.env")
            blocked_env = run_git(repo, "commit", "-m", "leak env", check=False)
            self.assertNotEqual(blocked_env.returncode, 0)
            self.assertIn("Blocked secret", blocked_env.stderr)

    def test_pre_commit_blocks_assets_png_when_assets_rule_removed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = self._init_temp_repo_with_hook(Path(tmp), keep_assets_rule=False)
            (repo / "assets").mkdir()
            (repo / "assets/case_photo.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            run_git(repo, "add", "-f", "assets/case_photo.png")
            blocked = run_git(repo, "commit", "-m", "private repo asset leak", check=False)
            self.assertNotEqual(blocked.returncode, 0)
            self.assertIn("Blocked binary file", blocked.stderr)


if __name__ == "__main__":
    unittest.main()
