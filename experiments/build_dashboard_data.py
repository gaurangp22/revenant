"""Collect the paper's results into one JSON file for the demo dashboard.

    python experiments/build_dashboard_data.py          # writes scripts/dashboard/data.json
"""
from __future__ import annotations

import csv
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = os.path.join(ROOT, "results")


def rows(path):
    return list(csv.DictReader(open(path))) if os.path.exists(path) else []


def vkey(v):
    return tuple(int(x) for x in v.split("."))


def pct(r):
    return round(100 * int(r["violating_sequences"]) / int(r["sequences"]), 1)


def summary(d):
    p = os.path.join(R, d, "summary.json")
    return json.load(open(p)) if os.path.exists(p) else None


def main():
    full = {r["server"]: r for r in rows(os.path.join(R, "versions", "versions.csv"))}
    norb = {r["server"]: r for r in rows(os.path.join(R, "versions_no_rebuild", "versions.csv"))}
    versions = [{"server": v, "client": full[v]["client"], "all": pct(full[v]),
                 "no_rebuild": pct(norb[v]) if v in norb else None,
                 "all_n": int(full[v]["violating_sequences"]),
                 "no_rebuild_n": int(norb[v]["violating_sequences"]) if v in norb else None}
                for v in sorted(full, key=vkey)]
    ablation_zero = any(r["config"] == "no_rebuild" and r["violating_sequences"] == "0"
                        for r in rows(os.path.join(R, "real_bug", "real_bug.csv")))
    bis = {r["server"]: r for r in rows(os.path.join(R, "bisect_fixed_client", "versions.csv"))}
    bnr = {r["server"]: r for r in rows(os.path.join(R, "bisect_no_rebuild", "versions.csv"))}
    bisect = [{"server": v, "all": pct(bis[v]) if v in bis else None,
               "no_rebuild": pct(bnr[v]) if v in bnr else (pct(norb[v]) if v in norb else
                                                            (0.0 if v == "1.19.0" and ablation_zero else None))}
              for v in sorted(set(bis) | set(bnr), key=vkey)]

    labels = {"vecc": "VecContract (full)", "mr_only": "Metamorphic relations only",
              "no_rebuild": "without index rebuild", "no_profile": "without optimiser stress profile",
              "random_full": "state-unaware generator", "stateful_crash": "crash oracle only",
              "random_crash": "random API + crash oracle"}
    ablation = [{"config": r["config"], "label": labels[r["config"]], "violating": int(r["violating_sequences"]),
                 "sequences": int(r["sequences"])}
                for r in rows(os.path.join(R, "real_bug", "real_bug.csv")) if r["config"] in labels]

    e1 = rows(os.path.join(R, "final_prelim", "e1_fault_detection.csv"))
    configs = ["vecc", "random_full", "stateful_crash", "random_crash"]
    clabels = ["VecContract", "Random ops + all oracles", "Stateful ops + crash oracle", "Random API + crash oracle"]
    faults = sorted({r["fault"] for r in e1})
    matrix = [[sum(int(r["detected"]) for r in e1 if r["fault"] == f and r["config"] == c) for f in faults]
              for c in configs]
    shrink = [{"fault": r["fault"].split("_")[0], "from": int(r["original_len"]), "to": int(r["minimised_len"])}
              for r in e1 if r["config"] == "vecc" and r["detected"] == "1" and r["minimised_len"]]

    d1 = None
    fp = os.path.join(R, "real_bug", "vecc_shrink", "findings.jsonl")
    if os.path.exists(fp):
        fs = [json.loads(l) for l in open(fp)]
        cand = [f for f in fs if f["seed"] == 17 and f.get("minimised")]
        if cand:
            d1 = {"ops": cand[0]["minimised"], "message": cand[0].get("minimised_message")}
        real_lens = sorted(f["minimised_len"] for f in fs if f.get("minimised_len"))
    else:
        real_lens = []

    current = {}
    for d in ("Dot", "Cosine", "Euclid"):
        s = summary(f"current_{d}")
        if s:
            current[d] = {"sequences": s["sequences"], "ops": s["ops_executed"], "findings": s["n_findings"]}
    rs = summary("current_restart")
    opt = os.path.join(R, "current_optimizer_activity.json")
    data = {
        "versions": versions, "bisect": bisect, "ablation": ablation,
        "faults": {"names": [f.split("_")[0] for f in faults], "long": faults, "configs": clabels,
                   "matrix": matrix, "runs_per_cell": 3},
        "seeded_shrink": shrink, "real_shrink_lengths": real_lens,
        "persistence": json.load(open(os.path.join(R, "persistence.json"))) if os.path.exists(os.path.join(R, "persistence.json")) else None,
        "d1_sequence": d1,
        "d3_versions": json.load(open(os.path.join(R, "d3_versions.json"))) if os.path.exists(os.path.join(R, "d3_versions.json")) else None,
        "current": current,
        "restart": {"sequences": rs["sequences"], "restarts": rs.get("server_restarts"), "findings": rs["n_findings"]} if rs else None,
        "optimizer": json.load(open(opt)) if os.path.exists(opt) else None,
        "defects": [
            {"id": "D1", "title": "Deleted data comes back",
             "what": "Deletions and overwrites made while an optimisation runs are thrown away when a settings change cancels it. Deleted points return, counts are too high, filters see stale payloads.",
             "from": "1.10.1", "to": "1.19.0", "fixed": "1.19.1", "fix_ref": "PR #10364", "status": "fixed"},
            {"id": "D2", "title": "Search silently drops live points",
             "what": "An exact filtered search misses points that exist while an optimisation is starting; scroll and count still return them.",
             "from": "1.10.1", "to": "1.18.0", "fixed": "1.18.1", "fix_ref": "fix window contains PR #9116", "status": "fixed"},
            {"id": "D3", "title": "A must_not rule is ignored when an index exists",
             "what": "A filter like must: tag=a, must_not: tag=a (matches nothing) returns every point with tag=a once the field has a payload index.",
             "from": "1.15.0", "to": "1.19.2", "fixed": "not released yet", "fix_ref": "dev branch PR #11075 (10 Oct 2026)", "status": "open"},
        ],
    }
    out = os.path.join(ROOT, "scripts", "dashboard", "data.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(data, open(out, "w"), indent=1)
    print("wrote", out)


if __name__ == "__main__":
    main()
