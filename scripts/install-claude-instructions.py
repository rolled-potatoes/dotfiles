"""Add the shared instructions to the user's Claude memory file."""

import argparse
import fcntl
import os
import re
import stat
from pathlib import Path


IMPORT = b"@~/.agents/AGENTS.md"


def has_import(content):
    fence = b""
    for line in content.splitlines():
        if line.startswith((b"    ", b"\t")):
            continue
        line = line.strip()
        if fence:
            if line.startswith(fence) and not line.strip(fence[:1]):
                fence = b""
            continue
        marker = re.match(rb"^(`{3,}|~{3,})", line)
        if marker:
            fence = marker[1]
        elif line == IMPORT:
            return True
    return False


def configure(home, dry_run=False, verify=False):
    path = home / ".claude" / "CLAUDE.md"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Expected a regular file at {path}. Existing path preserved.")
    if dry_run or verify:
        present = path.is_file() and has_import(path.read_bytes())
        if verify and not present:
            raise ValueError(f"Missing shared instructions import in {path}")
        if not present:
            print(f"Would add shared instructions import to {path}")
        return

    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(path, flags, 0o600), "a+b") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError(f"Expected a regular file at {path}")
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        content = stream.read()
        if has_import(content):
            return
        newline = b"\r\n" if b"\r\n" in content else b"\n"
        separator = b"" if not content or content.endswith(b"\n") else newline
        addition = separator + IMPORT + newline
        if not has_import(content + addition):
            raise ValueError(f"Close the unfinished Markdown fence in {path} before installing")
        stream.write(addition)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home())
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true")
    modes.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        configure(args.home, args.dry_run, args.verify)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
