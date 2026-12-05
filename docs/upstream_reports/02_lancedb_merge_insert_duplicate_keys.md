# Draft issue for lancedb/lancedb (NOT YET FILED)

**Title:** `merge_insert(on="id")` inserts every row when the source batch has duplicate keys, leaving permanent duplicate keys

**What happens**

When the source batch passed to the usual upsert pattern
(`merge_insert("id").when_matched_update_all().when_not_matched_insert_all()`)
contains the same key twice and the key is not yet in the table, both rows are
inserted. The table then holds two rows with `id = 1`. The duplicate survives
`optimize(cleanup_older_than=timedelta(0))` and reopening the database:
`count_rows()` returns 2 and vector search returns `id = 1` twice.

**Reproducer**

```python
import datetime, tempfile, lancedb, pyarrow as pa
d = tempfile.mkdtemp()
db = lancedb.connect(d)
sch = pa.schema([pa.field("id", pa.int64(), nullable=False),
                 pa.field("vector", pa.list_(pa.float32(), 4), nullable=False),
                 pa.field("dept", pa.string())])
t = db.create_table("pts", schema=sch)
batch = pa.Table.from_pylist([
    {"id": 1, "vector": [1, 0, 0, 0], "dept": "first"},
    {"id": 1, "vector": [0, 1, 0, 0], "dept": "second"}], schema=sch)
t.merge_insert("id").when_matched_update_all().when_not_matched_insert_all().execute(batch)
t.optimize(cleanup_older_than=datetime.timedelta(seconds=0))
t = lancedb.connect(d).open_table("pts")
print(t.count_rows())                                   # 2
print([(r["id"], r["dept"]) for r in t.search([1, 0, 0, 0]).limit(5).to_list()])
# [(1, 'first'), (1, 'second')]
```

**Versions:** reproduced on 0.42.1 (Linux and Windows) and on 0.40.0, 0.30.0,
0.25.0 and 0.21.0 (Linux).

**Expected:** either one row per key (for example, last write wins) or an
error saying that the source contains duplicate keys. Silently creating
duplicate keys breaks the key uniqueness that callers of an upsert rely on.
If duplicate source keys are unsupported by design, an error (or at least a
documented warning) would prevent the silent corruption.
