# Revenant

Contract-aware stateful testing of vector database systems.

[![Revenant demo](https://github.com/gaurangp22/revenant/actions/workflows/demo.yml/badge.svg)](https://github.com/gaurangp22/revenant/actions/workflows/demo.yml)
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/gaurangp22/revenant)

Vector databases answer nearest-neighbor queries approximately, so a silent logic bug is easy to mistake for normal approximation error. Revenant separates approximation-dependent recall checks from exact database obligations: filters, counts, deletes, primary-key retrievals, exhaustive search, and index/compaction transparency. It drives a database and a brute-force reference model side by side through stateful write and lifecycle sequences, then minimizes reproducible violations with three-phase delta debugging.

Engines disagree on under-specified corner cases such as `null` payload writes, negation over missing fields, duplicate batch IDs, and zero-norm Cosine vectors. Revenant records these assumptions explicitly in a semantic parameter vector $\Theta$ (with thin per-engine adapters), allowing one framework to test Qdrant, ChromaDB, LanceDB, and DuckDB-VSS without reporting dialect choices as bugs.

**Gaurang Pant** · School of Computer Science and Engineering, Galgotias University.

Manuscript: [`paper/main.pdf`](paper/main.pdf).

## Highlights

**Qdrant across 23 releases (1.10.1 to 1.20.3).** Three silent defects reproduced black-box and bisected to their upstream fix releases (all three were independently caught and fixed by Qdrant's maintainers):

| ID | Defect | Affected | Fixed |
|---|---|---|---|
| D1 | Deletes made during an optimization are lost when a settings change cancels it; deleted points reappear and survive restarts and upgrades. | 1.10.1 – 1.19.0 | 1.19.1 (PR #10364) |
| D2 | Exact filtered search drops live points inserted while an optimization starts. | 1.10.1 – 1.18.0 | 1.18.1 (PR #9116) |
| D3 | `must: [P], must_not: [P]` returns every matching point once the field has a payload index. | 1.15.0 – 1.19.2 | 1.20.0 (PR #11075) |

On Qdrant 1.19.0 (40 identical seeds), the full tester detects D1 in 31/40 sequences versus 0/40 without rebuilds, without the optimizer stress profile, or with random/crash-only baselines (exact paired two-sided McNemar $p = 9.31 \times 10^{-10}$; two-sided Fisher $p = 3.82 \times 10^{-14}$). On Qdrant 1.20.3, multi-distance, hard-kill crash-restart, high-dimensional ($d = 128$), and async/concurrent campaigns raise zero per-query, MR6, async, or durability violations (two raw `MR5` `Retrieve` findings from `do_shrink=False` batch runs remain open for dedicated replay verification).

**Cross-engine study (Qdrant 1.20.3, ChromaDB 1.5.9, LanceDB 0.42.1, DuckDB-VSS 2.0.1).** Native API probes expose a four-way incompatibility on duplicate batch IDs, operator-dependent null/negation semantics, and zero-vector Cosine divergences, while `MR1` exposes a reproducible native crash in DuckDB-VSS:

| ID | Engine | Observation | Versions |
|---|---|---|---|
| K1 | DuckDB-VSS | Compacting an empty HNSW index twice crashes the process natively (30–95% of runs across variants on Linux and Windows) | 1.4.4 – 2.0.1 |
| L1 | LanceDB | `merge_insert` stores both rows when a batch repeats a merge key; both survive `optimize()` and reopen (unclassified semantic divergence) | 0.21.0 – 0.42.1 |
| L2 | LanceDB | A zero-norm vector is dropped from exhaustive Cosine search while `count_rows()` includes it (unclassified semantic divergence) | 0.30.0 – 0.42.1 |

**Seeded 20-fault benchmark.** Seven configurations ran across 20 simulated faults (3 seed sets = 60 runs each). The full tester (`vecc_v2`) flagged 60/60 runs (59 semantic discrepancies, 1 simulator `KeyError`), and stateful query checks (`stateful_query`) flagged 58/60 across the same 20/20 faults. In the history-only comparison, adding `MR6` raised flagged runs from 30/60 to 35/60 (12/20 to 13/20 faults).

**Cost.** The brute-force reference model accounts for 1.36–1.92% of synchronous 200-operation wall-clock time at $d \in \{8, 64, 128, 384\}$ ($n \approx 190$), whereas full sequence-level metamorphic replays (`MR1`–`MR7`) account for 81–98% of full-campaign wall time.

## Quick start

Requires Python 3.10+. Docker is needed only for Qdrant server campaigns.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate        # macOS / Linux
pip install -e ".[dev]"
pytest
```

Run a campaign:

```bash
docker compose up -d               # Qdrant 1.19.2 on :6333 and 1.19.0 on :6335
python -m revenant --target http://localhost:6333 --sequences 100 --ops 60 --out results/my_run
python -m revenant --target :memory: --sequences 50                               # qdrant-client local mode
python -m revenant --target fake --faults F02_stale_payload_index --sequences 50  # seeded fault
```

Each campaign writes `summary.json`, `findings.jsonl`, and standalone `repro_*.py` scripts.

Run standalone reproducers (no dependency on Revenant):

```bash
python reproducers/duckdb_vss_empty_index_double_compact.py 20
python reproducers/lancedb_dup_pk_merge_insert.py
python reproducers/lancedb_zero_vec_cosine_drop.py
python reproducers/duckdb_vss_first_wins_and_nan.py
python reproducers/d3_must_not_ignored_with_index.py http://localhost:6333
```

## Demo and results dashboard

`run_demo.bat` / `run_demo.sh` run a five-step CLI demonstration: unit tests, seeded fault detection and shrinking, a live Qdrant server campaign under forced background reorganization, the `null` payload semantics gap, and Qdrant defect D3. Steps 3–5 require Docker (use `python scripts/demo.py --offline` for steps 1–2 only).

[`dashboard/`](dashboard/) is a Next.js companion that reads experimental data directly from `results/` and runs the whitelisted reproducers locally:

```bash
cd dashboard
npm install
npm run dev                        # http://localhost:3100
```

## Oracle suite

| Check | Contract property |
|---|---|
| O1 | No deleted or never-inserted ID is returned |
| O2 | Every returned point satisfies the query filter |
| O3 | `Scroll` and `Retrieve` return every matching live point |
| O4 | `Count` equals exact cardinality |
| O5 | Exhaustive search matches brute force (up to ties and tolerance) |
| O6 | Each returned score equals the true vector distance |
| O7 / O8 | Returned payload and vector equal the latest write |
| O9 | Results sorted within tolerance, non-finite-free, unique IDs, and count $\le k$ |
| E1 | Valid operation raises no unexpected exception |
| MR1 | Repeating every write leaves exact probe snapshots unchanged |
| MR2 | Swapping adjacent disjoint-ID writes leaves exact probes unchanged |
| MR3 | Equivalent filter rewrites (8 rules) give identical exact answers |
| MR4 | Mutated collection agrees with a fresh load of its own points |
| MR5 | Pre-creating payload/scalar indexes preserves exact probe answers |
| MR6 | Contradiction $= 0$, two-valued TLP-V partitioning, and range monotonicity ($> \subseteq \ge$, $< \subseteq \le$) |
| MR7 | Closing and reopening persistent storage preserves exact probe answers |
| O10 / O11 | Asynchronous writes converge after quiescence; concurrent reads see no phantom IDs or torn payloads |
| A1 / A2 | Approximate-search recall and short-result monitors (warnings only, never counted as bugs) |

## Repository layout

```text
revenant/            core tester: filters, reference model, generator, oracles, shrinker
  adapters/          Qdrant, ChromaDB, LanceDB, DuckDB-VSS, and 20-fault simulator
experiments/         campaigns, statistics, lifecycle probes, and figure generation
reproducers/         standalone reproducers for cross-engine findings and D3
results/             raw archived results backing the paper (see results/README.md)
paper/               manuscript LaTeX source (main.tex), PDF (main.pdf), figures, build script
dashboard/           Next.js results explorer and local reproducer runner
tests/               pytest unit, regression, and multi-engine integration tests
```

## Reproducing the paper

See [`results/README.md`](results/README.md) for the index of archived raw files. To re-run the 20-fault simulator benchmark into a fresh directory (no database server needed):

```bash
python experiments/collect_seeded.py results/rerun
python experiments/journal_seeded_stats.py results/rerun
```

To recompute the summary tables, figures, and manuscript PDF from the archived results:

```bash
python experiments/journal_seeded_stats.py results/journal
python experiments/make_journal_figures.py
bash paper/build.sh
```

To repeat the local `qdrant-client` control (400 sequences, 0 findings):

```bash
python experiments/run_experiments.py --only e3 --local 200 --out results/local_repeat
```

## Research transparency

- The 20-fault simulator suite was designed as part of this study and measures regression coverage rather than held-out generalization.
- All three reproduced Qdrant defects (D1–D3) were already known and fixed upstream; the contribution on Qdrant is black-box contract-based reproduction, fix-version bisection, and ablation.
- `qdrant-client` local mode (`--target :memory:`) reimplements Qdrant's API in Python without HNSW, payload indexes, or background optimizers, so it serves only as a false-positive control.
