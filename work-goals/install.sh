#!/bin/sh
set -eu
source_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target="$HOME/.local/share/work-goals"
mkdir -p "$target/shared"
for file in goals.py GUIDE.md index.client.tsx index.server.ts shared/rpc.ts paseo-plugin.json package.json; do
  install -m 644 "$source_dir/$file" "$target/$file"
done
if paseo plugin ls --json | python3 -c 'import sys,json;sys.exit(not any(p["id"]=="work-goals" for p in json.load(sys.stdin)))'; then
  paseo plugin reload work-goals
else
  paseo plugin install "$target"
fi
