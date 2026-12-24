"""Reproduce the paper's preliminary evaluation.

    python experiments/run_experiments.py --out results/prelim

E1  Fault detection (RQ1): 20 seeded faults x configurations x R repetitions,
    budget B sequences each; record whether / how fast each fault is found.
E2  False positives on a correct system (RQ2): the fault-free simulator.
E3  Campaign against qdrant-client local mode (RQ2): a real implementation of
    Qdrant semantics (NOT the Rust server) - every finding must be triaged.
E4  Generation quality (RQ3): valid-operation rate and transition coverage.
E5  Real-server campaign: only if --server URL is given (run on your laptop).
"""
import argparse
import csv
import json
import os
import sys
import time
import warnings

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
warnings.filterwarnings("ignore")

from revenant.adapters.faulty import FAULTS, FaultySystem          # noqa: E402
from revenant.adapters.qdrant_adapter import QdrantAdapter          # noqa: E402
from revenant.campaign import CONFIGS, run_campaign                  # noqa: E402


def e1(out, reps, budget, n_ops):
    rows = []
    for fault in sorted(FAULTS):
        dist = "Cosine" if fault.startswith("F19_") else "Dot"
        w_over = {"restart": 0.06} if fault.startswith("F17_") else None
        for cfg in CONFIGS:
            for rep in range(reps):
                t = time.time()
                st = run_campaign(FaultySystem([fault]), budget, cfg, seed0=10_000 * rep, n_ops=n_ops,
                                  distance=dist, stop_after_first=True, do_shrink=True,
                                  weight_overrides=w_over)
                f = st.findings[0] if st.findings else None
                rows.append(dict(fault=fault, config=cfg, rep=rep, detected=int(f is not None),
                                 sequences_to_detect=st.sequences if f else "",
                                 oracle=f["violation"]["oracle"] if f else "",
                                 original_len=f["original_len"] if f else "",
                                 minimised_len=(f.get("minimised_len") or "") if f else "",
                                 seconds=round(time.time() - t, 2)))
            print(f"E1 {fault} {cfg}: {sum(r['detected'] for r in rows if r['fault']==fault and r['config']==cfg)}/{reps}", flush=True)
    with open(os.path.join(out, "e1_fault_detection.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)


def e2(out, n):
    res = {}
    for j, dist in enumerate(("Dot", "Cosine", "Euclid")):
        # Use distinct seeds per distance metric so each run exercises independent sequences.
        st = run_campaign(FaultySystem(()), n, "vecc_v2", seed0=50_000 + 1_000 * j, n_ops=60, distance=dist)
        res[dist] = st.to_json()
        print("E2", dist, res[dist]["n_findings"], flush=True)
    json.dump(res, open(os.path.join(out, "e2_false_positives_ideal.json"), "w"), indent=1)


def e3(out, n):
    res = {}
    for j, (dist, k) in enumerate((("Dot", n), ("Cosine", n // 2), ("Euclid", n // 2))):
        d = os.path.join(out, f"e3_local_{dist}")
        st = run_campaign(QdrantAdapter(":memory:"), k, "vecc_v2", seed0=70_000 + 1_000 * j, n_ops=60, distance=dist, out_dir=d)
        res[dist] = st.to_json()
        print("E3", dist, res[dist]["n_findings"], flush=True)
    json.dump(res, open(os.path.join(out, "e3_local_mode.json"), "w"), indent=1)


def e4(out, n):
    res = {}
    for cfg in CONFIGS:
        st = run_campaign(FaultySystem(()), n, cfg, seed0=90_000, n_ops=40)
        j = st.to_json()
        j["transitions"] = sorted(map(list, st.transitions))
        res[cfg] = j
        print("E4", cfg, j["valid_op_rate"], j["transition_coverage"], flush=True)
    json.dump(res, open(os.path.join(out, "e4_generation_quality.json"), "w"), indent=1)


def e5(out, url, n):
    # >= 100 points per collection so that Qdrant's vacuum optimizer (vacuum_min_vector_number=100) can trigger
    st = run_campaign(QdrantAdapter(url), n, "vecc_v2", seed0=0, n_ops=60, id_pool=400, init_points=(150, 250),
                      out_dir=os.path.join(out, "e5_server"), server_url=url, log_every=max(1, n // 20))
    json.dump(st.to_json(), open(os.path.join(out, "e5_server.json"), "w"), indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/prelim")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--budget", type=int, default=100)
    ap.add_argument("--ops", type=int, default=40)
    ap.add_argument("--fp", type=int, default=200)
    ap.add_argument("--local", type=int, default=200)
    ap.add_argument("--server", default=None, help="e.g. http://localhost:6333")
    ap.add_argument("--server-sequences", type=int, default=500)
    ap.add_argument("--only", nargs="*", default=["e1", "e2", "e3", "e4"], help="pass --only with no names to run just --server")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    t0 = time.time()
    if "e1" in a.only: e1(a.out, a.reps, a.budget, a.ops)
    if "e2" in a.only: e2(a.out, a.fp)
    if "e3" in a.only: e3(a.out, a.local)
    if "e4" in a.only: e4(a.out, 100)
    if a.server: e5(a.out, a.server, a.server_sequences)
    print("done in", round(time.time() - t0), "s")
