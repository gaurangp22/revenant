"""Generate publication figures for paper/main.pdf directly from results/ data."""
from __future__ import annotations

import csv
import json
import math
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "paper" / "figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8.5,
    "axes.titlesize": 9.5,
    "axes.labelsize": 8.5,
    "xtick.labelsize": 7.8,
    "ytick.labelsize": 7.8,
    "legend.fontsize": 7.8,
    "axes.linewidth": 0.7,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def save_fig(fig: plt.Figure, name: str) -> None:
    fig.savefig(OUT_DIR / f"{name}.pdf", bbox_inches="tight")
    fig.savefig(OUT_DIR / f"{name}.png", dpi=220, bbox_inches="tight")
    plt.close(fig)


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = (z / denom) * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n)
    return (max(0.0, center - half), min(1.0, center + half))


def make_architecture() -> None:
    fig, ax = plt.subplots(figsize=(8.8, 5.05))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 5.95)
    ax.axis("off")

    def box(x, y, w, h, title, body, fc, ec, title_size=8.6, body_size=7.3):
        rect = patches.FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.04,rounding_size=0.09",
            facecolor=fc, edgecolor=ec, linewidth=1.1,
        )
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h - 0.14, title,
                ha="center", va="top", fontweight="bold", fontsize=title_size, color="#0f172a")
        ax.text(x + w / 2, y + (h - 0.36) / 2, body,
                ha="center", va="center", fontsize=body_size, color="#1e293b", linespacing=1.36)

    def arrow(x1, y1, x2, y2, label="", lx=None, ly=None, ha="left"):
        ax.annotate(
            "", xy=(x2, y2), xytext=(x1, y1),
            arrowprops=dict(arrowstyle="-|>,head_length=0.45,head_width=0.28",
                            color="#334155", lw=1.1, shrinkA=2, shrinkB=2),
        )
        if label:
            tx = (x1 + x2) / 2 if lx is None else lx
            ty = (y1 + y2) / 2 if ly is None else ly
            ax.text(tx, ty, label, ha=ha, va="center", fontsize=7.2,
                    fontweight="bold", color="#334155")

    box(0.12, 4.82, 9.76, 1.00,
        "1. Capability-Aware Stateful Generator & Stress Drivers",
        "Precondition-guarded writes & queries (full / columnar / scalar)   |   Inline MR3 filter rewrites (8 rules)\n"
        "Optimizer stress profile   |   High-dim traversal (d = 128)   |   Async writes (wait=false) + concurrent reader",
        fc="#eff6ff", ec="#2563eb")

    box(0.12, 3.12, 5.78, 1.28,
        "2a. Pluggable Production VDBMS Adapters (SUT)",
        "Qdrant (1.10.1–1.20.3): Rust segments, CoW proxy, hard-kill WAL\n"
        "ChromaDB (1.5.9): SQLite + WAL + HNSWlib (ANN-only)\n"
        "LanceDB (0.42.1): Arrow/Lance MVCC + optimize() + scalar indexes\n"
        "DuckDB-VSS (2.0.1): C++ row-groups + persistent HNSW + compact",
        fc="#fffbeb", ec="#d97706")

    box(6.14, 3.12, 3.74, 1.28,
        r"2b. Reference Model $\mathcal{M}_\Theta$",
        "Brute-force exact k-NN + 2VL filters\n"
        "Runtime params: null-delete, exact-mode\n"
        "Adapter-bridged dedup & COALESCE\n"
        "1.4–1.9% sync share (n ≈ 190)",
        fc="#ecfdf5", ec="#059669")

    box(0.12, 1.38, 3.14, 1.30,
        "3a. Model-Free MRs & Algebra",
        "MR1 Idempotence  |  MR2 Order\n"
        "MR3 Equiv. Filters  |  MR4 Fresh Load\n"
        "MR5 Index Transp.  |  MR7 Reopen*\n"
        "MR6 Contradiction, TLP-V, Range",
        fc="#f5f3ff", ec="#7c3aed")

    box(3.46, 1.38, 3.20, 1.30,
        "3b. Exact Per-Query Oracles",
        "O1 Phantom  |  O2 Filter  |  O3 Complete\n"
        "O4 Count  |  O5 Exact top-k (if exact)\n"
        "O6 Score  |  O7/O8 Payload & Vector\n"
        "O9 Order & Unique  |  E1 No Exception",
        fc="#f0f9ff", ec="#0284c7")

    box(6.86, 1.38, 3.02, 1.30,
        "3c. Temporal & Approximate",
        "O10 Async Convergence\n"
        "O11 No-Phantom / No-Torn Reads\n"
        "───────────────────\n"
        "A1/A2 ANN Recall (Warn only)",
        fc="#fef2f2", ec="#dc2626")

    box(0.12, 0.08, 9.76, 0.88,
        "4. Reproducibility-Gated 3-Phase Delta Debugging & Reproducer Export",
        "3× replay flakiness score  →  Phase 1: ddmin  →  Phase 2: batch-point pruning  →  Phase 3: 1-minimal fixpoint\n"
        "Emits standalone Qdrant Python reproducer scripts (*MR7 active on ChromaDB, LanceDB, DuckDB-VSS)",
        fc="#f8fafc", ec="#475569")

    arrow(3.01, 4.82, 3.01, 4.40, "valid ops", lx=3.13, ly=4.61, ha="left")
    arrow(8.01, 4.82, 8.01, 4.40, "lock-step", lx=8.13, ly=4.61, ha="left")

    arrow(1.69, 3.12, 1.69, 2.68, "per seq", lx=1.81, ly=2.90, ha="left")
    arrow(4.78, 3.12, 4.78, 2.68, "SUT obs.", lx=4.66, ly=2.90, ha="right")
    arrow(6.48, 3.12, 5.56, 2.68, "expected", lx=6.18, ly=2.87, ha="left")
    arrow(8.37, 3.12, 8.37, 2.68, "history / ANN", lx=8.49, ly=2.90, ha="left")

    arrow(1.69, 1.38, 2.75, 0.96, "MR violation", lx=1.95, ly=1.14, ha="right")
    arrow(5.06, 1.38, 5.06, 0.96, "exact violation", lx=5.18, ly=1.17, ha="left")
    arrow(8.37, 1.38, 7.35, 0.96, "temporal viol.", lx=8.12, ly=1.14, ha="left")

    save_fig(fig, "fig_architecture")


