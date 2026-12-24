"""Standalone reproducer: LanceDB 0.42.1 duplicate merge-key insertion
on batch merge_insert, persisting across optimize() compaction and reopen.

Observed on LanceDB 0.42.1 (unclassified semantic divergence — LanceDB's
merge_insert does not enforce primary-key uniqueness within a source batch):
  - Calling merge_insert("id").when_matched_update_all().when_not_matched_insert_all()
    with two rows sharing id=1 inserts BOTH rows (count_rows() == 2).
  - Running optimize(cleanup_older_than=0) and reopening the table retains both rows.
  - Vector search subsequently returns duplicate id=1 with both payloads
    ("second" and "first").
"""
import datetime
import shutil
import tempfile

import lancedb
import pyarrow as pa


def main():
    d = tempfile.mkdtemp(prefix="repro_lance_dup_")
    try:
        db = lancedb.connect(d)
        sch = pa.schema([
            pa.field("id", pa.int64(), nullable=False),
            pa.field("vector", pa.list_(pa.float32(), 4), nullable=False),
            pa.field("dept", pa.string(), nullable=True),
        ])
        t = db.create_table("pts", schema=sch)
        batch = pa.Table.from_pylist([
            {"id": 1, "vector": [1.0, 0.0, 0.0, 0.0], "dept": "first"},
            {"id": 1, "vector": [0.0, 1.0, 0.0, 0.0], "dept": "second"},
        ], schema=sch)
        t.merge_insert("id").when_matched_update_all().when_not_matched_insert_all().execute(batch)
        print("Count before optimize:", t.count_rows())
        t.optimize(cleanup_older_than=datetime.timedelta(seconds=0))
        db = lancedb.connect(d)
        t = db.open_table("pts")
        rows = t.search([1.0, 0.0, 0.0, 0.0]).metric("L2").limit(5).to_list()
        print("Count after optimize + reopen:", t.count_rows())
        print("Search returned (id, dept):", [(r["id"], r["dept"]) for r in rows])
        assert t.count_rows() == 2 and len(rows) == 2 and rows[0]["id"] == rows[1]["id"] == 1
        print("REPRODUCED: duplicate merge-key id=1 persists across optimize() and reopen.")
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    main()
