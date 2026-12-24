export type Repro = {
  id: string;
  file: string;
  finding: string;
  title: string;
  engine: string;
  args: "runs" | "url" | "none";
  defaultRuns?: number;
  expect: string;
};

/** Whitelist: the API route runs only these files, never a path from the request. */
export const REPROS: Repro[] = [
  {
    id: "duck-compact",
    file: "duckdb_vss_empty_index_double_compact.py",
    finding: "K1",
    title: "DuckDB-VSS: empty HNSW index compacted twice",
    engine: "duckdb + vss",
    args: "runs",
    defaultRuns: 10,
    expect: "Some runs end with a native crash (Windows 0xC0000005, Linux SIGSEGV). Expect roughly 2–8 of 10.",
  },
  {
    id: "duck-heap",
    file: "duckdb_vss_hnsw_heap_corruption.py",
    finding: "K1",
    title: "DuckDB-VSS: original 4-operation trace",
    engine: "duckdb + vss",
    args: "runs",
    defaultRuns: 5,
    expect: "Original trace produced by the shrinker (5-op JSON trace distilled to 4 lifecycle steps); crashes less often than the minimal trigger.",
  },
  {
    id: "lance-dup",
    file: "lancedb_dup_pk_merge_insert.py",
    finding: "L1",
    title: "LanceDB: merge_insert keeps duplicate keys",
    engine: "lancedb",
    args: "none",
    expect: "count_rows() returns 2 for one id, and search returns id=1 twice, even after optimize() and reopen.",
  },
  {
    id: "lance-zero",
    file: "lancedb_zero_vec_cosine_drop.py",
    finding: "L2",
    title: "LanceDB: zero vector dropped from cosine search",
    engine: "lancedb",
    args: "none",
    expect: "Table has 2 rows; exhaustive cosine search with limit 2 returns only 1.",
  },
  {
    id: "duck-first",
    file: "duckdb_vss_first_wins_and_nan.py",
    finding: "U1",
    title: "DuckDB: first write wins, NaN cosine distance",
    engine: "duckdb",
    args: "none",
    expect: "A dialect choice, not a defect: INSERT OR REPLACE keeps the first duplicate; zero vector gets distance NaN.",
  },
  {
    id: "qdrant-d3",
    file: "d3_must_not_ignored_with_index.py",
    finding: "D3",
    title: "Qdrant: must_not ignored on an indexed field",
    engine: "qdrant (server)",
    args: "url",
    expect: "Needs a running Qdrant. 1.15.0–1.19.2 return points for must:[P], must_not:[P]; 1.20.3 returns none.",
  },
];