def make_fault20_heatmap() -> None:
    runs_path = ROOT / "results" / "journal" / "runs.jsonl"
    rows = [json.loads(line) for line in runs_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    by_cf = defaultdict(list)
    faults_set = set()
    for r in rows:
        if r.get("fault"):
            by_cf[(r["config"], r["fault"])].append(r)
            faults_set.add(r["fault"])

    faults = sorted(faults_set, key=lambda x: int(x[1:3]))
    short_faults = [f[:3] for f in faults]

    configs = [
        ("vecc_v2", "Full (vecc_v2)"),
        ("stateful_query", "Stateful query"),
        ("mr_only", "History + E1"),
        ("without_mr6", "History w/o MR6"),
        ("random_full", "Random + query"),
        ("stateful_crash", "Stateful E1 only"),
        ("random_crash", "Random E1 only"),
    ]

    mat = np.zeros((len(configs), len(faults)), dtype=float)
    labels = [["" for _ in faults] for _ in configs]
    row_labels = []

    for ci, (ckey, clabel) in enumerate(configs):
        tot_hits = 0
        for fi, fkey in enumerate(faults):
            recs = by_cf[(ckey, fkey)]
            hits = [r for r in recs if r.get("findings", 0) > 0]
            h = len(hits)
            tot_hits += h
            mat[ci, fi] = h
            if h == 0:
                labels[ci][fi] = "0/3"
            else:
                seqs = sorted(r["sequences"] for r in hits)
                med = float(np.median(seqs))
                med_s = f"{int(med)}" if med.is_integer() else f"{med:.1f}"
                labels[ci][fi] = f"{h}/3\n({med_s})"
        row_labels.append(f"{clabel} ({tot_hits}/60)")

    fig, ax = plt.subplots(figsize=(6.8, 3.05))
    ax.imshow(mat, cmap=plt.cm.Blues, vmin=0, vmax=3.2, aspect="auto")

    for ci in range(len(configs)):
        for fi in range(len(faults)):
            val = mat[ci, fi]
            txt_color = "#ffffff" if val >= 2.5 else "#0f172a"
            weight = "bold" if val >= 2.5 else "normal"
            ax.text(fi, ci, labels[ci][fi], ha="center", va="center",
                    fontsize=5.8, color=txt_color, fontweight=weight, linespacing=1.12)

    ax.set_xticks(np.arange(-0.5, len(faults), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(configs), 1), minor=True)
    ax.grid(which="minor", color="#ffffff", linestyle="-", linewidth=0.9)
    ax.tick_params(which="minor", bottom=False, left=False)

    ax.axvline(13.5, color="#b91c1c", linestyle="--", linewidth=1.2)
    ax.text(6.5, -0.78, "Original defect-study faults (F01–F14)", ha="center", va="bottom",
            fontsize=7.6, fontweight="bold", color="#1e3a5f")
    ax.text(16.5, -0.78, "Extended faults (F15–F20)", ha="center", va="bottom",
            fontsize=7.6, fontweight="bold", color="#991b1b")

    ax.set_xticks(range(len(faults)))
    ax.set_xticklabels(short_faults, fontsize=6.9, fontweight="bold")
    ax.set_yticks(range(len(configs)))
    ax.set_yticklabels(row_labels, fontsize=7.2)

    for spine in ax.spines.values():
        spine.set_visible(False)

    save_fig(fig, "fig_fault20_heatmap")


def make_qdrant_history() -> None:
    def load_csv(path: Path):
        out = {}
        with path.open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                out[row["server"]] = (int(row["violating_sequences"]), int(row["sequences"]))
        return out

    v_all = load_csv(ROOT / "results" / "versions" / "versions.csv")
    v_noreb = load_csv(ROOT / "results" / "versions_no_rebuild" / "versions.csv")
    releases = list(v_all.keys())

    x = np.arange(len(releases))
    w = 0.36

    all_pct, all_lo, all_hi = [], [], []
    nr_pct, nr_lo, nr_hi = [], [], []
    for rel in releases:
        k1, n1 = v_all[rel]
        p1 = 100.0 * k1 / n1
        lo1, hi1 = wilson_ci(k1, n1)
        all_pct.append(p1)
        all_lo.append(p1 - 100.0 * lo1)
        all_hi.append(100.0 * hi1 - p1)

        k2, n2 = v_noreb[rel]
        p2 = 100.0 * k2 / n2
        lo2, hi2 = wilson_ci(k2, n2)
        nr_pct.append(p2)
        nr_lo.append(p2 - 100.0 * lo2)
        nr_hi.append(100.0 * hi2 - p2)

    fig, ax = plt.subplots(figsize=(6.6, 2.75))

    ax.axvspan(4.55, 11.55, color="#fef3c7", alpha=0.65, zorder=0,
               label="D3 active span (1.15.0–1.19.2; fixed in 1.20.0)")

    ax.bar(x - w / 2, all_pct, width=w, color="#1d4ed8", alpha=0.92, zorder=3,
           label="All operations (D1 + D2, n = 40)")
    ax.errorbar(x - w / 2, all_pct, yerr=[all_lo, all_hi], fmt="none",
                ecolor="#0f172a", elinewidth=0.9, capsize=2.2, zorder=4)

    ax.bar(x + w / 2, nr_pct, width=w, color="#7dd3fc", edgecolor="#0284c7", linewidth=0.5, zorder=3,
           label="Without index rebuild (D2 only, n = 40)")
    ax.errorbar(x + w / 2, nr_pct, yerr=[nr_lo, nr_hi], fmt="none",
                ecolor="#0f172a", elinewidth=0.9, capsize=2.2, zorder=4)

    ax.axvline(7.5, color="#0369a1", linestyle=":", linewidth=1.15, zorder=2)
    ax.text(7.58, 108, "D2 fixed\n(1.18.1)", color="#0369a1", fontsize=7.0,
            fontweight="bold", va="top", ha="left")

    ax.axvline(9.5, color="#b91c1c", linestyle="--", linewidth=1.15, zorder=2)
    ax.text(9.58, 108, "D1 fixed\n(1.19.1)", color="#b91c1c", fontsize=7.0,
            fontweight="bold", va="top", ha="left")

    ax.set_ylabel("Violating sequences (%) ± 95% CI")
    ax.set_xticks(x)
    ax.set_xticklabels(releases, rotation=32, ha="right", fontsize=7.6)
    ax.set_ylim(0, 115)
    ax.set_xlim(-0.6, len(releases) - 0.35)
    ax.yaxis.grid(True, linestyle="--", alpha=0.4, color="#94a3b8", zorder=1)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.18), ncol=3,
              frameon=False, fontsize=7.2, columnspacing=1.0, handletextpad=0.45)

    save_fig(fig, "fig_qdrant_history_ci")


