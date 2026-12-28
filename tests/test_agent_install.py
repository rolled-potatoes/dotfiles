import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SHARED_SKILLS = {"go", "workboard-dispatch", "workboard-register", "start-development", "interview-me", "quality-tune", "cleanup-worktree", "report-diagram"}


class AgentInstallTest(unittest.TestCase):
    def install(self, home, *options, check=True):
        return subprocess.run(
            [ROOT / "install.sh", "--agents-only", *options],
            cwd=ROOT, env={**os.environ, "HOME": str(home)},
            capture_output=True, text=True, check=check,
        )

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
                self.assertEqual({p.name for p in (home / provider / "skills").iterdir()}, SHARED_SKILLS)
                for name in SHARED_SKILLS:
                    skill = home / provider / "skills" / name / "SKILL.md"
                    self.assertTrue(skill.samefile(ROOT / "agents/.agents/skills" / name / "SKILL.md"))
            workflow = home / ".agents/references/workflow.md"
            self.assertTrue(workflow.samefile(ROOT / "agents/.agents/references/workflow.md"))
            self.assertTrue((home / ".agents/scripts/worktree-repo-guidance.sh").samefile(
                ROOT / "agents/.agents/scripts/worktree-repo-guidance.sh"
            ))
            self.assertTrue((home / ".agents/scripts/compact-playbook-reminder.sh").samefile(
                ROOT / "agents/.agents/scripts/compact-playbook-reminder.sh"
            ))
            gemini_plugin = home / ".gemini/config/plugins/dotfiles-agents"
            self.assertTrue((home / ".gemini/config/skills.json").samefile(ROOT / ".gemini/config/skills.json"))
            self.assertTrue((gemini_plugin / "plugin.json").samefile(
                ROOT / ".gemini/config/plugins/dotfiles-agents/plugin.json"
            ))
            self.assertTrue((gemini_plugin / "hooks.json").samefile(
                ROOT / ".gemini/config/plugins/dotfiles-agents/hooks.json"
            ))
            self.assertTrue((gemini_plugin / "rules/AGENTS.md").samefile(ROOT / "agents/.agents/AGENTS.md"))
            gemini_mcp = json.loads((home / ".gemini/config/mcp_config.json").read_text())
            self.assertEqual(set(gemini_mcp["mcpServers"]), {"workboard"})
            workflow.unlink()
            result = self.install(home, "--verify-only", check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Missing shared workflow reference", result.stderr)

    def test_retired_links_are_removed_without_removing_personal_skills(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory).resolve()
            for provider in (".agents", ".claude", ".codex"):
                (home / provider / "skills").mkdir(parents=True)
            legacy = home / ".agents/skills/create-prompt"
            source = ROOT / "agents/.agents/skills/create-prompt"
            legacy.symlink_to(os.path.relpath(source, legacy.parent))
            personal = home / "personal-skill"
            personal.mkdir()
            (personal / "SKILL.md").write_text("Personal skill\n")
            custom = home / ".claude/skills/create-prompt"
            custom.symlink_to(personal)
            custom_directory = home / ".codex/skills/create-prompt"
            custom_directory.mkdir()
            (custom_directory / "SKILL.md").write_text("Another personal skill\n")
            unrelated = home / ".agents/skills/personal-notes"
            unrelated.mkdir()
            note = home / ".agents/skills/notes.txt"
            note.write_text("Personal notes\n")

            self.install(home, "--dry-run")
            self.assertTrue(legacy.is_symlink())
            self.assertNotEqual(self.install(home, "--verify-only", check=False).returncode, 0)
            self.assertTrue(legacy.is_symlink())
            self.install(home)
            self.assertFalse(legacy.is_symlink())
            self.assertTrue(custom.is_symlink())
            self.assertTrue(custom_directory.is_dir())
            self.assertTrue(unrelated.is_dir())
            self.assertEqual(note.read_text(), "Personal notes\n")
            self.install(home, "--verify-only")

    def test_broken_skill_link_fails_install_and_verify_without_removal(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            self.install(home)
            for provider in (".agents", ".claude", ".codex"):
                bad_link = home / provider / "skills/personal"
                bad_link.parent.mkdir(exist_ok=True)
                bad_link.symlink_to(home / "absent-skill")
                for options in (("--verify-only",), ()):
                    with self.subTest(provider=provider, options=options):
                        result = self.install(home, *options, check=False)
                        self.assertNotEqual(result.returncode, 0)
                        self.assertIn(str(bad_link / "SKILL.md"), result.stderr)
                        self.assertTrue(bad_link.is_symlink())
                bad_link.unlink()
            skill = home / ".agents/skills/local-skill"
            skill.mkdir()
            entrypoint = skill / "SKILL.md"
            entrypoint.symlink_to(home / "absent-entrypoint.md")
            result = self.install(home, "--verify-only", check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(str(entrypoint), result.stderr)
            self.assertTrue(entrypoint.is_symlink())
            entrypoint.unlink()
            self.install(home, "--verify-only")

    def test_worktree_guidance_hook_modes(self):
        script = ROOT / "agents/.agents/scripts/worktree-repo-guidance.sh"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            worktree = root / "wt"
            (worktree / ".agents/rules").mkdir(parents=True)
            (worktree / ".agents/skills/demo").mkdir(parents=True)
            (worktree / "GEMINI.md").write_text("# Repo Gemini rules\n")
            (worktree / ".agents/rules/style.md").write_text("# Style\n")
            (worktree / ".agents/skills/demo/SKILL.md").write_text(
                "---\nname: demo\ndescription: Demo skill\n---\n"
            )
            artifact_dir = root / "artifacts"
            artifact_dir.mkdir()

            # Non-worktree command emits {} in Gemini PostToolUse mode.
            noop = subprocess.run(
                ["bash", str(script), "--gemini-post-tool"],
                input=json.dumps({
                    "conversationId": "conv-1",
                    "artifactDirectoryPath": str(artifact_dir),
                    "cwd": str(root),
                    "toolCall": {"args": {"CommandLine": "git status"}},
                }),
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(noop.stdout), {})

            # Worktree add captures guidance for the next PreInvocation step.
            post = subprocess.run(
                ["bash", str(script), "--gemini-post-tool"],
                input=json.dumps({
                    "conversationId": "conv-1",
                    "artifactDirectoryPath": str(artifact_dir),
                    "cwd": str(root),
                    "toolCall": {"args": {"CommandLine": f"git worktree add {worktree}"}},
                }),
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(post.stdout), {})

            pre = subprocess.run(
                ["bash", str(script), "--gemini-pre-invocation"],
                input=json.dumps({
                    "conversationId": "conv-1",
                    "artifactDirectoryPath": str(artifact_dir),
                }),
                capture_output=True, text=True, check=True,
            )
            injected = json.loads(pre.stdout)
            message = injected["injectSteps"][0]["systemMessage"]["systemMessage"]
            self.assertIn(str(worktree / "GEMINI.md"), message)
            self.assertIn(str(worktree / ".agents/rules/style.md"), message)
            self.assertIn("demo: Demo skill", message)

            # Pending file is consumed once.
            pre_again = subprocess.run(
                ["bash", str(script), "--gemini-pre-invocation"],
                input=json.dumps({
                    "conversationId": "conv-1",
                    "artifactDirectoryPath": str(artifact_dir),
                }),
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(pre_again.stdout), {})

    def test_compact_reminder_only_for_sessions_that_used_go(self):
        script = ROOT / "agents/.agents/scripts/compact-playbook-reminder.sh"

        def tool_use(**tool_input):
            return {"type": "assistant", "message": {"content": [{"type": "tool_use", "input": tool_input}]}}

        go = "/home/me/.agents/skills/go"
        mention = {"type": "user", "message": {"content": f"{go}/playbooks/fix-bug.md"}}
        with tempfile.TemporaryDirectory() as directory:
            transcript = Path(directory) / "session.jsonl"

            def run(*entries, source="compact"):
                transcript.write_text("".join(
                    json.dumps(entry, separators=(",", ":")) + "\n" for entry in entries
                ))
                output = subprocess.run(
                    ["bash", str(script)], capture_output=True, text=True, check=True,
                    input=json.dumps({"source": source, "transcript_path": str(transcript)}),
                ).stdout
                return json.loads(output)["hookSpecificOutput"]["additionalContext"] if output else ""

            read_two = (
                tool_use(file_path=f"{go}/SKILL.md"),
                tool_use(command=f"cat {go}/playbooks/build-feature.md"),
                tool_use(command=f"cat {go}/playbooks/deliver-changes.md {go}/playbooks/build-feature.md"),
            )
            context = run(mention, *read_two)
            self.assertLess(context.index("build-feature.md"), context.index("deliver-changes.md"))
            self.assertEqual(context.count("build-feature.md"), 1)
            self.assertIn("references/board.md", context)
            self.assertNotIn("fix-bug.md", context)
            self.assertIn("go/SKILL.md", run(tool_use(skill="go")))
            # Mentions in loaded instructions are not evidence that go was used.
            self.assertEqual(run(mention, tool_use(command="git status")), "")
            self.assertEqual(run(*read_two, source="resume"), "")
            transcript.unlink()
            missing = subprocess.run(
                ["bash", str(script)], capture_output=True, text=True, check=True,
                input=json.dumps({"source": "compact", "transcript_path": str(transcript)}),
            )
            self.assertEqual(missing.stdout, "")


if __name__ == "__main__":
    unittest.main()
