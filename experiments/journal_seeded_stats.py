"""Recompute the benchmark from retained simulator runs."""
from pathlib import Path
import json
import math
import statistics

from scipy import stats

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


def summarize(folder):
    folder = Path(folder)
    rows = [json.loads(line) for line in (folder / "runs.jsonl").read_text().splitlines()]
    meta = json.loads((folder / "environment.json").read_text())
    configs = list(meta["configs"])
    faults = sorted({r["fault"] for r in rows if r["fault"]})
    controls = [r for r in rows if not r["fault"]]
    records = {(r["fault"], r["config"], r["start"]): r for r in rows if r["fault"]}
    if (len(faults) != 20 or len(records) != 60 * len(configs) or len(rows) != len(records) + 3
            or sorted(r["distance"] for r in controls) != ["Cosine", "Dot", "Euclid"]):
        raise ValueError("Incomplete or duplicated simulator run")
    seed_starts = meta["starts"]
    expected = {(f, c, start) for f in faults for c in configs for start in seed_starts}
    if set(records) != expected:
        raise ValueError("Unexpected fault, configuration or seed set")
    for (fault, cfg, start), row in records.items():
        first = row["first"]
        if (not 1 <= row["sequences"] <= 80 or row["findings"] != int(bool(first))
                or (first and first["seed"] != start + row["sequences"] - 1)
                or (not first and row["sequences"] != 80)):
            raise ValueError(f"Inconsistent stopping point for {fault}, {cfg}, {start}")
    n_seqs = 80
    per_fault = {f: {} for f in faults}
    summary = {}

    for cfg in configs:
        detected_runs = 0
        detected_faults = set()
        ttd_all = []
        min_lens = []

        for f in faults:
            hits = 0
            ttds, mlens, orcs = [], [], []
            for s0 in seed_starts:
                row = records[f, cfg, s0]
                first = row["first"]
                if first:
                    hits += 1
                    detected_runs += 1
                    detected_faults.add(f)
                    ttd = row["sequences"]
                    ttds.append(ttd)
                    ttd_all.append(ttd)
                    orcs.append(first["violation"]["oracle"])
                    if "minimised_len" in first:
                        mlens.append(first["minimised_len"])
                        min_lens.append(first["minimised_len"])
                else:
                    ttd_all.append(n_seqs + 1)  # right-censored penalty for Mann-Whitney / A12
            per_fault[f][cfg] = {
                "hits": hits, "exceptions": orcs.count("E1_unexpected_error"),
                "runs": len(seed_starts),
                "median_seq": statistics.median(ttds) if ttds else None,
                "min_len": statistics.median(mlens) if mlens else None,
                "oracles": sorted(set(orcs)),
            }
        checks = [r["first"]["violation"]["oracle"] for r in rows
                  if r["fault"] and r["config"] == cfg and r["first"]]
        summary[cfg] = {
            "query_first": sum(o.startswith("O") for o in checks),
            "relation_first": sum(o.startswith("MR") for o in checks),
            "detected_runs": detected_runs,
            "exceptions": sum(d[cfg]["exceptions"] for d in per_fault.values()),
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

    # Historical Qdrant D1 ablation (40 identical seeds: 31/40 vs 28/40 vs 0/40)
    # Use consistent two-sided exact tests (and paired McNemar where per-seed logs exist).
    ablation_stats = {
        "full_31_of_40_ci": wilson_ci(31, 40),
        "mr_only_28_of_40_ci": wilson_ci(28, 40),
        "zero_of_40_ci": wilson_ci(0, 40),
        "full_vs_zero_fisher_p": float(stats.fisher_exact([[31, 9], [0, 40]], alternative="two-sided")[1]),
        "mr_only_vs_zero_fisher_p": float(stats.fisher_exact([[28, 12], [0, 40]], alternative="two-sided")[1]),
        "full_vs_mr_only_fisher_p": float(stats.fisher_exact([[31, 9], [28, 12]], alternative="two-sided")[1]),
        "full_vs_zero_mcnemar_p": float(stats.binomtest(31, 31, alternative="two-sided").pvalue),
        "mr_only_vs_zero_mcnemar_p": float(stats.binomtest(28, 28, alternative="two-sided").pvalue),
    }
    real_bug_dir = folder.parent / "real_bug"
    vecc_f = real_bug_dir / "vecc" / "findings.jsonl"
    mr_f = real_bug_dir / "mr_only" / "findings.jsonl"
    if vecc_f.exists() and mr_f.exists():
        v_seeds = {json.loads(l)["seed"] for l in vecc_f.read_text().splitlines() if l.strip()}
        m_seeds = {json.loads(l)["seed"] for l in mr_f.read_text().splitlines() if l.strip()}
        b = len(v_seeds - m_seeds)
        c = len(m_seeds - v_seeds)
        ablation_stats["full_vs_mr_only_discordant"] = [b, c]
        ablation_stats["full_vs_mr_only_mcnemar_p"] = float(
            stats.binomtest(min(b, c), b + c, alternative="two-sided").pvalue
        ) if (b + c) else 1.0

    tests = {}
    for cfg in configs:
        if cfg == "vecc_v2":
            continue
        pairs = [(d["vecc_v2"]["hits"], d[cfg]["hits"]) for d in per_fault.values()]
        wins = sum(a > 0 and b == 0 for a, b in pairs)
        losses = sum(a == 0 and b > 0 for a, b in pairs)
        n = wins + losses
        diffs = [a - b for a, b in pairs]
        tests[cfg] = dict(
            faults_missed_by_ablation=wins,
            faults_missed_by_vecc=losses,
            faults_detected=summary[cfg]["detected_faults"],
            mcnemar_exact_one_sided_p=stats.binomtest(wins, n, alternative="greater").pvalue if n else 1.0,
            mcnemar_two_sided=stats.binomtest(wins, n).pvalue if n else 1.0,
            wilcoxon_per_fault_rate_p=float(
                stats.wilcoxon(diffs, method="asymptotic", alternative="greater").pvalue
            ) if any(diffs) else 1.0,
        )
    previous = 0.0
    for i, test in enumerate(sorted(tests.values(), key=lambda t: t["mcnemar_two_sided"])):
        previous = min(1.0, max(previous, (len(tests) - i) * test["mcnemar_two_sided"]))
        test["holm"] = previous
    return dict(
        n_faults=len(faults),
        n_seeds=len(seed_starts),
        n_seqs=n_seqs,
        aggregate_worker_seconds=sum(r["seconds"] for r in rows),
        summary=summary,
        per_fault=per_fault,
        fault_level_tests=tests,
        stat_tests=stat_tests,
        d1_ablation_stats=ablation_stats,
        controls=controls,
    )


def write_rows(directory, result):
    directory = Path(directory)
    labels = {
        "vecc_v2": "Full tester",
        "mr_only": "Stateful history + E1",
        "random_full": "Random + query checks",
        "stateful_crash": "Stateful E1 only",
        "random_crash": "Random E1 only",
        "stateful_query": "Stateful + query checks",
        "without_mr6": "Stateful history + E1 without MR6",
    }
    rows = []
    for c, v in result["summary"].items():
        test = result["fault_level_tests"].get(c)
        p = f"{test['holm']:.5f}" if test else "--"
        med = f"{v['median_seq_detected']:.1f}" if v["median_seq_detected"] is not None else "--"
        fields = [
            labels[c],
            v["query_first"],
            v["relation_first"],
            v["exceptions"],
            f"{v['detected_runs']}/60",
            f"{v['detected_faults']}/20",
            med,
            p,
        ]
        rows.append(" & ".join(map(str, fields)) + r"\\")
    (directory / "seeded_rows.tex").write_text("\n".join(rows) + "\n")


if __name__ == "__main__":
    import sys
    directory = Path(sys.argv[1] if len(sys.argv) > 1 else "results/rerun")
    result = summarize(directory)
    (directory / "seeded_20faults.json").write_text(json.dumps(result, indent=2) + "\n")
    write_rows(directory, result)