def make_crossvendor_matrix() -> None:
    engines = ["Qdrant\n(1.20.3)", "ChromaDB\n(1.5.9)", "LanceDB\n(0.42.1)", "DuckDB-VSS\n(2.0.1)"]

    native_rows = [
        ("C2  Batch duplicate ID", [
            ("Last-wins", "pass"), ("Error (DupID)", "warn"),
            ("Both rows", "warn"), ("First-wins", "warn")]),
        ("C3  Delete missing ID", [
            ("No-op", "pass"), ("No-op", "pass"),
            ("No-op", "pass"), ("No-op", "pass")]),
        ("C4  Null payload semantics", [
            ("Path-dep.", "warn"), ("Stripped", "warn"),
            ("SQL NULL", "warn"), ("SQL NULL", "warn")]),
        ("C5  Negation on missing key", [
            ("2-valued", "pass"), ("Op.-dep. (2/3)", "warn"),
            ("3-valued SQL", "warn"), ("3-valued SQL", "warn")]),
        ("C6  Indexed contradiction", [
            ("Pass (1.20.0*)", "pass"), ("Pass", "pass"),
            ("Pass", "pass"), ("Pass", "pass")]),
        ("C7  Type strict (bool ≠ int)", [
            ("Strict", "pass"), ("Strict", "pass"),
            ("Typed schema", "pass"), ("Typed schema", "pass")]),
        ("C8  Zero-vector Cosine", [
            ("0.0 sim", "pass"), ("1.0 dist", "pass"),
            ("Dropped", "warn"), ("NaN dist", "warn")]),
        ("C10 Native array metadata", [
            ("Native", "pass"), ("Native", "pass"),
            ("Native (List)", "pass"), ("Native (List)", "pass")]),
        ("C11 Exact search bypass", [
            ("exact=true", "pass"), ("ANN only", "warn"),
            ("bypass_index", "pass"), ("Scan expr", "pass")]),
    ]
    campaign_rows = [
        ("L1  Sync write visibility", [
            ("Exact", "pass"), ("Exact", "pass"),
            ("Exact", "pass"), ("Exact", "pass")]),
        ("L2  Range boundary exact", [
            ("Exact", "pass"), ("Exact", "pass"),
            ("Exact", "pass"), ("Exact", "pass")]),
        ("L3  Persist / reopen / restart", [
            ("Pass (Restart)", "pass"), ("Pass (MR7)", "pass"),
            ("Pass (MR7)", "pass"), ("Pass (MR7)", "pass")]),
        ("L4  Idempotent compact (MR1)", [
            ("Pass", "pass"), ("Pass", "pass"),
            ("Pass (optimize)", "pass"), ("Segfault", "fail")]),
    ]

    all_rows = native_rows + [None] + campaign_rows

    palette = {
        "pass": ("#dcfce7", "#14532d"),
        "warn": ("#fef3c7", "#78350f"),
        "fail": ("#fecaca", "#7f1d1d"),
    }

    fig, ax = plt.subplots(figsize=(7.2, 4.75))
    n_slots = len(all_rows)
    ax.set_xlim(-2.65, 4.08)
    ax.set_ylim(-0.90, n_slots + 1.25)
    ax.axis("off")

    for ci, eng in enumerate(engines):
        ax.text(ci + 0.5, n_slots + 0.45, eng, ha="center", va="bottom",
                fontsize=8.3, fontweight="bold", color="#0f172a")

    ax.text(-2.60, n_slots + 0.02, "Native API Probes",
            ha="left", va="bottom", fontsize=7.4, fontweight="bold", color="#334155")

    for ri, item in enumerate(all_rows):
        y = n_slots - 1 - ri
        if item is None:
            ax.plot([-2.60, 4.00], [y + 0.58, y + 0.58], color="#94a3b8", lw=0.8, ls="--")
            ax.text(-2.60, y + 0.14, "Campaign & Lifecycle Observations",
                    ha="left", va="bottom", fontsize=7.4, fontweight="bold", color="#334155")
            continue
        rlabel, cells = item
        ax.text(-0.08, y + 0.42, rlabel, ha="right", va="center",
                fontsize=7.6, color="#0f172a")
        for ci, (txt, st) in enumerate(cells):
            fc, tc = palette[st]
            rect = patches.FancyBboxPatch(
                (ci + 0.04, y + 0.08), 0.92, 0.68,
                boxstyle="round,pad=0.02,rounding_size=0.05",
                facecolor=fc, edgecolor="none",
            )
            ax.add_patch(rect)
            fw = "bold" if st == "fail" else "normal"
            ax.text(ci + 0.5, y + 0.42, txt, ha="center", va="center",
                    fontsize=7.1, color=tc, fontweight=fw)

    leg_items = [
        ("Conformant / Exact", "#dcfce7", 1.85),
        ("Engine dialect / under-specified", "#fef3c7", 2.55),
        ("Crash defect", "#fecaca", 1.50),
    ]
    lx = -1.95
    for label, fc, step in leg_items:
        ax.add_patch(patches.Rectangle((lx, -0.62), 0.24, 0.26, facecolor=fc, edgecolor="#cbd5e1", lw=0.4))
        ax.text(lx + 0.32, -0.49, label, ha="left", va="center", fontsize=7.5, color="#1e293b")
        lx += step

    save_fig(fig, "fig_crossvendor_matrix")


