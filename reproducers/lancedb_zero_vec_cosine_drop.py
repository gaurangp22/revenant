"""Standalone reproducer: LanceDB 0.42.1 silently omits zero-norm vectors from
Cosine similarity search while count_rows() still counts them.

Observed on LanceDB 0.42.1:
  - Inserting id=1 ([0,0,0,0]) and id=2 ([1,0,0,0]) yields count_rows() == 2.
  - Exact Cosine search with limit=2 silently drops id=1 and returns only [id=2].
"""
import shutil
import tempfile

import lancedb
import pyarrow as pa


def main():
    d = tempfile.mkdtemp(prefix="repro_lance_zero_")
    try:
        db = lancedb.connect(d)
        sch = pa.schema([
            pa.field("id", pa.int64(), nullable=False),
            pa.field("vector", pa.list_(pa.float32(), 4), nullable=False),
        ])
        t = db.create_table("pts", schema=sch)
        t.add([
            {"id": 1, "vector": [0.0, 0.0, 0.0, 0.0]},
            {"id": 2, "vector": [1.0, 0.0, 0.0, 0.0]},
        ])
        cnt = t.count_rows()
        rows = t.search([1.0, 0.0, 0.0, 0.0]).metric("cosine").bypass_vector_index().limit(2).to_list()
        print("count_rows():", cnt)
        print("Cosine search (limit=2) returned:", [(r["id"], r["_distance"]) for r in rows])
        assert cnt == 2 and len(rows) == 1 and rows[0]["id"] == 2
        print("REPRODUCED: zero-norm vector id=1 silently dropped from Cosine search!")
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
