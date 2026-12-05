# Draft issue for lancedb/lancedb (NOT YET FILED)

**Title:** Zero-norm vector silently missing from exact cosine search (`bypass_vector_index`)

**What happens**

With two rows, `[0,0,0,0]` (id 1) and `[1,0,0,0]` (id 2), `count_rows()`
returns 2, but an exact cosine search with `limit(2)` returns only id 2.
No error or warning is raised.

```python
import tempfile, lancedb, pyarrow as pa
db = lancedb.connect(tempfile.mkdtemp())
sch = pa.schema([pa.field("id", pa.int64(), nullable=False),
                 pa.field("vector", pa.list_(pa.float32(), 4), nullable=False)])
t = db.create_table("pts", schema=sch)
t.add([{"id": 1, "vector": [0, 0, 0, 0]}, {"id": 2, "vector": [1, 0, 0, 0]}])
print(t.count_rows())  # 2
rows = t.search([1, 0, 0, 0]).metric("cosine").bypass_vector_index().limit(2).to_list()
print([(r["id"], r["_distance"]) for r in rows])  # [(2, 0.0)]
```

**Versions:** the row is dropped on 0.30.0, 0.40.0 and 0.42.1. On 0.21.0 and
0.25.0 the same query instead returns the zero vector *first*, with
`_distance = NaN`: `[(1, nan), (2, 0.0)]`.

**Expected:** a documented behaviour for zero vectors under cosine. Other
engines differ: Qdrant returns similarity 0.0, Chroma returns distance 1.0, and
DuckDB returns NaN. Rejecting zero vectors on insert, or returning them with a
defined distance, would both be reasonable. Silently omitting a row from a
search that claims to be exhaustive is surprising, because applications that
rely on `limit = count_rows()` lose rows without noticing.
