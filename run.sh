#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

python3 scripts/normalize.py
python3 scripts/enrich.py
python3 scripts/build_db.py
python3 scripts/export.py

PORT="${PORT:-8787}"
python3 scripts/local_server.py --host 127.0.0.1 --port "$PORT"
