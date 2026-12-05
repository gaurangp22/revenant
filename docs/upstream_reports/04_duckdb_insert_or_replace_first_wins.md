# Draft question for duckdb/duckdb (NOT YET FILED, lower priority)

**Title:** `INSERT OR REPLACE` with duplicate keys in one statement keeps the *first* row

This happens in core DuckDB 2.0.1, with or without the `vss` extension:

```sql
CREATE TABLE t (id INTEGER PRIMARY KEY, v VARCHAR);
INSERT OR REPLACE INTO t VALUES (1, 'first'), (1, 'second');
SELECT * FROM t;   -- (1, 'first')
```

SQLite keeps the last row (`second`) for the same statement, and PostgreSQL's
`ON CONFLICT DO UPDATE` raises "command cannot affect row a second time".
We could not find this case in the documentation. If first-write-wins is
intended, documenting it would help users who port SQLite upsert code;
otherwise last-write-wins or an error would match other systems.

Note: this is a semantic divergence, not a crash. Check the DuckDB docs and
existing issues before filing; it may already be documented or known.
