# Results dashboard

A Next.js companion to the paper. Every number is read from `../results/` when the app starts or builds; nothing is hard-coded except the list of findings in `lib/data.ts`.

```
cd dashboard
npm install
npm run dev        # http://localhost:3100
```

`npm run dev` and `npm run build` run `scripts/sync-data.mjs` first, which rebuilds `data/results.json` from the experiment outputs.

| Page | Contents |
|---|---|
| `/` | Findings, defect windows across Qdrant releases, seeded-fault summary |
| `/method` | Pipeline, Θ, oracle catalogue, theorem statements |
| `/qdrant` | Per-release violation rates with Wilson CIs, ablation, D1 persistence, D3 bisection, 1.20.3 stress tests |
| `/engines` | Contract audit across four engines, campaigns, DuckDB crash rates, LanceDB version table |
| `/benchmark` | 20 × 5 detection heatmap, run-level and fault-level tests |
| `/reproduce` | Runs the scripts in `../reproducers/` with `../.venv` and streams their output |

The reproducer route only runs the whitelisted scripts in `lib/reproducers.ts`, and the Qdrant script only accepts a localhost URL. To rename the project, edit `lib/meta.ts`.
