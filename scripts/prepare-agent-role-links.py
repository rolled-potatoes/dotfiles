#!/usr/bin/env python3
"""Prepare links left by earlier installers for file-level GNU Stow ownership."""
import argparse
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def prepare(home, dry_run):
    actions = []
    for provider, pattern in [(".codex", "*.toml"), (".claude", "*.md")]:
        source = ROOT / provider / "agents"
        target = home / provider / "agents"
        if target.parent.is_symlink():
            raise ValueError(f"inspect linked provider directory: {target.parent}")
        if target.is_symlink():
            if target.resolve() != source:
                raise ValueError(f"inspect unrelated agent directory link: {target}")
            actions.append((target, None))
            continue
        for role in sorted(source.glob(pattern)):
            link = target / role.name
            if provider == ".codex":
                if link.is_symlink() and link.resolve() == role:
                    actions.append((link, None))
                elif link.exists() or link.is_symlink():
                    raise ValueError(f"inspect conflicting Codex role file: {link}")
            elif link.is_symlink() and link.resolve() == role and link.readlink().is_absolute():
                actions.append((link, os.path.relpath(role, target)))
    for link, relative in actions:
        print(f"Prepare managed role link: {link}")
        if not dry_run:
            if relative is None:
                link.unlink()
            else:
                # Replace without losing the previous link on a failed operation.
                with TemporaryDirectory(dir=link.parent) as directory:
                    replacement = Path(directory) / link.name
                    replacement.symlink_to(relative)
                    replacement.replace(link)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        prepare(args.home.resolve(), args.dry_run)
    except (OSError, ValueError) as error:
        sys.exit(str(error))
