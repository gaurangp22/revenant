"""Real-defect study on one Qdrant release that contains a known, since-fixed defect.

For each configuration the script starts the given server binary on a fresh
storage directory, runs one campaign with the given client interpreter, and
writes <out>/<name>/{summary.json,findings.jsonl} plus one row of <out>/real_bug.csv.

    python experiments/real_bug_study.py --root <dir from setup_versions.sh> --server 1.19.0 \
        --client-python .venv/bin/python --out results/real_bug

Configurations (all 40 sequences of 60 operations, seeds 0..39, unless --sequences):
  vecc            VecContract as in the paper
  no_rebuild      VecContract without the index-rebuild operation (update_collection)
  no_profile      VecContract without the optimiser stress profile
  mr_only         stateful generation, metamorphic relations only (no reference-model oracles)
  random_full     state-unaware generation, all oracles
  stateful_crash  stateful generation, crash oracle only
  random_crash    random API testing with a crash oracle
  vecc_shrink     VecContract with replay and minimisation (fewer sequences, see --shrink-sequences)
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

from version_study import wait_ready

CONFIGS = {
    "vecc": [],
    "no_rebuild": ["--disable-ops", "rebuild"],
    "no_profile": ["--no-profile"],
    "mr_only": ["--config", "mr_only"],
    "random_full": ["--config", "random_full"],
    "stateful_crash": ["--config", "stateful_crash"],
    "random_crash": ["--config", "random_crash"],
}


def run(root, sv, python, out, name, args, sequences, ops, port):
    storage = tempfile.mkdtemp(prefix=f"qstore_{sv}_")
    env = dict(os.environ, QDRANT__STORAGE__STORAGE_PATH=storage, QDRANT__SERVICE__HTTP_PORT=str(port),
               QDRANT__SERVICE__GRPC_PORT=str(port + 1), QDRANT__TELEMETRY_DISABLED="true")
    log = open(os.path.join(out, f"server_{name}.log"), "w")
    srv = subprocess.Popen([os.path.join(root, "srv", sv, "qdrant")], env=env, stdout=log,
                           stderr=subprocess.STDOUT, cwd=storage)
    try:
        assert wait_ready(port) == sv
        d = os.path.join(out, name)
        cmd = [python, "-m", "veccontract", "--target", f"http://localhost:{port}", "--sequences", str(sequences),
               "--ops", str(ops), "--null-semantics", "auto", "--out", d] + args
        t = time.time()
        p = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, PYTHONWARNINGS="ignore"))
        if p.returncode != 0:
            raise RuntimeError(p.stderr[-3000:])
        s = json.load(open(os.path.join(d, "summary.json")))
        fs = [json.loads(l) for l in open(os.path.join(d, "findings.jsonl"))]
        by = collections.Counter(f["violation"]["oracle"].split("_")[0] for f in fs)
        first = min((f["seed"] for f in fs), default=None)
        row = dict(config=name, server=sv, sequences=s["sequences"], ops_executed=s["ops_executed"],
                   valid_op_rate=round(s["valid_op_rate"], 3), violating_sequences=len(fs),
                   first_violating_seed=first, seconds=round(time.time() - t, 1),
                   oracles=" ".join(f"{k}:{v}" for k, v in sorted(by.items())))
        if any("minimised_len" in f for f in fs):
            lens = sorted(f["minimised_len"] for f in fs if "minimised_len" in f and not f["violation"]["details"].get("sequence_level"))
            reps = [f.get("reproduced_of_3") for f in fs if f.get("reproduced_of_3") is not None]
            row.update(minimised_median=lens[len(lens) // 2] if lens else None,
                       minimised_range=f"{lens[0]}-{lens[-1]}" if lens else None,
                       reproduced_3_of_3=sum(1 for r in reps if r == 3), reproduced_any=sum(1 for r in reps if r),
                       replayed=len(reps))
        return row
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
    ap.add_argument("--root", required=True)
    ap.add_argument("--server", required=True)
    ap.add_argument("--client-python", required=True)
    ap.add_argument("--out", default="results/real_bug")
    ap.add_argument("--sequences", type=int, default=40)
    ap.add_argument("--shrink-sequences", type=int, default=20)
    ap.add_argument("--ops", type=int, default=60)
    ap.add_argument("--port", type=int, default=6380)
    ap.add_argument("--only", nargs="*", default=None)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    plan = [(n, args + ["--no-shrink"], a.sequences) for n, args in CONFIGS.items()]
    plan.append(("vecc_shrink", [], a.shrink_sequences))
    path = os.path.join(a.out, "real_bug.csv")
    rows = list(csv.DictReader(open(path))) if os.path.exists(path) else []
    for name, args, n in plan:
        if a.only and name not in a.only:
            continue
        r = run(a.root, a.server, a.client_python, a.out, name, args, n, a.ops, a.port)
        print(json.dumps(r), flush=True)
        rows = [x for x in rows if x["config"] != name] + [r]
        keys = list(dict.fromkeys(k for x in rows for k in x))
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
