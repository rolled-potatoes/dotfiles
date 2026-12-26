#!/usr/bin/env python3
"""Render the versioned provider files. --check is read-only and needs no HOME."""
import argparse
import json
from pathlib import Path
import sys
import tomllib

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "agent-roles"


def quote(value):
    # JSON strings are valid YAML scalars and TOML basic strings for role metadata.
    return json.dumps(value, ensure_ascii=False)


def outputs():
    mapping = tomllib.loads((SOURCE / "providers.toml").read_text(encoding="utf-8"))
    if set(mapping["roles"]) != {p.stem for p in SOURCE.glob("*.md")}:
        raise ValueError("role instructions and provider mapping disagree")
    gemini_cfg = mapping["gemini"]
    gemini_write_roles = set(gemini_cfg["write_roles"])
    for name, role in mapping["roles"].items():
        body = (SOURCE / f"{name}.md").read_text(encoding="utf-8")
        codex_body = body
        claude_body = body
        gemini_body = body
        if name == "tuning_coordinator":
            codex_body += "\n" + mapping["delegation"]["codex"]["coordinator"] + "\n"
            claude_body += "\n" + mapping["delegation"]["claude"]["coordinator"] + "\n"
            gemini_body += "\n" + mapping["delegation"]["gemini"]["coordinator"] + "\n"
        description = quote(role["description"])
        # Keep the original multiline layout and installed source paths.
        codex = (
            f"name = {quote(name)}\ndescription = {description}\n"
            f"model = {quote(role['codex_model'])}\n"
            f"model_reasoning_effort = {quote(role['codex_effort'])}\n"
            f'developer_instructions = """\n{codex_body}"""\n'
        )
        if tomllib.loads(codex)["developer_instructions"] != codex_body:
            raise ValueError(f"{name}: instructions changed while rendering TOML")
        yield ROOT / ".codex/agents" / f"{name}.toml", codex
        claude = (
            f"---\nname: {name}\ndescription: {description}\n"
            f"model: {mapping['claude']['model']}\neffort: {mapping['claude']['effort']}\ndisallowedTools: Agent, Task\n---\n\n{claude_body}"
        )
        yield ROOT / ".claude/agents" / f"{name}.md", claude
        gemini_tools = gemini_cfg["write_tools"] if name in gemini_write_roles else gemini_cfg["read_only_tools"]
        gemini_tools_str = ", ".join(gemini_tools)
        gemini = (
            f"---\nname: {name}\ndescription: {description}\n"
            f"subagent: true\nmainAgent: false\ntools: [{gemini_tools_str}]\n---\n\n{gemini_body}"
        )
        yield ROOT / ".gemini/config/plugins/dotfiles-agents/agents" / f"{name}.md", gemini


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if a provider file is stale")
    args = parser.parse_args()
    files = dict(outputs())
    for directory, pattern in [
        (ROOT / ".codex/agents", "*.toml"),
        (ROOT / ".claude/agents", "*.md"),
        (ROOT / ".gemini/config/plugins/dotfiles-agents/agents", "*.md"),
    ]:
        extra = set(directory.glob(pattern)) - files.keys()
        if extra:
            sys.exit("Unmapped provider files: " + ", ".join(map(str, sorted(extra))))
    for path, content in files.items():
        if path.exists() and path.read_text(encoding="utf-8") == content:
            continue
        if args.check:
            sys.exit(f"Regenerate {path} with {Path(__file__).name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    main()
