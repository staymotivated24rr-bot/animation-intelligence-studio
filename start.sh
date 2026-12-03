#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
test -x .venv/bin/python || python3 -m venv .venv
hash="$(sha256sum requirements.txt | cut -d ' ' -f 1)"
if [[ ! -f .venv/studio-requirements.sha256 || "$(cat .venv/studio-requirements.sha256)" != "$hash" ]]; then
  .venv/bin/python -m pip install -r requirements.txt
  printf '%s\n' "$hash" > .venv/studio-requirements.sha256
fi
command -v ffprobe >/dev/null || test -x node_modules/@ffprobe-installer/linux-x64/ffprobe || npm ci --ignore-scripts
.venv/bin/python -m studio.bootstrap
exec .venv/bin/python -m uvicorn studio.app:app --host 127.0.0.1 --port 8765
