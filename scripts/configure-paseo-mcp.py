#!/usr/bin/env python3
"""Configure portable MCP servers for Codex, Claude Code, and Gemini (Antigravity)."""

import argparse
import json
import os
import re
from pathlib import Path
import stat
import sys
import tempfile
import tomllib

DEFAULTS = Path(__file__).resolve().parents[1] / "mcp" / "codex-remote-servers.toml"


def unique_object(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate keys in JSON MCP configuration")
    return result


def reject_constant(_value):
    raise ValueError("invalid numeric constant in JSON MCP config")


def add_json_servers(source, document, additions):
    # Insert into the original object so unrelated values retain their exact JSON representation.
    if "mcpServers" in document:
        decoder = json.JSONDecoder()
        whitespace = re.compile(r"[ \t\r\n]*")
        index = source.index("{") + 1
        for key in document:
            start = whitespace.match(source, index).end()
            _, index = decoder.raw_decode(source, start)
            index = source.index(":", index) + 1
            start = whitespace.match(source, index).end()
            _, index = decoder.raw_decode(source, start)
            if key == "mcpServers":
                break
            index = source.index(",", index) + 1
        position = index - 1
        existing = document["mcpServers"]
        entries = additions
    else:
        entries = {"mcpServers": additions}
        position = source.rindex("}")
        existing = document
    content = json.dumps(entries, indent=2)[1:-1]
    return (source[:position] + ("," if existing else "") + content + source[position:]).encode()


def gemini_defaults():
    return {
        "workboard": {
            "command": str(Path.home() / ".local" / "bin" / "workboard"),
            "args": ["mcp"],
        }
    }


def configure(config, mode, provider):
    if config.is_symlink() or (config.exists() and not config.is_file()):
        raise ValueError("expected a regular config file")
    exists = config.exists()
    original = config.read_bytes() if exists else b""
    if provider in ("claude", "gemini"):
        empty_gemini = provider == "gemini" and not original.strip()
        source = "{}\n" if (not exists or empty_gemini) else original.decode()
        document = json.loads(source, object_pairs_hook=unique_object, parse_constant=reject_constant)
        if not isinstance(document, dict):
            raise ValueError(f"{provider} MCP config must be an object")
        servers = document.get("mcpServers", {})
    else:
        servers = tomllib.loads(original.decode()).get("mcp_servers", {})
    if not isinstance(servers, dict):
        raise ValueError("expected an MCP server mapping")

    if provider == "gemini":
        defaults = gemini_defaults()
    else:
        defaults = tomllib.loads(DEFAULTS.read_text(encoding="utf-8"))["mcp_servers"]

    additions = {}
    for name, default in defaults.items():
        if name in servers:
            if not isinstance(servers[name], dict):
                raise ValueError(f"{name} must be a table")
            status = "existing local configuration"
            disabled = servers[name].get("disabled") is True if provider == "gemini" else servers[name].get("enabled") is False
            if disabled:
                status += " (disabled)"
            print(f"{name}: {status}")
        else:
            if provider == "gemini":
                additions[name] = default
            elif provider == "claude":
                additions[name] = {"type": "http", "url": default["url"]}
            else:
                additions[name] = default["url"]
            print(f"{name}: missing")
    if provider != "gemini":
        print("node_repl:", "locally configured" if "node_repl" in servers else "not configured",
              "(host runtime required)")
    if not additions:
        return 0

    if provider in ("claude", "gemini"):
        updated = add_json_servers(source, document, additions)
    else:
        blocks = [f'[mcp_servers.{name}]\nurl = "{url}"\n' for name, url in additions.items()]
        updated = original + (b"\n\n" if original else b"") + "\n".join(blocks).encode()
        try:
            tomllib.loads(updated.decode())
        except tomllib.TOMLDecodeError:
            raise ValueError("existing MCP table layout requires manual reconciliation") from None
    if mode != "apply":
        return int(mode == "check")

    config.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(dir=config.parent)
    temporary = Path(filename)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(updated)
        if exists:
            if config.is_symlink() or config.read_bytes() != original:
                raise ValueError("config changed during installation")
            os.chmod(temporary, stat.S_IMODE(config.stat().st_mode) & 0o777)
            os.replace(temporary, config)
        else:
            os.link(temporary, config)
    finally:
        temporary.unlink(missing_ok=True)
    print("Added missing MCP registrations")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "apply", "check"))
    parser.add_argument("--provider", choices=("codex", "claude", "gemini"), default="codex")
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    try:
        return configure(args.config, args.mode, args.provider)
    except (tomllib.TOMLDecodeError, json.JSONDecodeError, UnicodeError):
        print("Invalid configuration syntax or encoding", file=sys.stderr)
    except OSError:
        print("Could not read or update MCP configuration", file=sys.stderr)
    except ValueError as error:
        print(error, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
