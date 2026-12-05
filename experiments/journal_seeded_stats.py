"""Expanded 20-fault benchmark + rigorous statistical analysis (scipy.stats)
for the Q1 journal manuscript.

Evaluates 20 seeded faults (F01-F14 original + F15-F20 new covering D3-class
indexed contradiction, filter-delete compaction resurrection, crash-restart
WAL loss, scalar-index range off-by-one, Cosine update_vector normalization
omission, and stale index after delete_payload) across 5 configurations:
  - vecc_v2       (stateful + full oracles + MR1..MR7)
  - mr_only       (stateful + crash + MR1..MR6, no reference model)
  - random_full   (state-unaware + full oracles)
  - stateful_crash (stateful + crash oracle E1 only)
  - random_crash  (state-unaware + crash oracle E1 only)

Computes:
  - Detection counts (out of 60 runs = 20 faults x 3 seed sets)
  - Fisher's exact test p-values (vecc_v2 vs each baseline)
  - Mann-Whitney U + Vargha-Delaney A12 effect sizes on sequences-to-detection
  - Shrunk report size statistics + Wilson 95% confidence intervals
  - Historical Qdrant 22-release Wilson 95% CIs & D1 ablation Fisher p-values.
"""
from __future__ import annotations

import json
import math
import os
import statistics
import time

from scipy import stats

from veccontract.adapters.faulty import FAULTS, FaultySystem
from veccontract.campaign import run_campaign


def wilson_ci(k: int, n: int, z: float = 1.959963984540054):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)) / denom
    return (round(max(0.0, center - half), 4), round(min(1.0, center + half), 4))


def vargha_delaney_a12(x, y) -> float:
    """Probabilistic superiority P(X < Y) + 0.5*P(X == Y) (smaller seqs = faster)."""
    nx, ny = len(x), len(y)
    if nx == 0 or ny == 0:
        return 0.5
    wins = 0.0
    for a in x:
        for b in y:
            if a < b:
                wins += 1.0
            elif a == b:
                wins += 0.5
    return round(wins / (nx * ny), 4)


def run_20fault_benchmark(out_path: str = "results/journal/seeded_20faults.json"):
    faults = sorted(FAULTS)
    configs = ["vecc_v2", "mr_only", "random_full", "stateful_crash", "random_crash"]
    seed_starts = [0, 1000, 2000]
    n_seqs = 80
    n_ops = 40

    per_fault = {f: {} for f in faults}
    summary = {}
    t0 = time.time()

    for cfg in configs:
        detected_runs = 0
        detected_faults = set()
        ttd_all = []
        min_lens = []
        first_oracles = {}
        for f in faults:
            dist = "Cosine" if f == "F19_update_vector_skips_cosine_norm" else "Dot"
            w_over = {"restart": 0.06} if f == "F17_restart_drops_unflushed" else None
            hits = 0
            ttds = []
            mlens = []
            orcs = []
            for s0 in seed_starts:
                do_shrink = (cfg == "vecc_v2")
                st = run_campaign(
                    FaultySystem([f]), n_sequences=n_seqs, config=cfg, seed0=s0, n_ops=n_ops,
                    distance=dist, do_shrink=do_shrink, stop_after_first=True,
                    weight_overrides=w_over,
                )
                if st.findings:
                    hits += 1
                    detected_runs += 1
                    detected_faults.add(f)
                    ttd = st.sequences
                    ttds.append(ttd)
                    ttd_all.append(ttd)
                    orc = st.findings[0]["violation"]["oracle"]
                    orcs.append(orc)
                    first_oracles.setdefault(f, set()).add(orc)
                    if "minimised_len" in st.findings[0]:
                        mlens.append(st.findings[0]["minimised_len"])
                        min_lens.append(st.findings[0]["minimised_len"])
                else:
                    ttd_all.append(n_seqs + 1)  # right-censored penalty for Mann-Whitney / A12
            per_fault[f][cfg] = {
                "hits": hits,
                "runs": len(seed_starts),
                "median_seq": statistics.median(ttds) if ttds else None,
                "min_len": statistics.median(mlens) if mlens else None,
                "oracles": sorted(set(orcs)),
            }
        summary[cfg] = {
            "detected_runs": detected_runs,
            "total_runs": len(faults) * len(seed_starts),
            "wilson_95ci": wilson_ci(detected_runs, len(faults) * len(seed_starts)),
            "detected_faults": len(detected_faults),
            "total_faults": len(faults),
            "median_seq_detected": round(statistics.median([x for x in ttd_all if x <= n_seqs]), 2)
                if any(x <= n_seqs for x in ttd_all) else None,
            "median_min_len": round(statistics.median(min_lens), 2) if min_lens else None,
            "max_min_len": max(min_lens) if min_lens else None,
            "ttd_censored_vector": ttd_all,
        }
        print(f"[{cfg}] {detected_runs}/{len(faults)*3} runs, {len(detected_faults)}/{len(faults)} faults, "
              f"med_seq={summary[cfg]['median_seq_detected']}, med_min_len={summary[cfg]['median_min_len']}", flush=True)

    # Pairwise statistical tests: vecc_v2 vs every other configuration
    stat_tests = {}
    v2_det = summary["vecc_v2"]["detected_runs"]
    v2_tot = summary["vecc_v2"]["total_runs"]
    v2_vec = summary["vecc_v2"]["ttd_censored_vector"]
    for cfg in configs:
        if cfg == "vecc_v2":
            continue
        c_det = summary[cfg]["detected_runs"]
        c_tot = summary[cfg]["total_runs"]
        c_vec = summary[cfg]["ttd_censored_vector"]
        _, p_fisher = stats.fisher_exact([[v2_det, v2_tot - v2_det], [c_det, c_tot - c_det]], alternative="greater")
        u_stat, p_mwu = stats.mannwhitneyu(v2_vec, c_vec, alternative="less")
        a12 = vargha_delaney_a12(v2_vec, c_vec)
        stat_tests[f"vecc_v2_vs_{cfg}"] = {
            "fisher_p": float(p_fisher),
            "mwu_u": float(u_stat),
            "mwu_p": float(p_mwu),
            "vargha_delaney_a12": a12,
        }

    # Historical Qdrant D1 ablation (Table V: 31/40 vs 28/40 vs 0/40) exact statistics
    ablation_stats = {
        "full_31_of_40_ci": wilson_ci(31, 40),
        "mr_only_28_of_40_ci": wilson_ci(28, 40),
        "zero_of_40_ci": wilson_ci(0, 40),
        "full_vs_zero_fisher_p": float(stats.fisher_exact([[31, 9], [0, 40]], alternative="greater")[1]),
        "mr_only_vs_zero_fisher_p": float(stats.fisher_exact([[28, 12], [0, 40]], alternative="greater")[1]),
        "full_vs_mr_only_fisher_p": float(stats.fisher_exact([[31, 9], [28, 12]], alternative="two-sided")[1]),
    }

    # Strip raw censored vectors before saving compact JSON
    for cfg in configs:
        del summary[cfg]["ttd_censored_vector"]

    out = {
        "n_faults": len(faults),
        "n_seeds": len(seed_starts),
        "n_seqs": n_seqs,
        "seconds": round(time.time() - t0, 2),
        "summary": summary,
        "stat_tests": stat_tests,
        "d1_ablation_stats": ablation_stats,
        "per_fault": per_fault,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(out, f, indent=2)
    print(f"Saved {out_path} in {out['seconds']}s", flush=True)


if __name__ == "__main__":
    run_20fault_benchmark()
