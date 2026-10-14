#!/usr/bin/env bash
# Live dashboard (macOS / Linux): ./run_dashboard.sh
set -e
cd "$(dirname "$0")"
if [ ! -f .venv/installed.ok ]; then
  python3 -m venv .venv && .venv/bin/pip install --quiet -e ".[dev]" && touch .venv/installed.ok
fi
if docker info >/dev/null 2>&1; then docker compose up -d; else echo "Docker not running: live Qdrant demos will be offline."; fi
.venv/bin/python scripts/dashboard.py "$@"
