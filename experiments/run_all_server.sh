#!/usr/bin/env bash
# All server experiments of the paper, run one after another (they are timing-sensitive,
# so never run two at once). Needs: bash experiments/setup_versions.sh <ROOT>.
# Usage: bash experiments/run_all_server.sh <ROOT>       (about 3 hours on 2 vCPUs)
set -euo pipefail
ROOT=${1:?usage: run_all_server.sh <dir from setup_versions.sh>}
HERE=$(cd "$(dirname "$0")/.." && pwd); cd "$HERE"
PY=${PY:-.venv/bin/python}
# RQ5: every release with its own client, then without the rebuild operation
$PY experiments/version_study.py --root "$ROOT" --out results/versions
$PY experiments/version_study.py --root "$ROOT" --out results/versions_no_rebuild --disable-ops rebuild
# RQ5: release bisection with one client
$PY experiments/version_study.py --root "$ROOT" --out results/bisect_fixed_client --client-python "$PY" \
    --servers 1.17.0 1.17.1 1.18.0 1.18.1 1.18.2 1.18.3 1.19.0 1.19.1 1.19.2
# RQ5: ablations and minimisation on the last affected release
(cd experiments && ../$PY real_bug_study.py --root "$ROOT" --server 1.19.0 --client-python "$HERE/$PY" --out ../results/real_bug)
# RQ6: current release, three distances, then crash-restart
for D in Dot Cosine Euclid; do
  $PY -m veccontract --server-binary "$ROOT/srv/1.19.2/qdrant" --sequences 100 --ops 60 --distance $D \
      --null-semantics auto --out results/current_$D
done
$PY -m veccontract --server-binary "$ROOT/srv/1.19.2/qdrant" --sequences 40 --ops 60 --restart-weight 0.03 \
    --null-semantics auto --out results/current_restart
$PY experiments/optimizer_activity.py --server-binary "$ROOT/srv/1.19.2/qdrant" --out results/current_optimizer_activity.json
