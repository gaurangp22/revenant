"""Render the historical study figure: share of violating sequences per Qdrant release,
with all operations and without the index-rebuild operation.

    python experiments/make_version_figure.py results/versions results/versions_no_rebuild results/fig_versions.pdf
"""
import csv
import os
import sys

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt


def load(d):
    rows = list(csv.DictReader(open(os.path.join(d, "versions.csv"))))
    return {r["server"]: 100 * int(r["violating_sequences"]) / int(r["sequences"]) for r in rows}


def key(v):
    return tuple(int(x) for x in v.split("."))


full, norb = load(sys.argv[1]), load(sys.argv[2])
out = sys.argv[3]
vs = sorted(full, key=key)
mpl.rcParams.update({"font.size": 7, "font.family": "DejaVu Sans", "pdf.fonttype": 42})
fig, ax = plt.subplots(figsize=(3.45, 1.55))
x = range(len(vs))
w = 0.4
ax.bar([i - w / 2 for i in x], [full[v] for v in vs], w, color="#08519c", label="all operations")
ax.bar([i + w / 2 for i in x], [norb.get(v, 0) for v in vs], w, color="#9ecae1", label="without index rebuild")
for i, v in enumerate(vs):
    if full[v] == 0:
        ax.text(i - w / 2, 2, "0", ha="center", fontsize=6)
fix = next(i for i, v in enumerate(vs) if v == "1.19.1")
ax.axvline(fix - 0.5, color="#555555", lw=0.6, ls="--")
ax.text(fix - 0.45, 96, "fix", fontsize=6, va="top")
ax.set_xticks(list(x))
ax.set_xticklabels(vs, rotation=45, ha="right")
ax.set_ylabel("violating sequences (%)")
ax.set_ylim(0, 100)
ax.spines[["top", "right"]].set_visible(False)
ax.legend(frameon=False, fontsize=6, loc="upper left", bbox_to_anchor=(0.0, 1.18), ncol=2)
fig.tight_layout(pad=0.2)
fig.savefig(out)
fig.savefig(out.replace(".pdf", ".png"), dpi=300)
print("wrote", out)
