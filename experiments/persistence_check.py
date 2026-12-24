"""Severity check for the defect fixed in Qdrant 1.19.1 (PR #10364).

Replays a minimised phantom-point finding on an affected release until it fails,
then (1) waits until the collection is idle (status green) and checks whether the
deleted points are still returned, (2) stops the server gracefully, starts it again
on the same storage and checks again, and (3) starts a fixed release (--upgrade-to)
on the same storage and checks again.

    python experiments/persistence_check.py --root <dir> --server 1.19.0 --upgrade-to 1.19.2 \
        --findings results/real_bug/vecc_shrink/findings.jsonl --out results/persistence.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from revenant import ops as O                                   # noqa: E402
from revenant.adapters.managed import ManagedQdrant             # noqa: E402
from revenant.adapters.qdrant_adapter import QdrantAdapter      # noqa: E402
from revenant.executor import run_sequence                      # noqa: E402


def observe(client, coll, live):
    ids = set()
    off = None
    while True:
        pts, off = client.scroll(coll, limit=256, offset=off)
        ids |= {int(p.id) for p in pts}
        if off is None:
            break
    return {"status": str(client.get_collection(coll).status).split(".")[-1].lower(),
            "points": len(ids), "expected_points": len(live), "count": client.count(coll, exact=True).count,
            "resurrected": sorted(ids - live), "missing": sorted(live - ids)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--server", default="1.19.0")
    ap.add_argument("--upgrade-to", default="1.19.2")
    ap.add_argument("--findings", required=True)
    ap.add_argument("--max-tries", type=int, default=30)
    ap.add_argument("--pick", type=int, default=0, help="which phantom-point finding (by minimised length)")
    ap.add_argument("--out", default="results/persistence.json")
    a = ap.parse_args()
    fs = [json.loads(l) for l in open(a.findings)]
    cand = sorted((f for f in fs if f["violation"]["oracle"] == "O1_phantom_point" and f.get("minimised")),
                  key=lambda f: f["minimised_len"])
    f = cand[a.pick]
    ops = [O.from_json(o) for o in f["minimised"]]
    from revenant import reference as R
    prev_sem = dict(R.SEMANTICS)
    R.configure(set_payload_null_deletes=True)
    try:
        ref = R.ReferenceModel(8, "Dot")
        seen = set()
        for o in ops:
            if o.is_write and ref.precondition(o):
                if o.kind == "upsert":
                    seen |= o.ids()
                ref.apply(o)
        live = set(ref.points)
    finally:
        R.configure(**prev_sem)
    deleted = seen - live
    storage = tempfile.mkdtemp(prefix="vc_persist_")
    res = {"server": a.server, "upgrade_to": a.upgrade_to, "finding_seed": f["seed"],
           "minimised_len": f["minimised_len"], "ops": [o.kind for o in ops], "deleted_ids": sorted(deleted), "expected_live": len(live)}
    srv = ManagedQdrant(os.path.join(a.root, "srv", a.server, "qdrant"), port=6393, storage=storage)
    srv.start()
    ad = QdrantAdapter(server=srv)
    tries = 0
    while tries < a.max_tries:
        tries += 1
        r = run_sequence(ad, ops, 8, "Dot", stop_at_first=False)
        if any(v.oracle == "O1_phantom_point" for v in r.violations):
            break
    res["tries_until_failure"] = tries
    coll = ad.coll
    cl = ad.client
    res["at_failure"] = observe(cl, coll, live)
    for _ in range(120):
        if observe(cl, coll, live)["status"] == "green":
            break
        time.sleep(1)
    time.sleep(5)
    res["after_idle"] = observe(cl, coll, live)
    srv.stop()
    srv.start()
    srv.wait_collections_loaded()
    res["after_restart_same_version"] = observe(cl, coll, live)
    srv.stop()
    up = ManagedQdrant(os.path.join(a.root, "srv", a.upgrade_to, "qdrant"), port=6393, storage=storage)
    up.start()
    up.wait_collections_loaded()
    time.sleep(5)
    res["after_upgrade"] = observe(cl, coll, live)
    up.own_storage = True
    up.stop()
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(res, open(a.out, "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
