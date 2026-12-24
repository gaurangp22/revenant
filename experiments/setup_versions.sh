#!/usr/bin/env bash
# Download Qdrant server binaries and build one Python environment per matching
# qdrant-client version, for experiments/version_study.py.
# Usage: bash experiments/setup_versions.sh <dir>     (Linux x86_64; needs curl and uv)
set -euo pipefail
ROOT=${1:?usage: setup_versions.sh <dir>}
HERE=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$ROOT"
cat > "$ROOT/pairs.txt" <<'EOF'
1.10.1 1.10.1
1.11.5 1.11.3
1.12.6 1.12.2
1.13.6 1.13.3
1.14.1 1.14.3
1.15.5 1.15.1
1.16.3 1.16.2
1.17.0 1.17.1
1.17.1 1.17.1
1.18.0 1.18.0
1.18.1 1.18.0
1.18.2 1.18.0
1.18.3 1.18.0
1.19.0 1.19.1
1.19.1 1.19.1
1.19.2 1.19.1
1.20.3 1.19.1
EOF
# Latest patch of each server minor, and latest qdrant-client of the same minor (checked 2026-10-12).
# 1.19.0 and 1.19.2 are added because the results change between them (no 1.19.0 or 1.19.2 client exists).
while read -r sv cv; do
  if [ ! -x "$ROOT/srv/$sv/qdrant" ]; then
    mkdir -p "$ROOT/srv/$sv"
    curl -sSL -o "$ROOT/srv/$sv/q.tgz" "https://github.com/qdrant/qdrant/releases/download/v$sv/qdrant-x86_64-unknown-linux-gnu.tar.gz"
    tar xzf "$ROOT/srv/$sv/q.tgz" -C "$ROOT/srv/$sv" && rm "$ROOT/srv/$sv/q.tgz"
  fi
  if [ ! -x "$ROOT/venv/$cv/bin/python" ]; then
    uv venv -q "$ROOT/venv/$cv" --python 3.11
    uv pip install -q --python "$ROOT/venv/$cv/bin/python" "qdrant-client==$cv" "numpy>=1.24"
    # --no-deps: the package pins qdrant-client>=1.12; older clients are installed deliberately here
    uv pip install -q --python "$ROOT/venv/$cv/bin/python" --no-deps -e "$HERE"
  fi
  echo "ready: server $sv / client $cv"
done < "$ROOT/pairs.txt"
