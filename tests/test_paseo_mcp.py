import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "configure-paseo-mcp.py"


class PaseoMcpTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.config = self.home / ".codex" / "config.toml"

    def invoke(self, mode, code, *options):
        result = subprocess.run(
            [sys.executable, "-B", str(SCRIPT), mode, *options, "--config", str(self.config)],
            env={"HOME": str(self.home), "PATH": os.defpath},
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        output = result.stdout + result.stderr
        self.assertNotIn("fake-private-value", output)
        return output

    def test_fresh_install_and_repeat(self):
        self.invoke("plan", 0)
        self.invoke("check", 1)
        self.assertFalse(self.config.parent.exists())
        self.invoke("apply", 0)
        stat = self.config.stat()
        self.assertEqual(stat.st_mode & 0o777, 0o600)
        self.assertEqual(tomllib.loads(self.config.read_text()), {"mcp_servers": {
            "notion": {"url": "https://mcp.notion.com/mcp"},
            "atlassian": {"url": "https://mcp.atlassian.com/v2/mcp"},
        }})
        self.invoke("check", 0)
        self.invoke("apply", 0)
        self.assertEqual(self.config.stat().st_ino, stat.st_ino)
        self.assertEqual(self.config.stat().st_mtime_ns, stat.st_mtime_ns)

    def test_preserve_existing_config_and_auth(self):
        self.config.parent.mkdir()
        auth = self.config.with_name("auth.json")
        auth.write_bytes(b'{"fixture":"fake-private-value"}')
        auth_stat = auth.stat()
        original = (
            '# local changes\r\n[apps.example]\r\nenabled = true\r\n'
            '[mcp_servers.notion]\r\nurl = "https://example.invalid/custom"\r\n'
            'enabled = false\r\nhttp_headers = { Fixture = "fake-private-value" }\r\n'
            '[mcp_servers.node_repl]\r\ncommand = "/fixture/bin/node_repl"\r\n'
            '[mcp_servers.gtasks]\r\ncommand = "fixture"'
        ).encode()
        self.config.write_bytes(original)
        self.config.chmod(0o640)
        for mode in ("plan", "apply"):
            output = self.invoke(mode, 0)
            self.assertIn("disabled", output)
            self.assertIn("node_repl: locally configured", output)
            if mode == "plan":
                self.assertEqual(self.config.read_bytes(), original)
        self.assertTrue(self.config.read_bytes().startswith(original))
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o640)
        servers = tomllib.loads(self.config.read_text())["mcp_servers"]
        self.assertEqual(set(servers), {"notion", "atlassian", "node_repl", "gtasks"})
        self.assertEqual(auth.read_bytes(), b'{"fixture":"fake-private-value"}')
        self.assertEqual(auth.stat().st_mtime_ns, auth_stat.st_mtime_ns)
        self.assertEqual(set(self.config.parent.iterdir()), {self.config, auth})

    def test_errors_preserve_input_and_redact_output(self):
        self.config.parent.mkdir()
        for original in ('"fake-private-value" = [', 'mcp_servers = {}',
                         'mcp_servers = "fake-private-value"', 'mcp_servers.notion = 5'):
            with self.subTest(original=original):
                self.config.write_text(original)
                self.invoke("apply", 2)
                self.assertEqual(self.config.read_text(), original)

    def claude(self, mode, code):
        self.config = self.home / ".claude.json"
        return self.invoke(mode, code, "--provider", "claude")

    def test_claude_user_registration(self):
        self.claude("plan", 0)
        self.claude("check", 1)
        self.assertEqual(list(self.home.iterdir()), [])
        self.claude("apply", 0)
        expected = {
            "notion": {"type": "http", "url": "https://mcp.notion.com/mcp"},
            "atlassian": {"type": "http", "url": "https://mcp.atlassian.com/v2/mcp"},
        }
        self.assertEqual(json.loads(self.config.read_text()), {"mcpServers": expected})
        original = self.config.stat()
        self.assertEqual(original.st_mode & 0o777, 0o600)
        self.claude("apply", 0)
        self.claude("check", 0)
        self.assertEqual(self.config.stat().st_mtime_ns, original.st_mtime_ns)
        self.assertEqual(list(self.home.iterdir()), [self.config])

    def test_claude_preserves_project_scopes_and_user_credentials(self):
        config = self.home / ".claude.json"
        project = {"mcpServers": {"atlassian": {"command": "fixture-local"}}}
        notion = {"type": "sse", "url": "https://example.invalid/custom",
                  "headers": {"Fixture": "fake-private-value"}}
        node = {"command": "/fixture/node_repl"}
        before = {"projects": {"fixture": project},
                  "mcpServers": {"notion": notion, "node_repl": node},
                  "account": {"fixture": "fake-private-value"}}
        original = json.dumps(before).encode()
        config.write_bytes(original)
        config.chmod(0o640)
        self.claude("plan", 0)
        self.assertEqual(config.read_bytes(), original)
        self.assertIn("node_repl: locally configured", self.claude("apply", 0))
        before["mcpServers"]["atlassian"] = {"type": "http", "url": "https://mcp.atlassian.com/v2/mcp"}
        self.assertEqual(json.loads(config.read_bytes()), before)
        self.assertEqual(config.stat().st_mode & 0o777, 0o640)
        self.assertEqual(list(self.home.iterdir()), [config])

    def test_claude_missing_or_empty_user_table(self):
        config = self.home / ".claude.json"
        for original in ('{"projects":{},"n":0.123456789012345678901}',
                         '{"projects":{},"mcpServers": {  },"n":0.123456789012345678901}'):
            config.write_text(original)
            self.claude("apply", 0)
            self.assertIn('"n":0.123456789012345678901', config.read_text())
            self.assertEqual(set(json.loads(config.read_text())["mcpServers"]), {"notion", "atlassian"})

    def test_claude_invalid_config_is_preserved(self):
        config = self.home / ".claude.json"
        for original in ('', '[]', '{"x":NaN}', '{"mcpServers":null}', '{"mcpServers":{"notion":5}}',
                         '{"fake-private-value"', '{"fake-private-value":0,"fake-private-value":1}'):
            config.write_text(original)
            for mode in ("plan", "apply", "check"):
                self.claude(mode, 2)
                self.assertEqual(config.read_text(), original)

    def test_symlink_is_preserved(self):
        self.config.parent.mkdir()
        target = self.home / "original"
        target.write_bytes(b"# fixture")
        self.config.symlink_to(target)
        self.invoke("apply", 2)
        self.assertTrue(self.config.is_symlink())
        self.assertEqual(target.read_bytes(), b"# fixture")

    def gemini(self, mode, code):
        self.config = self.home / ".gemini" / "config" / "mcp_config.json"
        return self.invoke(mode, code, "--provider", "gemini")

    def test_gemini_workboard_only_and_empty_file(self):
        self.config = self.home / ".gemini" / "config" / "mcp_config.json"
        self.config.parent.mkdir(parents=True)
        self.config.write_bytes(b"")
        self.config.chmod(0o640)
        self.gemini("plan", 0)
        self.gemini("check", 1)
        self.assertEqual(self.config.read_bytes(), b"")
        self.gemini("apply", 0)
        expected = {
            "mcpServers": {
                "workboard": {
                    "command": str(self.home / ".local" / "bin" / "workboard"),
                    "args": ["mcp"],
                }
            }
        }
        self.assertEqual(json.loads(self.config.read_text()), expected)
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o640)
        self.gemini("check", 0)
        stat = self.config.stat()
        self.gemini("apply", 0)
        self.assertEqual(self.config.stat().st_mtime_ns, stat.st_mtime_ns)

    def test_gemini_preserves_existing_servers_and_skips_remote_defaults(self):
        self.config = self.home / ".gemini" / "config" / "mcp_config.json"
        self.config.parent.mkdir(parents=True)
        existing = {"mcpServers": {"custom": {"command": "echo", "args": ["ok"]}}}
        self.config.write_text(json.dumps(existing))
        output = self.gemini("apply", 0)
        self.assertNotIn("notion", output)
        self.assertNotIn("atlassian", output)
        self.assertNotIn("node_repl", output)
        data = json.loads(self.config.read_text())
        self.assertEqual(set(data["mcpServers"]), {"custom", "workboard"})
        self.assertEqual(data["mcpServers"]["custom"], existing["mcpServers"]["custom"])


if __name__ == "__main__":
    unittest.main()
