import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "scripts/install-claude-instructions.py"
IMPORT = b"@~/.agents/AGENTS.md"


class GlobalInstructionsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.claude = self.home / ".claude" / "CLAUDE.md"

    def run_command(self, *args, check=True):
        return subprocess.run(
            args, env={**os.environ, "HOME": str(self.home)}, check=check,
            capture_output=True, text=True,
        )

    def install(self, *args, check=True):
        return self.run_command(sys.executable, INSTALL, *args, check=check)

    def test_stow_migration_and_repeat_install(self):
        agents = self.home / ".agents"
        codex = self.home / ".codex"
        agents.mkdir()
        codex.mkdir()
        # Recreate links written by the old installer, including the old Codex target.
        for directory, source in [(agents, "agents/.agents"), (codex, ".codex")]:
            link = directory / "AGENTS.md"
            link.symlink_to(os.path.relpath(ROOT / source / link.name, directory))
        for _ in range(2):
            self.run_command("stow", "--restow", "-d", ROOT, "-t", self.home, "agents")
            self.run_command("stow", "--restow", "--no-folding", "-d", ROOT, "-t", codex, ".codex")
            for path in [agents / "AGENTS.md", codex / "AGENTS.md"]:
                self.assertTrue(path.is_symlink())
                self.assertTrue(path.samefile(ROOT / "agents/.agents/AGENTS.md"))

    def test_fresh_install_dry_run_and_verify(self):
        self.install("--dry-run")
        self.assertFalse(self.claude.parent.exists())
        self.assertNotEqual(self.install("--verify", check=False).returncode, 0)
        self.install()
        self.assertEqual(self.claude.read_bytes(), IMPORT + b"\n")
        self.install("--verify")

    def test_existing_claude_content_and_permissions(self):
        self.claude.parent.mkdir()
        original = b"# Local\r\n```text\r\n" + IMPORT + b"\r\n```"
        self.claude.write_bytes(original)
        self.claude.chmod(0o640)
        self.install("--dry-run")
        self.assertEqual(self.claude.read_bytes(), original)
        self.install()
        first = self.claude.stat()
        self.install()
        self.assertEqual(self.claude.read_bytes(), original + b"\r\n" + IMPORT + b"\r\n")
        self.assertEqual(self.claude.stat().st_mtime_ns, first.st_mtime_ns)
        self.assertEqual(self.claude.stat().st_mode & 0o777, 0o640)
        self.install("--verify")

    def test_existing_import_and_foreign_link(self):
        self.claude.parent.mkdir()
        original = IMPORT + b"\n# My rules"
        self.claude.write_bytes(original)
        self.install()
        self.assertEqual(self.claude.read_bytes(), original)
        other = self.home / "personal.md"
        self.claude.rename(other)
        self.claude.symlink_to(other)
        self.assertNotEqual(self.install(check=False).returncode, 0)
        self.assertTrue(self.claude.is_symlink())
        self.assertEqual(other.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
