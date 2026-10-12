#!/usr/bin/env bash
# Double-click or run ./run_demo.sh  (macOS / Linux)
set -e
cd "$(dirname "$0")"
if [ ! -f .venv/installed.ok ]; then
  echo "First run: creating a Python environment and installing (1-2 minutes)..."
  python3 -m venv .venv
  .venv/bin/pip install --quiet -e ".[dev]"
  touch .venv/installed.ok
fi
MODE=""
if docker info >/dev/null 2>&1; then
  echo "Starting the Qdrant database (docker compose up -d)..."
  docker compose up -d
else
  echo "Docker is not running, so steps 3 and 4 (real database) are skipped."
  MODE="--offline"
fi
.venv/bin/python scripts/demo.py $MODE "$@"
