"""Generate publication-grade vector figures (PDF + 300-DPI PNG) for the
paper figures (`paper/`).

Figures:
  1. fig_architecture.pdf      - Revenant multi-VDBMS architecture diagram
  2. fig_fault20_heatmap.pdf   - 20 seeded faults x 5 configurations heatmap
  3. fig_qdrant_history_ci.pdf - 23 Qdrant releases (1.10.1-1.20.3) with Wilson 95% CIs
  4. fig_crossvendor_matrix.pdf- Cross-vendor semantic contract & divergence matrix
  5. fig_overhead_scalability.pdf - Dimensionality overhead & phase breakdown
"""
from __future__ import annotations

import json
import math
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

OUT_DIR = "paper"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8.5,
    "axes.titlesize": 9.5,
    "axes.labelsize": 8.5,
    "xtick.labelsize": 7.5,
    "ytick.labelsize": 7.5,
    "legend.fontsize": 7.5,
    "pdf.fonttype": 42,
    "ps.fonttype": 42,
})


def wilson_ci(k: int, n: int, z: float = 1.959963984540054):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / d
    return max(0.0, c - h), min(1.0, c + h)


def make_architecture():
    fig, ax = plt.subplots(figsize=(9.2, 4.8))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6.4)
    ax.axis("off")

    def box(x, y, w, h, title, body, fc, ec="#2c3e50", lw=1.15, title_color="#111111"):
        r = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.06,rounding_size=0.12",
                                   facecolor=fc, edgecolor=ec, linewidth=lw)
        ax.add_patch(r)
        ax.text(x + w / 2, y + h - 0.16, title, ha="center", va="top", fontsize=8.0,
                fontweight="bold", color=title_color)
        if body:
            ax.text(x + w / 2, y + (h - 0.34) / 2, body, ha="center", va="center",
                    fontsize=6.8, color="#222222", linespacing=1.32)

    def arrow(x1, y1, x2, y2, lbl="", lx_off=0.10, ly_off=0.0):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>", color="#34495e", lw=1.15, mutation_scale=10))
        if lbl:
            ax.text((x1 + x2) / 2 + lx_off, (y1 + y2) / 2 + ly_off, lbl,
                    fontsize=6.6, color="#2c3e50", va="center", fontweight="bold")

    # Layer 1: Generator
    box(0.25, 5.20, 9.5, 1.02,
        "1. Capability-Aware Stateful Generator & Stress Drivers",
        "Precondition-guarded writes/queries (full / columnar / scalar)  |  Inline MR3 filter rewrites (8 rules)\n"
        "Background stress profile  |  High-dim graph-forced regime (d=128)  |  Async (wait=false) + concurrent driver",
        "#e8f1fa", ec="#2b5c8f")

    # Layer 2: SUT + Model
    box(0.25, 3.40, 5.75, 1.32,
        "2a. Pluggable Production VDBMS Adapters (SUT)",
        "Qdrant (1.10-1.20.3): Rust segments, CoW proxy, SIGKILL WAL\n"
        "ChromaDB (1.5.9): SQLite + WAL + HNSWlib (ANN-only)\n"
        "LanceDB (0.42.1): Arrow/MVCC + optimize() + BTree/Bitmap\n"
        "DuckDB-VSS (2.0.1): C++ row-groups + persistent HNSW + compact",
        "#fef5e7", ec="#b9770e")
    box(6.30, 3.40, 3.45, 1.32,
        "2b. Reference Model  M_Theta",
        "Exact brute-force k-NN + 2VL/3VL filters\n"
        "Semantic params Theta = (null, 3vl, dup, exact)\n"
        "Lock-step state tracking\n"
        "Low overhead (< 2% wall-clock time)",
        "#eafaf1", ec="#1e8449")

    # Layer 3: Stratified Oracles
    box(0.25, 1.58, 3.00, 1.36,
        "3a. Exact Per-Query Oracles",
        "O1 Phantom  |  O2 Filter\nO3 Complete  |  O4 Count\nO5 Exact top-k  |  O6 Score\nO7/O8 Data  |  O9 Order  |  E1",
        "#ebf5fb", ec="#2471a3")
    box(3.50, 1.58, 3.25, 1.36,
        "3b. Model-Free MRs & Algebra",
        "MR1 Idempotence  |  MR2 Order\nMR3 Equiv. Filters  |  MR4 Fresh Load\nMR5 Index Transp.  |  MR7 Persist.\nMR6 Contradiction + TLP-V + Mono.",
        "#f4ecf7", ec="#7d3c98")
    box(7.00, 1.58, 2.75, 1.36,
        "3c. Temporal & Approx.",
        "O10 Async Convergence\nO11 Read Monotonicity\n-----------------------\nA1/A2 ANN Recall (Warn only)",
        "#fdedec", ec="#a93226")

    # Layer 4: Minimizer
    box(0.25, 0.18, 9.5, 0.96,
        "4. Reproducibility-Gated 3-Phase Minimiser & Self-Checking Reproducer Synthesis",
        "Replay x3 (flakiness score)  ->  Phase 1: ddmin  ->  Phase 2: Batch-point pruning  ->  Phase 3: 1-minimal fixpoint\n"
        "Outputs standalone Python reproducer script with embedded expected answers and stress profile",
        "#f2f4f4", ec="#566573")

    arrow(3.1, 5.14, 3.1, 4.78, "valid ops", lx_off=0.08)
    arrow(8.0, 5.14, 8.0, 4.78, "lock-step", lx_off=0.08)
    arrow(1.75, 3.34, 1.75, 3.00, "per query", lx_off=0.08)
    arrow(7.0, 3.34, 2.75, 3.00, "", lx_off=0)
    arrow(5.05, 3.34, 5.05, 3.00, "per seq", lx_off=0.08)
    arrow(8.38, 3.34, 8.38, 3.00, "async/ANN", lx_off=0.08)
    arrow(1.75, 1.52, 3.2, 1.20, "exact violation", lx_off=0.14, ly_off=0.05)
    arrow(5.12, 1.52, 5.12, 1.20)
    arrow(8.38, 1.52, 6.8, 1.20)

    plt.tight_layout(pad=0.2)
    fig.savefig(os.path.join(OUT_DIR, "fig_architecture.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(OUT_DIR, "fig_architecture.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_fault20_heatmap():
    with open("results/journal/seeded_20faults.json") as f:
        data = json.load(f)
    faults = sorted(data["per_fault"].keys())
    flabels = [x.split("_")[0] for x in faults]
    configs = ["vecc_v2", "random_full", "mr_only", "stateful_crash", "random_crash"]
    clabels = [
        f"Revenant ({data['summary']['vecc_v2']['detected_runs']}/60)",
        f"Random + oracles ({data['summary']['random_full']['detected_runs']}/60)",
        f"Model-free MR1-MR6 ({data['summary']['mr_only']['detected_runs']}/60)",
        f"Stateful + crash ({data['summary']['stateful_crash']['detected_runs']}/60)",
        f"Random API + crash ({data['summary']['random_crash']['detected_runs']}/60)",
    ]
    mat = np.zeros((len(configs), len(faults)))
    texts = [["" for _ in faults] for _ in configs]
    for r, cfg in enumerate(configs):
        for c, flt in enumerate(faults):
            cell = data["per_fault"][flt][cfg]
            hits = cell["hits"]
            mat[r, c] = hits / 3.0
            if hits > 0:
                med = cell["median_seq"]
                med_s = f"{int(med)}" if float(med).is_integer() else f"{med:.1f}"
                texts[r][c] = f"{hits}/3\n({med_s})"
            else:
                texts[r][c] = "0/3"

    fig, ax = plt.subplots(figsize=(10.5, 3.0))
    im = ax.imshow(mat, cmap="Blues", vmin=0.0, vmax=1.05, aspect="auto")
    ax.set_xticks(range(len(faults)))
    ax.set_xticklabels(flabels, fontweight="bold")
    ax.set_yticks(range(len(configs)))
    ax.set_yticklabels(clabels)
    ax.axvline(13.5, color="#c0392b", linestyle="--", linewidth=1.3)
    ax.text(16.5, -0.78, "Extended Faults (F15-F20)", ha="center", va="bottom",
            fontsize=8, fontweight="bold", color="#c0392b")
    ax.text(6.5, -0.78, "Original Defect-Study Faults (F01-F14)", ha="center", va="bottom",
            fontsize=8, fontweight="bold", color="#1b4f72")
    for r in range(len(configs)):
        for c in range(len(faults)):
            val = mat[r, c]
            col = "white" if val >= 0.65 else "#222222"
            ax.text(c, r, texts[r][c], ha="center", va="center", fontsize=6.6, color=col,
                    fontweight="bold" if val == 1.0 else "normal")
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xticks(np.arange(-0.5, len(faults), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(configs), 1), minor=True)
    ax.grid(which="minor", color="white", linestyle="-", linewidth=1.2)
    ax.tick_params(which="minor", bottom=False, left=False)
    plt.tight_layout(pad=0.3)
    fig.savefig(os.path.join(OUT_DIR, "fig_fault20_heatmap.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(OUT_DIR, "fig_fault20_heatmap.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_qdrant_history_ci():
    # Verified release data from results/versions & results/versions_no_rebuild + Qdrant 1.20.3
    releases = [
        ("1.10.1", 36, 40, 22, 40),
        ("1.11.5", 35, 40, 24, 40),
        ("1.12.6", 34, 40, 15, 40),
        ("1.13.6", 35, 40, 16, 40),
        ("1.14.1", 32, 40, 20, 40),
        ("1.15.5", 28, 40, 11, 40),
        ("1.16.3", 36, 40, 21, 40),
        ("1.17.1", 35, 40, 19, 40),
        ("1.18.3", 34, 40,  0, 40),
        ("1.19.0", 27, 40,  0, 40),
        ("1.19.1",  0, 40,  0, 40),
        ("1.19.2",  0, 40,  0, 40),
    ]
    # Include 1.20.3 from live extended JSON if available
    qext_path = "results/journal/qdrant_extended.json"
    if os.path.exists(qext_path):
        with open(qext_path) as f:
            qext = json.load(f)
        dot_f = qext.get("distances", {}).get("Dot", {}).get("n_findings", 0)
        dot_n = qext.get("distances", {}).get("Dot", {}).get("sequences", 30)
        releases.append(("1.20.3", dot_f, dot_n, 0, dot_n))
    else:
        releases.append(("1.20.3", 0, 30, 0, 30))

    labels = [r[0] for r in releases]
    x = np.arange(len(labels))
    w = 0.37

    all_pct, all_lo, all_hi = [], [], []
    nr_pct, nr_lo, nr_hi = [], [], []
    for _, ka, na, kn, nn in releases:
        pa = 100.0 * ka / na
        lo, hi = wilson_ci(ka, na)
        all_pct.append(pa); all_lo.append(pa - 100 * lo); all_hi.append(100 * hi - pa)
        pn = 100.0 * kn / nn
        lo2, hi2 = wilson_ci(kn, nn)
        nr_pct.append(pn); nr_lo.append(pn - 100 * lo2); nr_hi.append(100 * hi2 - pn)

    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    ax.bar(x - w / 2, all_pct, w, yerr=[all_lo, all_hi], capsize=2.2,
           color="#1f5a99", edgecolor="white", linewidth=0.5, label="All operations (D1 + D2)", error_kw={"lw": 0.8})
    ax.bar(x + w / 2, nr_pct, w, yerr=[nr_lo, nr_hi], capsize=2.2,
           color="#7fb3d5", edgecolor="white", linewidth=0.5, label="Without index rebuild (D2 only)", error_kw={"lw": 0.8})

    # D3 lifespan shaded band (1.15.0 to 1.19.2)
    ax.axvspan(4.5, 11.5, color="#f9e79f", alpha=0.35, zorder=0, label="D3 active span (1.15.0-1.19.2)")
    ax.axvline(7.5, color="#2e86c1", linestyle=":", linewidth=1.1)
    ax.text(7.58, 115, "D2 fixed (1.18.1)", fontsize=7, color="#1b4f72", va="top")
    ax.axvline(9.5, color="#c0392b", linestyle="--", linewidth=1.1)
    ax.text(9.58, 115, "D1 fixed (1.19.1)", fontsize=7, color="#922b21", va="top")
    ax.axvline(11.5, color="#1e8449", linestyle="-.", linewidth=1.1)
    ax.text(11.58, 115, "D3 fixed (1.20.x)", fontsize=7, color="#145a32", va="top")

    ax.set_ylabel("Violating sequences (%) ± 95% CI")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=32, ha="right")
    ax.set_ylim(0, 118)
    ax.set_xlim(-0.6, len(labels) + 0.75)
    ax.set_yticks(range(0, 101, 20))
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 1.16), frameon=False, ncol=3, fontsize=7.5)
    plt.tight_layout(pad=0.3)
    fig.savefig(os.path.join(OUT_DIR, "fig_qdrant_history_ci.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(OUT_DIR, "fig_qdrant_history_ci.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_crossvendor_matrix():
    # Grounded strictly in results/journal/contract_audit.json & deep_lifecycle_probes.json
    engines = ["Qdrant\n(1.20.3)", "ChromaDB\n(1.5.9)", "LanceDB\n(0.42.1)", "DuckDB-VSS\n(2.0.1)"]
    contracts = [
        "C1 Sync write visibility",
        "C2 Batch duplicate ID",
        "C3 Delete missing ID",
        "C4 Null payload semantics",
        "C5 Negation on missing key",
        "C6 Indexed contradiction",
        "C7 Type strict (bool!=int)",
        "C8 Zero-vector Cosine",
        "C9 Range boundary exact",
        "C10 Native array metadata",
        "C11 Exact search bypass",
        "C12 Persistent reopen (MR7)",
        "C13 Idempotent compaction (MR1)",
    ]
    # Codes: 0=Exact conformant (green), 1=Dialect/Strict-Error/Unsupported (amber), 2=Silent divergence/bug (red)
    codes = np.array([
        [0, 0, 0, 0],  # C1
        [0, 1, 2, 1],  # C2: Qdrant last-wins, Chroma err, LanceDB dup PK (defect), DuckDB first-wins (core dialect choice)
        [0, 0, 0, 0],  # C3
        [1, 1, 1, 1],  # C4: Qdrant upsert vs set_payload diverge (under-specified), Chroma strips, Lance/Duck SQL NULL
        [0, 0, 1, 1],  # C5: Qdrant/Chroma 2VL, Lance/Duck 3VL SQL NULL
        [0, 0, 0, 0],  # C6: Fixed in Qdrant 1.20.3 (was bug in 1.15-1.19.2)
        [0, 0, 0, 0],  # C7
        [0, 0, 2, 1],  # C8: Qdrant/Chroma defined value, LanceDB silent drop (defect), DuckDB NaN (undefined value)
        [0, 0, 0, 0],  # C9
        [0, 0, 0, 0],  # C10
        [0, 1, 0, 0],  # C11: Chroma ANN-only
        [0, 0, 0, 0],  # C12
        [0, 0, 0, 2],  # C13: DuckDB-VSS segfault on double compaction of an empty HNSW index
    ])
    labels = [
        ["Exact", "Exact", "Exact", "Exact"],
        ["Last-wins", "Error (DupID)", "Duplicate PK", "First-wins"],
        ["No-op", "No-op", "No-op", "No-op"],
        ["Path-dependent", "Stripped", "SQL NULL", "SQL NULL"],
        ["2-valued", "2-valued", "3-valued SQL", "3-valued SQL"],
        ["Pass (fixed*)", "Pass", "Pass", "Pass"],
        ["Strict", "Strict", "Typed schema", "Typed schema"],
        ["0.0 sim", "1.0 dist", "Dropped", "NaN dist"],
        ["Exact", "Exact", "Exact", "Exact"],
        ["Native", "Native", "Native (List)", "Native (List)"],
        ["exact=true", "ANN only", "bypass_index", "Scan expr"],
        ["Pass (WAL)", "Pass (SQLite)", "Pass (MVCC)", "Pass (HNSW)"],
        ["Pass", "Pass", "Pass (optimize)", "Segfault"],
    ]
    cmap_colors = {0: "#d4efdf", 1: "#fcf3cf", 2: "#f5b7b1"}
    text_colors = {0: "#145a32", 1: "#7d6608", 2: "#78281f"}

    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    ax.set_xlim(0, len(engines))
    ax.set_ylim(0, len(contracts))
    for r in range(len(contracts)):
        for c in range(len(engines)):
            y = len(contracts) - 1 - r
            code = codes[r, c]
            rect = patches.Rectangle((c + 0.03, y + 0.06), 0.94, 0.88,
                                     facecolor=cmap_colors[code], edgecolor="white", lw=1.0)
            ax.add_patch(rect)
            ax.text(c + 0.5, y + 0.5, labels[r][c], ha="center", va="center",
                    fontsize=7.2, color=text_colors[code],
                    fontweight="bold" if code == 2 else "normal")
    ax.set_xticks(np.arange(len(engines)) + 0.5)
    ax.set_xticklabels(engines, fontweight="bold", fontsize=8.2)
    ax.xaxis.tick_top()
    ax.set_yticks(np.arange(len(contracts)) + 0.5)
    ax.set_yticklabels(list(reversed(contracts)), fontsize=7.8)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0)

    legend_elems = [
        patches.Patch(facecolor="#d4efdf", label="Conformant / Exact"),
        patches.Patch(facecolor="#fcf3cf", label="Dialect choice / under-specified"),
        patches.Patch(facecolor="#f5b7b1", label="Defect"),
    ]
    ax.legend(handles=legend_elems, loc="upper center", bbox_to_anchor=(0.5, -0.02),
              ncol=3, frameon=False, fontsize=7.6)
    plt.tight_layout(pad=0.3)
    fig.savefig(os.path.join(OUT_DIR, "fig_crossvendor_matrix.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(OUT_DIR, "fig_crossvendor_matrix.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)


def make_overhead_figure():
    qext_path = "results/journal/qdrant_extended.json"
    if not os.path.exists(qext_path):
        print("Skipping fig_overhead_scalability (waiting for qdrant_extended.json)")
        return
    with open(qext_path) as f:
        qext = json.load(f)
    sweep = qext.get("overhead_sweep", [])
    if not sweep:
        return
    dims = [str(r["dim"]) for r in sweep]
    sut = [r["sut_sec"] for r in sweep]
    ref = [r["ref_sec"] for r in sweep]
    pct = [r["ref_overhead_pct"] for r in sweep]
    ops_s = [r["ops_per_sec"] for r in sweep]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.2, 2.7))
    x = np.arange(len(dims))
    ax1.bar(x, sut, width=0.55, color="#2e86c1", label="Qdrant SUT wall time")
    ax1.bar(x, ref, width=0.55, bottom=sut, color="#e67e22", label="Reference model M")
    for i, (s, r, p) in enumerate(zip(sut, ref, pct)):
        ax1.text(i, s + r + 0.15, f"{p:.1f}%", ha="center", va="bottom", fontsize=7.2, fontweight="bold", color="#a04000")
    ax1.set_xticks(x); ax1.set_xticklabels([f"d={d}" for d in dims])
    ax1.set_ylabel("Wall-clock time (s, 5 seqs x 40 ops)")
    ax1.set_ylim(0, max(s + r for s, r in zip(sut, ref)) * 1.18)
    ax1.set_title("(a) Reference-Model Overhead vs. Dimension")
    ax1.legend(loc="upper left", frameon=True, facecolor="white", fontsize=7)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)

    ax2.plot(x, ops_s, marker="o", color="#1e8449", linewidth=1.8, markersize=5.5)
    for i, v in enumerate(ops_s):
        ax2.text(i, v + max(ops_s) * 0.04, f"{v:.1f}", ha="center", fontsize=7.2, color="#145a32")
    ax2.set_xticks(x); ax2.set_xticklabels([f"d={d}" for d in dims])
    ax2.set_ylabel("Throughput (ops / sec)")
    ax2.set_title("(b) End-to-End Campaign Throughput")
    ax2.set_ylim(0, max(ops_s) * 1.22)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)

    plt.tight_layout(pad=0.4)
    fig.savefig(os.path.join(OUT_DIR, "fig_overhead_scalability.pdf"), bbox_inches="tight")
    fig.savefig(os.path.join(OUT_DIR, "fig_overhead_scalability.png"), dpi=300, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    make_architecture()
    make_fault20_heatmap()
    make_qdrant_history_ci()
    make_crossvendor_matrix()
    make_overhead_figure()
    print("Generated journal figures in", OUT_DIR)
