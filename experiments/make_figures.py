"""Render the fault-detection matrix (paper Figure 1).
    python experiments/make_figures.py results/prelim
"""
import os, sys
import numpy as np, pandas as pd
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt

R = sys.argv[1] if len(sys.argv) > 1 else "results/prelim"
e1 = pd.read_csv(os.path.join(R, "e1_fault_detection.csv"))
cfg_order = ["vecc", "random_full", "stateful_crash", "random_crash"]
cfg_label = ["VecContract", "Random ops + all oracles", "Stateful ops + crash oracle", "Random API + crash oracle"]
faults = sorted(e1.fault.unique())
reps = e1.rep.nunique()
det = e1.pivot_table(index="fault", columns="config", values="detected", aggfunc="sum").reindex(index=faults, columns=cfg_order)
med = e1[e1.detected == 1].pivot_table(index="fault", columns="config", values="sequences_to_detect", aggfunc="median").reindex(index=faults, columns=cfg_order)
tot = det.sum(axis=0)
mpl.rcParams.update({"font.size": 7, "font.family": "DejaVu Sans"})
cmap = mpl.colors.LinearSegmentedColormap.from_list("det", ["#f2f2f2", "#9ecae1", "#3182bd", "#08519c"])
D, M = det.values.T, med.values.T
fig, ax = plt.subplots(figsize=(7.0, 1.95))
ax.imshow(D, cmap=cmap, vmin=0, vmax=reps, aspect="auto")
for i in range(D.shape[0]):
    for j in range(D.shape[1]):
        d, m = int(D[i, j]), M[i, j]
        ax.text(j, i, f"{d}/{reps}" + (f"\n{int(m)}" if d and not np.isnan(m) else ""), ha="center", va="center",
                fontsize=6, color="white" if d >= 2 else "#222222")
ax.set_xticks(range(len(faults))); ax.set_xticklabels([f.split("_")[0] for f in faults]); ax.xaxis.tick_top()
ax.set_yticks(range(len(cfg_order)))
ax.set_yticklabels([f"{l}  ({int(t)}/{reps*len(faults)})" for l, t in zip(cfg_label, tot.values)])
ax.tick_params(length=0)
for s in ax.spines.values():
    s.set_visible(False)
fig.tight_layout()
fig.savefig(os.path.join(R, "fig_fault_detection.pdf")); fig.savefig(os.path.join(R, "fig_fault_detection.png"), dpi=300)
print("wrote", os.path.join(R, "fig_fault_detection.pdf"))
