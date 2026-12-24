"""Measure how much background reorganisation a server campaign actually exercises.

Runs N generated sequences (same generator and stress profile as the server
campaign) and reads Qdrant's telemetry endpoint after each one to count
optimiser runs (vacuum, merge, indexing, config-mismatch rebuilds; completed
and cancelled). Also records the collection status (green / yellow) at the
moment each query is issued; yellow means optimisation is in progress.

    python experiments/optimizer_activity.py --url http://localhost:6333 --sequences 10 --out results/optimizer_activity.json
"""
from __future__ import annotations

import argparse
import collections
import json
import time
import urllib.request

from revenant import reference as R
from revenant.adapters.qdrant_adapter import QdrantAdapter
from revenant.executor import run_sequence
from revenant.generator import StatefulGenerator


def collection_telemetry(url, coll):
    d = json.load(urllib.request.urlopen(f"{url}/telemetry?details_level=4"))["result"]
    return next((c for c in d["collections"]["collections"] if c.get("id") == coll), None)


def optimiser_log(tele):
    out = collections.Counter()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "log" and isinstance(v, list):
                    for e in v:
                        st = e.get("status")
                        st = st if isinstance(st, str) else "cancelled" if "cancelled" in json.dumps(st) else "other"
                        out[(e.get("name"), st)] += 1
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(tele)
    return out


class Instrumented(QdrantAdapter):
    def query(self, op):
        self.status_at_query[str(self.client.get_collection(self.coll).status).split(".")[-1].lower()] += 1
        return super().query(op)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:6333")
    ap.add_argument("--sequences", type=int, default=10)
    ap.add_argument("--seed", type=int, default=100)
    ap.add_argument("--out", default="results/optimizer_activity.json")
    ap.add_argument("--server-binary", default=None, help="start this qdrant binary instead of using --url")
    a = ap.parse_args()
    srv = None
    if a.server_binary:
        from revenant.adapters.managed import ManagedQdrant
        srv = ManagedQdrant(a.server_binary, port=6392)
        srv.start()
        a.url = srv.url
    try:
        run(a)
    finally:
        if srv:
            srv.stop()


def run(a):
    prev_sem = dict(R.SEMANTICS)
    R.configure(set_payload_null_deletes=True)   # server's declared semantics
    try:
        runs, statuses, violations, ops = collections.Counter(), collections.Counter(), 0, 0
        for s in range(a.seed, a.seed + a.sequences):
            sysm = Instrumented(a.url)
            sysm.status_at_query = collections.Counter()
            seq = StatefulGenerator(s, dim=8, distance="Dot", n_ops=60, id_pool=400, init_points=(150, 250)).generate()
            r = run_sequence(sysm, seq, 8, "Dot")
            violations += len(r.violations)
            ops += r.executed
            time.sleep(1.5)                      # let telemetry catch up with the last optimisation
            t = collection_telemetry(a.url, sysm.coll)
            runs.update(optimiser_log(t) if t else {})
            statuses.update(sysm.status_at_query)
            sysm.close()
    finally:
        R.configure(**prev_sem)
    q = sum(statuses.values())
    res = {"url": a.url, "server_version": json.load(urllib.request.urlopen(a.url + "/"))["version"],
           "sequences": a.sequences, "ops_executed": ops, "violations": violations,
           "optimiser_runs": {f"{n}:{s}": c for (n, s), c in sorted(runs.items())},
           "completed": sum(c for (n, s), c in runs.items() if s == "done"),
           "cancelled": sum(c for (n, s), c in runs.items() if s == "cancelled"),
           "queries": q, "queries_by_status": dict(statuses),
           "share_queries_during_optimisation": round(statuses.get("yellow", 0) / max(1, q), 3)}
    with open(a.out, "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