def make_overhead() -> None:
    data = json.loads((ROOT / "results" / "journal" / "qdrant_extended.json").read_text(encoding="utf-8"))
    rows = data["overhead_sweep"]
    dims = [r["dim"] for r in rows]
    sut = [r["sut_sec"] for r in rows]
    mod = [r["ref_sec"] for r in rows]
    pct = [r["ref_overhead_pct"] for r in rows]
    ops_s = [r["ops_per_sec"] for r in rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(6.6, 2.45))
    x = np.arange(len(dims))

    ax1.bar(x, sut, width=0.52, color="#2563eb", alpha=0.88, label="Qdrant SUT wall time")
    ax1.bar(x, mod, bottom=sut, width=0.52, color="#f97316", label=r"Reference model $\mathcal{M}_\Theta$")
    for i, (s, m, p) in enumerate(zip(sut, mod, pct)):
        ax1.text(i, s + m + 1.5, f"{p:.2f}%", ha="center", va="bottom",
                 fontsize=7.6, fontweight="bold", color="#9a3412")
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"d={d}" for d in dims])
    ax1.set_ylabel("Wall-clock time (s, 200 sync ops)")
    ax1.set_ylim(0, max(s + m for s, m in zip(sut, mod)) * 1.18)
    ax1.set_title("(a) Model share (n ≈ 190, excl. MR replays)", fontsize=8.4)
    ax1.yaxis.grid(True, linestyle="--", alpha=0.4, color="#94a3b8")
    ax1.set_axisbelow(True)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper left", frameon=True, framealpha=0.92, fontsize=7.3)

    ax2.plot(x, ops_s, marker="o", markersize=5.5, linewidth=1.8, color="#15803d")
    for i, v in enumerate(ops_s):
        ax2.text(i, v + 0.45, f"{v:.1f}", ha="center", va="bottom",
                 fontsize=7.6, color="#14532d", fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels([f"d={d}" for d in dims])
    ax2.set_ylabel("Throughput (ops / sec)")
    ax2.set_ylim(0, max(ops_s) * 1.22)
    ax2.set_title("(b) Synchronous throughput vs. dimension", fontsize=8.4)
    ax2.yaxis.grid(True, linestyle="--", alpha=0.4, color="#94a3b8")
    ax2.set_axisbelow(True)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout(w_pad=1.8)
    save_fig(fig, "fig_overhead_scalability")


if __name__ == "__main__":
    make_architecture()
    make_fault20_heatmap()
    make_qdrant_history()
    make_crossvendor_matrix()
    make_overhead()
    print("Generated all 5 figures in", OUT_DIR)
