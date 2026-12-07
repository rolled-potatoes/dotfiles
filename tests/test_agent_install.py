import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class AgentInstallTest(unittest.TestCase):
    def test_focused_install_and_verification(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)

            def run(*options):
                subprocess.run(
                    [ROOT / "install.sh", "--agents-only", *options],
                    cwd=ROOT, env={**os.environ, "HOME": directory},
                    capture_output=True, text=True, check=True,
                )

            def snapshot():
                return {
                    path: path.readlink() if path.is_symlink() else hashlib.sha256(path.read_bytes()).digest()
                    for path in home.rglob("*") if path.is_file() or path.is_symlink()
                }

            run("--dry-run")
            self.assertEqual(list(home.iterdir()), [])
            run()
            installed = snapshot()
            run("--verify-only")
            run()
            self.assertEqual(snapshot(), installed)
            for provider in [".agents", ".claude"]:
                skill = home / provider / "skills/workboard-dispatch/SKILL.md"
                self.assertTrue(skill.samefile(ROOT / "agents/.agents/skills/workboard-dispatch/SKILL.md"))
            self.assertEqual({p.name for p in (home / ".agents/skills").iterdir()}, {"workboard-dispatch"})
            self.assertFalse((home / ".local/share/work-goals").exists())


if __name__ == "__main__":
    unittest.main()
