import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
ROLES = {
    "code_reviewer", "policy_reviewer", "reliability_reviewer", "test_reviewer",
    "tuning_coordinator", "tuning_evans", "tuning_fowler", "tuning_gregg",
    "tuning_implementer", "tuning_kleppmann", "tuning_ousterhout",
}


class AgentRolesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        for provider in (".claude", ".codex", ".gemini"):
            (self.home / provider).mkdir()

    def command(self, *args, success=True):
        result = subprocess.run(
            args, cwd=self.home, env={**os.environ, "HOME": str(self.home)},
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result

    def prepare(self, *args, success=True):
        self.command(sys.executable, SCRIPTS / "prepare-agent-role-links.py",
                     "--home", self.home, *args, success=success)

    def stow(self, provider, success=True):
        self.command("stow", "--restow", "--no-folding", "--dir", ROOT,
                     "--target", self.home / provider, provider, success=success)

    def test_old_install_upgrades_and_preserves_local_settings(self):
        self.command(sys.executable, SCRIPTS / "render-agent-roles.py", "--check")
        codex = self.home / ".codex/agents"
        claude = self.home / ".claude/agents"
        codex.mkdir()
        (codex / "personal.toml").write_text("# personal\n")
        old = codex / "code_reviewer.toml"
        old.symlink_to(ROOT / ".codex/agents/code_reviewer.toml")
        claude.symlink_to(ROOT / ".claude/agents")
        config = self.home / ".codex/config.toml"
        config.write_text(
            '[agents]\nmax_depth = 2\n[agents.personal]\ndescription = "personal"\n'
            '# >>> dotfiles managed codex agents >>>\n[agents.code_reviewer]\n'
            'config_file = "/old/checkout/code_reviewer.toml"\n'
            '# <<< dotfiles managed codex agents <<<\n'
        )
        self.prepare("--dry-run")
        self.assertTrue(old.readlink().is_absolute())
        self.assertTrue(claude.is_symlink())
        for _ in range(2):
            self.prepare()
            self.stow(".claude")
            self.stow(".gemini")
            self.command(sys.executable, SCRIPTS / "configure-codex-agents.py",
                         config, ROOT / ".codex/agents", "0")
        self.assertFalse(claude.is_symlink())
        self.assertFalse(old.is_symlink())
        registered = tomllib.loads(config.read_text())["agents"]
        self.assertEqual(set(registered), ROLES | {"personal", "max_depth"})
        self.assertEqual(registered["max_depth"], 2)
        self.assertEqual(registered["personal"]["description"], "personal")
        self.assertEqual((codex / "personal.toml").read_text(), "# personal\n")
        self.assertEqual(len(list(config.parent.glob("config.toml.dotfiles-backup-*"))), 1)
        gemini = self.home / ".gemini/config/plugins/dotfiles-agents/agents"
        self.assertEqual({p.stem for p in claude.glob("*.md")}, ROLES)
        self.assertEqual({p.stem for p in gemini.glob("*.md")}, ROLES)
        for name in ROLES:
            with self.subTest(name=name):
                self.assertFalse((codex / f"{name}.toml").is_symlink())
                file = ROOT / ".codex/agents" / f"{name}.toml"
                self.assertEqual(registered[name]["config_file"], str(file.resolve()))
                role = tomllib.loads(file.read_text())
                model = {"code_reviewer": "gpt-6.1-terra", "test_reviewer": "gpt-6.1-terra",
                         "reliability_reviewer": "gpt-6.2-astra"}.get(name, "gpt-6.2-sol")
                self.assertEqual(role["model"], model)
                effort = "medium" if name in {"tuning_fowler", "tuning_gregg", "tuning_implementer"} else "high"
                self.assertEqual(role["model_reasoning_effort"], effort)
                self.assertEqual(registered[name]["description"], role["description"])
                markdown = claude / f"{name}.md"
                self.assertTrue(markdown.is_symlink())
                _, fields, body = markdown.read_text().split("---\n", 2)
                metadata = dict(line.split(": ", 1) for line in fields.splitlines())
                self.assertEqual(metadata["name"], name)
                self.assertEqual(json.loads(metadata["description"]), role["description"])
                self.assertEqual((metadata["model"], metadata["effort"]), ("claude-sonnet-5-5", "high"))
                self.assertEqual(metadata["disallowedTools"], "Agent, Task")
                source = (ROOT / "agent-roles" / f"{name}.md").read_text()
                self.assertIn(source, body)
                self.assertIn(source, role["developer_instructions"])
                if name == "tuning_coordinator":
                    self.assertIn("subagent_type", body)
                    self.assertIn("agent_type", role["developer_instructions"])
                gemini_markdown = gemini / f"{name}.md"
                self.assertTrue(gemini_markdown.is_symlink())
                _, g_fields, g_body = gemini_markdown.read_text().split("---\n", 2)
                g_meta = dict(line.split(": ", 1) for line in g_fields.splitlines())
                self.assertEqual(g_meta["name"], name)
                self.assertEqual(json.loads(g_meta["description"]), role["description"])
                self.assertEqual((g_meta["subagent"], g_meta["mainAgent"]), ("true", "false"))
                if name in {"tuning_coordinator", "tuning_implementer"}:
                    self.assertIn("edit_file", g_meta["tools"])
                    self.assertIn("write_file", g_meta["tools"])
                else:
                    self.assertNotIn("edit_file", g_meta["tools"])
                    self.assertNotIn("write_file", g_meta["tools"])
                self.assertIn(source, g_body)
                if name == "tuning_coordinator":
                    self.assertIn("TypeName", g_body)

    def test_unrelated_links_and_personal_files_are_preserved(self):
        codex = self.home / ".codex/agents"
        codex.symlink_to(ROOT / ".codex/agents")
        claude = self.home / ".claude/agents"
        claude.symlink_to(self.home / "elsewhere")
        self.prepare(success=False)
        self.assertTrue(codex.is_symlink())
        self.assertEqual(claude.readlink(), self.home / "elsewhere")
        claude.unlink()
        claude.mkdir()
        personal = claude / "policy_reviewer.md"
        personal.write_text("personal")
        self.prepare()
        self.assertFalse(codex.is_symlink())
        self.stow(".claude", success=False)
        self.assertEqual(personal.read_text(), "personal")


if __name__ == "__main__":
    unittest.main()
