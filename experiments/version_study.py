"""Historical version study: run the same VecContract campaign against a series
of Qdrant releases, each driven by its *matching* qdrant-client version.

Setup (once):   bash experiments/setup_versions.sh  <dir>      # binaries + per-client venvs
Run:            python experiments/version_study.py --root <dir> --out results/versions

<dir>/pairs.txt lists "server_version client_version" per line. For each pair the
script starts that server on a fresh storage directory, runs the campaign with the
pair's own Python environment (<dir>/venv/<client>/bin/python), stops the server,
and appends one row to <out>/versions.csv. Null-payload semantics are probed per
version (--null-semantics auto) and recorded, so a change in that behaviour across
releases is reported rather than masked.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.request


def wait_ready(port: int, timeout: float = 60) -> str:
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            return json.load(urllib.request.urlopen(f"http://localhost:{port}/", timeout=2))["version"]
        except Exception:
            time.sleep(0.5)
    raise RuntimeError(f"server on {port} did not start")


def run_pair(root, sv, cv, out, port, sequences, ops, seed, shrink, extra, python=None):
    storage = tempfile.mkdtemp(prefix=f"qstore_{sv}_")
    env = dict(os.environ, QDRANT__STORAGE__STORAGE_PATH=storage, QDRANT__SERVICE__HTTP_PORT=str(port),
               QDRANT__SERVICE__GRPC_PORT=str(port + 1), QDRANT__TELEMETRY_DISABLED="true")
    log = open(os.path.join(out, f"server_{sv}.log"), "w")
    srv = subprocess.Popen([os.path.join(root, "srv", sv, "qdrant")], env=env, stdout=log, stderr=subprocess.STDOUT,
                           cwd=storage)
    try:
        version = wait_ready(port)
        assert version == sv, (version, sv)
        d = os.path.join(out, sv)
        cmd = [python or os.path.join(root, "venv", cv, "bin", "python"), "-m", "veccontract",
               "--target", f"http://localhost:{port}", "--sequences", str(sequences), "--ops", str(ops),
               "--seed", str(seed), "--null-semantics", "auto", "--out", d] + ([] if shrink else ["--no-shrink"]) + extra
        t = time.time()
        p = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, PYTHONWARNINGS="ignore"))
        if p.returncode != 0:
            raise RuntimeError(p.stderr[-2000:])
        s = json.load(open(os.path.join(d, "summary.json")))
        fs = [json.loads(l) for l in open(os.path.join(d, "findings.jsonl"))]
        by = collections.Counter(f["violation"]["oracle"].split("_")[0] for f in fs)
        return dict(server=sv, client=cv, sequences=s["sequences"], ops_executed=s["ops_executed"],
                    violating_sequences=s["n_findings"], rate=round(s["n_findings"] / max(1, s["sequences"]), 3),
                    null_deletes=s["null_semantics"]["observed_deletes"], seconds=round(time.time() - t, 1),
                    **{f"n_{k}": v for k, v in sorted(by.items())})
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=20)
        except subprocess.TimeoutExpired:
            srv.kill()
        log.close()
        shutil.rmtree(storage, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, help="directory from setup_versions.sh")
    ap.add_argument("--out", default="results/versions")
    ap.add_argument("--sequences", type=int, default=40)
    ap.add_argument("--ops", type=int, default=60)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--port", type=int, default=6380)
    ap.add_argument("--shrink", action="store_true")
    ap.add_argument("--only", nargs="*", default=None, help="server versions to run (default: all in pairs.txt)")
    ap.add_argument("--servers", nargs="*", default=None,
                    help="server versions to run with ONE client (--client-python), instead of pairs.txt; "
                         "used to separate server behaviour from client behaviour")
    ap.add_argument("--client-python", default=None, help="Python interpreter whose qdrant-client drives every server")
    ap.add_argument("--pairs", default="pairs.txt", help="pairs file inside --root")
    a, extra = ap.parse_known_args()
    os.makedirs(a.out, exist_ok=True)
    if a.servers:
        cv = subprocess.run([a.client_python, "-c", "import importlib.metadata as m; print(m.version('qdrant-client'))"],
                            capture_output=True, text=True, check=True).stdout.strip()
        pairs = [(sv, cv) for sv in a.servers]
    else:
        pairs = [l.split() for l in open(os.path.join(a.root, a.pairs)) if l.strip()]
    rows = []
    for sv, cv in pairs:
        if a.only and sv not in a.only:
            continue
        r = run_pair(a.root, sv, cv, a.out, a.port, a.sequences, a.ops, a.seed, a.shrink, extra,
                     python=a.client_python if a.servers else None)
        rows.append(r)
        print(json.dumps(r), flush=True)
    keys = sorted({k for r in rows for k in r}, key=lambda k: (not k in ("server", "client"), k))
    with open(os.path.join(a.out, "versions.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
