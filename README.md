# VecContract: When Deleted Vectors Come Back

*Contract-aware stateful testing of vector databases*

[![VecContract demo](https://github.com/gaurangp22/research-/actions/workflows/demo.yml/badge.svg)](https://github.com/gaurangp22/research-/actions/workflows/demo.yml)
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/gaurangp22/research-)

Vector databases such as Qdrant and Milvus answer nearest-neighbour queries approximately, so a wrong answer
is hard to tell apart from an acceptable approximation. VecContract tests them anyway. It generates random but
valid sequences of writes (inserts, updates, deletes, payload changes, index creation and rebuilds) and queries,
runs each sequence on the database and on a brute-force reference model, and checks two kinds of property:

- **documented contracts**: guarantees the vendor states in its own documentation, such as "a write issued
  with `wait=true` is visible to the next read" or "deleted points are never returned";
- **metamorphic relations**: the database compared with itself, for example a heavily mutated collection
  against a freshly loaded collection with the same contents.

Only properties that do not depend on approximation are reported as violations. Every violation is shrunk to a
short, stand-alone `qdrant-client` script that can be attached to a bug report.

**Authors:** Gaurang Pant, Shreya Singh and Dr. Deepak, School of Computer Science and Engineering,
Galgotias University, India. B.Tech capstone project, 2026-27.

## Results

VecContract found **three real defects in Qdrant**. All three return wrong answers without raising any error.

| Defect | Affected releases | Status |
|---|---|---|
| **D1, deleted data comes back.** Deletions made during an optimisation are lost when a configuration change cancels it. Deleted points reappear permanently, surviving restarts and upgrades. | 1.10.1 to 1.19.0 | fixed in 1.19.1 (PR #10364) |
| **D2, search drops live points.** An exact filtered search misses existing points while an optimisation starts. | 1.10.1 to 1.18.0 | fixed in 1.18.1 (window contains PR #9116) |
| **D3, an ignored negation.** `must: [tag=a], must_not: [tag=a]` returns every point with tag `a` once `tag` has a payload index. | 1.15.0 to **1.19.2 (latest)** | fixed on the development branch (PR #11075); no release has the fix yet |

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
