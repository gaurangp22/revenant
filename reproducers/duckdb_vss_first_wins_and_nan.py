"""Standalone reproducer: DuckDB-VSS 2.0.1 batch duplicate-ID first-write-wins
and NaN Cosine distance on zero-norm vectors.

Observed on DuckDB 2.0.1 + vss:
  1. Single-statement INSERT OR REPLACE with duplicate primary key id=1 keeps
     the FIRST row ("first") and silently discards the newer row ("second"),
     inverting the last-write-wins semantics of Qdrant.
  2. Querying array_cosine_distance against a stored zero vector returns NaN.
"""
import math
import duckdb


def main():
    con = duckdb.connect()
    con.execute("INSTALL vss; LOAD vss;")
    con.execute("CREATE TABLE pts (id BIGINT PRIMARY KEY, vec FLOAT[4], dept VARCHAR)")
    con.execute("CREATE INDEX idx_v ON pts USING HNSW (vec) WITH (metric = 'cosine')")
    con.execute(
        "INSERT OR REPLACE INTO pts VALUES "
        "(1, [1,0,0,0], 'first'), (1, [0,1,0,0], 'second')"
    )
    rows = con.execute("SELECT id, dept FROM pts").fetchall()
    print("Batch duplicate-ID INSERT OR REPLACE result:", rows)
    assert rows == [(1, "first")], f"unexpected: {rows}"

    con.execute("DELETE FROM pts")
    con.execute("INSERT INTO pts VALUES (1, [0,0,0,0], 'z'), (2, [1,0,0,0], 'u')")
    res = con.execute(
        "SELECT id, array_cosine_distance(vec, [1,0,0,0]::FLOAT[4]) AS d FROM pts ORDER BY d LIMIT 2"
    ).fetchall()
    print("Zero-vector Cosine search result:", res)
    assert any(r[0] == 1 and (r[1] is None or math.isnan(r[1])) for r in res)
    print("REPRODUCED: DuckDB-VSS first-write-wins batch overwrite and NaN zero-vector distance!")
    con.close()


if __name__ == "__main__":
    main()
