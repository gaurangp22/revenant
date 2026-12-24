# Reproducers

Standalone, self-checking scripts for the defects and cross-vendor contract
divergences found by Revenant. Each one was re-run on Windows 11 and on
Linux (WSL2, x86_64) in December 2026; see
`results/journal/cross_platform_confirmation.json` for the raw numbers.

| Script | Engine and versions | Defect or divergence |
|---|---|---|
| `d3_must_not_ignored_with_index.py` | Qdrant 1.15.0–1.19.2 (fixed in 1.20.0) | **D3:** `must: [P], must_not: [P]` ignores the negation when `P`'s field has a payload index |
| `lancedb_dup_pk_merge_insert.py` | LanceDB 0.21.0–0.42.1 | Batch `merge_insert("id")` with a duplicate merge key inserts **both** rows; both survive `optimize()` and reopen (unclassified semantic divergence) |
| `lancedb_zero_vec_cosine_drop.py` | LanceDB 0.30.0–0.42.1 | A zero-norm vector is counted by `count_rows()` but dropped from exact Cosine search (0.21.0 and 0.25.0 instead return it first, with distance `NaN`) |
| `duckdb_vss_first_wins_and_nan.py` | DuckDB 2.0.1 + `vss` | Single-statement batch `INSERT OR REPLACE` keeps the **first** of two duplicate rows, and a zero vector gets Cosine distance `NaN` |
| `duckdb_vss_empty_index_double_compact.py` | DuckDB 1.4.4, 1.5.6, 2.0.1 + `vss` | **Segfault** (Linux SIGSEGV; Windows `0xc0000005`/`0xc0000374`) when an *empty* HNSW index is compacted twice. Intermittent, 30–95% of runs across variants |
| `duckdb_vss_hnsw_heap_corruption.py` | DuckDB 2.0.1 + `vss` | Original trace produced by Revenant's shrinker (5-op JSON trace distilled to 4 lifecycle steps, kept for provenance) |

Minimised reproducers for Qdrant **D1** (lost deletions under cancelled
optimisation, 1.10.1–1.19.0) and **D2** (dropped live points in exact filtered
search, 1.10.1–1.18.0) are in `results/real_bug/` and
`results/second_defect_1.18.0_shrink/`.
