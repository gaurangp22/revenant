# VecContract 2.0: When Deleted Vectors Come Back

*Formal contract-aware stateful testing across vector database architectures*

[![VecContract demo](https://github.com/gaurangp22/research-/actions/workflows/demo.yml/badge.svg)](https://github.com/gaurangp22/research-/actions/workflows/demo.yml)
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/gaurangp22/research-)

Vector database management systems (VDBMSs) such as Qdrant, ChromaDB, LanceDB, and DuckDB-VSS answer
nearest-neighbour queries approximately, making silent logic bugs hard to distinguish from acceptable ANN
approximation. **VecContract 2.0** formalizes stateful VDBMS execution as a parameterized transition system
$\mathcal{M}_\Theta$, proves zero-false-positive soundness of exact logical and algebraic oracles modulo
explicit semantic parameters $\Theta$, and tests four architecturally distinct production VDBMSs:

- **documented contracts & exact per-query oracles (O1–O9, E1)** evaluated against a brute-force reference model;
- **model-free metamorphic & algebraic relations (MR1–MR7)** including idempotence, write commutativity,
  equivalent filter rewrites, fresh-collection equivalence, index transparency, **algebraic filter laws (MR6:
  contradiction absorption $P \land \neg P = \emptyset$, TLP-V query partitioning, range monotonicity)**, and
  **persistent storage reopen invariance (MR7)**;
- **asynchronous (`wait=false`) + concurrent reader/writer consistency oracles (O10, O11)** and
  **high-dimensional graph-forced testing ($d=128$)**;
- **reproducibility-gated 3-phase delta debugging** producing minimal, self-checking reproducer scripts.

**Authors:** Gaurang Pant, Shreya Singh, and Dr. Deepak, School of Computer Science and Engineering,
Galgotias University, India.

## Cross-Vendor & Qdrant Results

1. **Qdrant longitudinal study (23 releases, 1.10.1–1.20.3):**
   - **D1 (lost deletions, 1.10.1–1.19.0, fixed in 1.19.1, PR #10364):** Deletions during an optimisation are
     discarded when a configuration change cancels it; deleted points reappear permanently, surviving restarts
     and upgrades.
   - **D2 (dropped live points, 1.10.1–1.18.0, fixed in 1.18.1, PR #9116):** Exact filtered searches drop live
     points while an optimisation starts.
   - **D3 (ignored negation, 1.15.0–1.19.2, fixed in 1.20.x, PR #11075):** `must: [P], must_not: [P]` ignores
     negation on indexed fields.
   - **Qdrant 1.20.3 verification:** D3 confirmed fixed; zero lost acknowledged writes across 161 hard-kill
     crash-restarts; high-dimensional graph-forced ($d=128$, 500/500 vectors HNSW-indexed) and asynchronous
     concurrent suites executed.
2. **Cross-vendor contract audit & stateful testing (ChromaDB 1.5.9, LanceDB 0.42.1, DuckDB-VSS 2.0.1):**
   - **Four-way batch duplicate-ID incompatibility (`C2`):** Qdrant applies last-write-wins; ChromaDB raises
     `DuplicateIDError` (on both `upsert` and `delete`); **LanceDB 0.42.1 `merge_insert("id")` silently inserts
     both duplicate primary-key rows**, persisting across `optimize()` and reopen and violating O4/O9;
     **DuckDB-VSS 2.0.1 `INSERT OR REPLACE` applies first-write-wins**, silently discarding the newer row.
   - **Zero-vector Cosine divergence (`C8`):** **LanceDB 0.42.1 silently drops zero-norm vectors** from exact
     Cosine search while still counting them; **DuckDB-VSS 2.0.1 returns `NaN` distance**; Qdrant and ChromaDB
     handle zero vectors cleanly.
   - **Null & negation semantics (`C4`, `C5`):** Qdrant `set_payload(null)` deletes keys while `upsert(null)`
     stores `null`; ChromaDB strips keys on null; LanceDB and DuckDB-VSS use three-valued SQL NULL logic.
   - **Native C++ memory corruption in DuckDB-VSS 2.0.1 (`C13`):** `MR1_idempotence` triggers a native C++ heap-corruption / access-violation crash (`0xc0000374` / `0xc0000005`) in the persistent `vss` HNSW extension, delta-debugged to 4 operations.
3. **Expanded 20-fault statistical benchmark:** `vecc_v2` detects **60/60 runs (20/20 faults, median 1.0
   sequence, median 3-op shrunk reports)**, outperforming all ablations with Fisher's exact $p < 10^{-7}$ and
   Vargha–Delaney $\hat{A}_{12} \in [0.81, 1.00]$.

Standalone reproducers for all defects and cross-vendor divergences are in [`reproducers/`](reproducers/).
The draft journal manuscript (formatted with the standard `IEEEtran` journal template for submission) and figures are in [`paper/journal/`](paper/journal/).

| Experiment | Result | Files |
|---|---|---|
| 12 releases, 40 sequences each | 27-36 of 40 sequences violate a contract on every release up to 1.19.0, none after | `results/versions/`, `results/versions_no_rebuild/` |
| Release bisection with one client | D1 between 1.19.0 and 1.19.1, D2 between 1.18.0 and 1.18.1 | `results/bisect_fixed_client/`, `results/bisect_no_rebuild/` |
| Ablation on 1.19.0 | only full VecContract (31/40) and metamorphic relations alone (28/40) find D1; crash oracles find 0 | `results/real_bug/` |
| Lost deletion after idle, restart, upgrade | still lost in all three | `results/persistence.json` |
| Qdrant 1.19.2, 300 sequences, 3 distances | D3 found (by MR4/MR5); 18,017 operations | `results/current_*/`, `results/d3_versions.json` |
| Crash-restart (SIGKILL), 40 sequences on 1.19.2 | 396 restarts, no acknowledged write lost | `results/current_restart/` |
| 14 seeded faults, 3 runs each | all detected in 42/42 runs; reports of 2-6 operations; random API + crash oracle: 0 | `results/final_prelim/` |
| Documentation gap | `set_payload` with null removes the key; `upsert` stores null | `results/final_null/` |

Reproducers for the three defects are in `reproducers/`. `results/README.md` describes every result folder.

## Live dashboard (for demonstrations)

Start Docker Desktop, then double-click **`run_dashboard.bat`** (Windows) or run **`./run_dashboard.sh`**.
It starts Qdrant 1.19.2 and 1.19.0 in Docker and opens `http://localhost:8765`. The dashboard has four live
demos: deleted data coming back on 1.19.0, the D3 bug on the latest release, a planted bug being found and
shrunk, and a stress test. It also has interactive charts of every result. Without Docker, the charts and
the planted-bug demo still work.

## Run the demonstration

**Easiest:** start Docker Desktop, then double-click **`run_demo.bat`** (Windows) or run **`./run_demo.sh`**
(macOS/Linux). The first run installs everything; later runs take about 90 seconds. See **`docs/DEMO.md`** for a
demo-day guide with talking points, and `docs/demo_recorded_output.txt` for a recorded run.

**Option A: in the browser, nothing to install.** Click *Open in GitHub Codespaces* above. When the container
is ready (a few minutes the first time), run:

```bash
python scripts/demo.py
```

**Option B: on your own machine.** Needs Python 3.10+ and Docker.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate        # macOS / Linux
pip install -e ".[dev]"
docker compose up -d               # starts Qdrant 1.19.2 (port 6333) and 1.19.0 (port 6335)
python scripts/demo.py
```

Without Docker, `python scripts/demo.py --offline` runs the first two steps.

**Option C: just watch it.** Every push runs the full demonstration against a real Qdrant server on GitHub
Actions. Open the *Actions* tab to see the log and a summary table.

The demonstration has four steps (about 90 seconds in total):

1. the 63 unit tests;
2. a seeded fault (deleted points reappear after an index rebuild) is detected, and the failing 40-operation
   sequence is shrunk to 4 operations;
3. the real Qdrant server is tested while it vacuums, merges and re-indexes in the background, and keeps every
   contract;
4. the documentation gap: when the model follows the literal reading of the documentation, the server
   disagrees, and the behaviour is then shown directly (the same null value written with `upsert` is stored,
   written with `set_payload` it removes the key).

## Use the tool directly

```bash
python -m veccontract --target http://localhost:6333 --sequences 100 --ops 60 --out results/my_run
python -m veccontract --target :memory: --sequences 50       # qdrant-client local mode, no server needed
python -m veccontract --target fake --faults F02_stale_payload_index --sequences 50
python -m veccontract --help
```

Each run writes `summary.json`, `findings.jsonl` and one `repro_*.py` per finding. Run a reproducer with
`python repro_000_....py http://localhost:6333`.

## Reproduce the paper's results

```bash
python experiments/run_experiments.py --out results/final_prelim                 # seeded faults, false alarms, generation quality
python -m veccontract --target http://localhost:6333 --sequences 40 --ops 60 --out results/final_server
python -m veccontract --target http://localhost:6333 --sequences 20 --ops 60 --null-semantics store --out results/final_null
python experiments/optimizer_activity.py --url http://localhost:6333 --sequences 10 --out results/final_optimizer_activity.json
python experiments/make_figures.py results/final_prelim
```

The version study across Qdrant releases (Linux x86_64) uses `experiments/setup_versions.sh` and
`experiments/version_study.py`; its results are preliminary (see `results/README.md`).

## What is checked

| Oracle | Class | What it checks | Contract (paper Table 1) |
|---|---|---|---|
| O1 phantom point | exact | no deleted / never-inserted id is returned | Q1, Q7 |
| O2 filter soundness | exact | every result satisfies the filter | Q4 |
| O3 completeness | exact | scroll/retrieve return every matching point | Q1, Q4 |
| O4 count | exact | `count` equals the number of matching points | Q1, Q4 |
| O5 exact top-k | exact | `exact=true` search equals brute force (tie-aware) | Q5 |
| O6 score fidelity | exact | each returned score equals the true distance of that point | Q5, Q8 |
| O7/O8 payload/vector fidelity | exact | returned data equals the latest write | Q1, Q3 |
| O9 ordering | exact | results sorted by score, no duplicates | Q8 |
| E1 unexpected error | exact | a valid operation must not fail | – |
| MR3 equivalent filters | exact | logically equivalent filters give identical answers | Q4 |
| MR1 idempotence | exact | repeating every write leaves the final state unchanged | Q3 |
| MR2 order | exact | swapping commuting writes leaves the final state unchanged | Q2 |
| MR4 fresh rebuild | exact | mutated collection = fresh collection with the same data | Q6, Q7 |
| MR5 index transparency | exact | creating payload indexes does not change answers | Q6 |
| A1/A2 ANN recall | approximate | ANN recall@k ≥ threshold (warning only) | Q8 |

## Project layout

```
veccontract/
  filters.py        filter language, documented semantics, equivalence rewrites
  ops.py            operations; rendering as qdrant-client code
  reference.py      brute-force reference model
  generator.py      state-aware generator and the random baseline
  oracles.py        per-query oracles (exact and approximate)
  executor.py       runs a sequence on the database and the model in lock-step
  metamorphic.py    relations MR1, MR2, MR4, MR5
  shrink.py         delta debugging; reproducer scripts
  campaign.py       campaigns and the evaluated configurations
  adapters/         Qdrant (server or local mode) and the seeded-fault simulator
tests/              unit tests
experiments/        evaluation, figures, optimiser measurement, version study
scripts/demo.py     the four-step demonstration
run_demo.bat/.sh    one-click launchers for the demonstration
docs/               demo-day guide and a recorded demo run
results/            result files used in the paper
```

## Notes

- `qdrant-client` local mode (`--target :memory:`) is a Python reimplementation of Qdrant's API. It has no HNSW
  index, payload indexes or optimisers, so it cannot reveal bugs in the server's storage engine.
- Server runs use a stress profile (`veccontract/adapters/qdrant_adapter.py`) that lowers optimiser thresholds
  so that vacuum, merge and indexing happen within short sequences.
- Where the documentation is silent and implementations disagree, the reference model's choice is set with
  `--null-semantics` and recorded in `summary.json`.
