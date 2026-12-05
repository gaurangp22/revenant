# Revenant

Contract-aware stateful testing of vector database systems.

[![Revenant demo](https://github.com/gaurangp22/revenant/actions/workflows/demo.yml/badge.svg)](https://github.com/gaurangp22/revenant/actions/workflows/demo.yml)
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/gaurangp22/revenant)

Vector databases answer nearest-neighbour queries approximately, so a wrong answer is easy to mistake for normal approximation error. Revenant avoids the problem by checking only what must hold exactly: filters, counts, deletes, exhaustive search and the effect of index rebuilds. It runs long random operation sequences against a database and a reference model side by side, and reports any disagreement the database's documented contract does not allow.

Engines differ on details such as what `null` means, whether `NOT` matches a missing field, and which of two duplicate ids wins. Revenant records those choices per engine as a small parameter vector Θ, so one reference model can test Qdrant, ChromaDB, LanceDB and DuckDB-VSS without reporting each engine's design choices as bugs.

Authors: Gaurang Pant, Shreya Singh and Deepak, School of Computer Science and Engineering, Galgotias University.

Paper: [`paper/revenant.pdf`](paper/revenant.pdf). Work in progress; not yet submitted for peer review.

## Results

**Qdrant, 23 releases (1.10.1 to 1.20.3).** Three defects found black-box, each bisected to the release that fixed it. All three were already known to the vendor.

| | Defect | Affected | Fixed |
|---|---|---|---|
| D1 | Deletes made during an optimisation are lost when a settings change cancels it. The deleted points come back and survive restarts and upgrades. | 1.10.1 – 1.19.0 | 1.19.1 (PR #10364) |
| D2 | Exact filtered search skips live points inserted while an optimisation starts. | 1.10.1 – 1.18.0 | 1.18.1 (PR #9116) |
| D3 | `must: [P], must_not: [P]` returns every P-point once the field has a payload index. | 1.15.0 – 1.19.2 | PR #11075 |

**Other engines.** Three defects that still reproduce on the latest releases. They have not been reported upstream yet; drafts are in [`docs/upstream_reports/`](docs/upstream_reports/).

| | Engine | Defect | Versions |
|---|---|---|---|
| K1 | DuckDB-VSS | Compacting an empty HNSW index twice crashes the process (45–80% of runs, Linux and Windows) | 1.4.4 – 2.0.1 |
| L1 | LanceDB | `merge_insert` stores both rows when a batch repeats a primary key; survives `optimize()` and reopen | 0.21.0 – 0.42.1 |
| L2 | LanceDB | A zero vector is dropped from exhaustive cosine search while `count_rows()` still includes it | 0.30.0 – 0.42.1 |

**Seeded faults.** On 20 faults with 3 runs each, the full tester detects all 60 runs. Each ablation misses at least 7 faults the full tester finds (exact McNemar p ≤ 0.0078). The median failing sequence shrinks to 3 operations.

**Cost.** The reference model adds under 2% to run time at dimensions 8 to 384.

## Running it

Needs Python 3.10+. Docker is needed only for the Qdrant server tests.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate        # macOS / Linux
pip install -e ".[dev]"
pytest                             # unit tests
```

Test a database:

```bash
docker compose up -d               # Qdrant 1.19.2 on :6333 and 1.19.0 on :6335
python -m revenant --target http://localhost:6333 --sequences 100 --ops 60 --out results/my_run
python -m revenant --target :memory: --sequences 50                          # qdrant-client local mode
python -m revenant --target fake --faults F02_stale_payload_index --sequences 50   # seeded fault
```

Each run writes `summary.json`, `findings.jsonl` and one standalone `repro_*.py` per finding.

Run a defect reproducer (no dependency on Revenant itself):

```bash
python reproducers/duckdb_vss_empty_index_double_compact.py 20
python reproducers/lancedb_dup_pk_merge_insert.py
python reproducers/d3_must_not_ignored_with_index.py http://localhost:6333
```

## Results dashboard

[`dashboard/`](dashboard/) is a Next.js site that presents every result in the paper, read directly from `results/`, and can run the reproducers on your machine.

```bash
cd dashboard
npm install
npm run dev                        # http://localhost:3100
```

`run_demo.bat` / `run_demo.sh` run a four-step command-line demonstration: the unit tests, a seeded fault found and shrunk, a live Qdrant campaign, and the `null` documentation gap. It needs Docker for the last two steps.

## How it works

| Check | What must hold |
|---|---|
| O1 | No deleted or never-inserted id is returned |
| O2 | Every result satisfies the filter |
| O3 | Scroll and retrieve return every matching live point |
| O4 | `count` equals the number of matching points |
| O5 | Exhaustive search equals brute force, up to ties |
| O6 | Each returned score equals the true distance |
| O7 / O8 | Returned payload and vector equal the latest write |
| O9 | Results sorted, no duplicate ids |
| E1 | A valid operation does not raise |
| MR1 | Repeating every write changes nothing |
| MR2 | Swapping writes to different ids changes nothing |
| MR3 | Equivalent filters give the same answer |
| MR4 | The collection matches a fresh load of its own points |
| MR5 | Creating payload indexes first changes nothing |
| MR6 | `P AND NOT P` is empty; `F` splits into `F AND P` and `F AND NOT P`; ranges are monotone |
| MR7 | Closing and reopening storage changes nothing |
| O10 / O11 | Asynchronous writes converge; concurrent reads see no phantom ids |
| A1 / A2 | Approximate-search recall (warnings only, never counted as bugs) |

The generator follows the collection through its lifecycle (empty, populated, indexed, optimising, restarted). Against Qdrant it uses a stress profile that lowers optimiser thresholds, so vacuum, merge and re-indexing happen within short sequences. Without that profile, D1 is not found at all (0 of 40 sequences, against 31 of 40 with it). Every violation is replayed three times and shrunk with delta debugging before it is reported.

## Layout

```
revenant/            the tester: filters, reference model, generator, oracles, shrinking
  adapters/          Qdrant, ChromaDB, LanceDB, DuckDB-VSS, and the seeded-fault simulator
experiments/         campaigns, statistics and figure scripts
reproducers/         standalone scripts for every defect
results/             raw results used in the paper (see results/README.md)
paper/               the paper (IEEEtran), its figures and build script
dashboard/           Next.js results site
docs/                draft upstream bug reports
tests/               unit tests
```

## Reproducing the paper

The scripts in `experiments/` regenerate every table and figure. The main entry points are `journal_qdrant_extended.py` (latest Qdrant), `journal_multivdbms.py` (the other engines), `contract_audit.py`, `journal_seeded_stats.py` (seeded faults and tests) and `make_journal_figures.py`. Older Qdrant releases are installed with `experiments/setup_versions.sh` and tested with `experiments/version_study.py` (Linux x86_64).

## Notes

- `qdrant-client` local mode (`--target :memory:`) reimplements Qdrant's API in Python. It has no HNSW index, payload indexes or optimiser, so it cannot reveal storage-engine bugs.
- Where documentation is silent and engines disagree, the reference model's choice is set with `--null-semantics` and recorded in `summary.json`.
