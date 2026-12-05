# Draft issue for duckdb/duckdb-vss (NOT YET FILED)

**Title:** Segfault when `PRAGMA hnsw_compact_index` is called twice on an empty HNSW index

**What happens**

Compacting an HNSW index twice while its table is empty crashes the process
(SIGSEGV on Linux; `0xc0000005` / `0xc0000374` on Windows). The crash is
intermittent: about 45–80% of fresh processes crash, depending on the platform.
A single compaction never crashed, and neither did a double compaction once the
table had 10 rows (0/20 runs each).

**Reproducer** (no data, no persistence setting, in-memory database):

```python
import duckdb
con = duckdb.connect(":memory:")
con.execute("INSTALL vss; LOAD vss")
con.execute("CREATE TABLE pts (id BIGINT PRIMARY KEY, vec FLOAT[8])")
con.execute("CREATE INDEX idx_vec ON pts USING HNSW (vec)")
con.execute("PRAGMA hnsw_compact_index('idx_vec')")
con.execute("PRAGMA hnsw_compact_index('idx_vec')")  # crashes here
```

Because the crash is intermittent, run it in a loop of fresh processes. A
script that does this is attached:
`reproducers/duckdb_vss_empty_index_double_compact.py`.

**Observed rates (fresh process per run)**

| DuckDB | Platform | Crashed |
|---|---|---|
| 2.0.1 | Linux x86_64 (WSL2) | 11/20 in-memory, 10/20 on-disk with persistence |
| 2.0.1 | Windows 11 | 9/20 |
| 1.5.6 | Linux x86_64 | 16/20 |
| 1.4.4 | Linux x86_64 | 9/20 |

It crashes with `metric` = `l2sq`, `ip`, and `cosine`, and with or without a
`CHECKPOINT` between the two calls. Python's faulthandler places the fault in
the second `PRAGMA hnsw_compact_index` call.

**Expected:** the second compaction is a no-op on an empty index.

**How we found it:** an automated stateful tester that repeats every write
(an idempotence check) turned one compaction into two on a freshly created
index.
