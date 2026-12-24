import sys, warnings; warnings.simplefilter("ignore")
from qdrant_client import QdrantClient, models as m
url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:6333"
c = QdrantClient(url=url); v = c.info().version
M = lambda k, x: m.FieldCondition(key=k, match=m.MatchValue(value=x))
pts = [m.PointStruct(id=1, vector=[1, 0], payload={"lvl": 1, "kw": "a"}),
       m.PointStruct(id=2, vector=[0, 1], payload={"lvl": 2, "kw": "a"}),
       m.PointStruct(id=3, vector=[1, 1], payload={"lvl": 1, "kw": "b"})]
cases = {
 "must a, must_not a": m.Filter(must=[M("kw", "a")], must_not=[M("kw", "a")]),
 "must a, must_not [a AND lvl1]": m.Filter(must=[M("kw", "a")], must_not=[m.Filter(must=[M("kw", "a"), M("lvl", 1)])]),
 "must a, must_not a, must_not lvl2": m.Filter(must=[M("kw", "a")], must_not=[M("kw", "a"), M("lvl", 2)]),
 "must [a, lvl1], must_not a": m.Filter(must=[M("kw", "a"), M("lvl", 1)], must_not=[M("kw", "a")]),
 "should [a], must_not a": m.Filter(should=[M("kw", "a")], must_not=[M("kw", "a")]),
 "must a, must_not any[a]": m.Filter(must=[M("kw", "a")], must_not=[m.FieldCondition(key="kw", match=m.MatchAny(any=["a"]))]),
}
out=[]
for indexed in (False, True):
    n = "b3"
    if c.collection_exists(n): c.delete_collection(n)
    c.create_collection(n, vectors_config=m.VectorParams(size=2, distance=m.Distance.DOT))
    if indexed:
        c.create_payload_index(n, "kw", m.PayloadSchemaType.KEYWORD, wait=True)
        c.create_payload_index(n, "lvl", m.PayloadSchemaType.INTEGER, wait=True)
    c.upsert(n, points=pts, wait=True)
    for name, f in cases.items():
        print(f"{v} indexed={indexed!s:5} {name:34} scroll={sorted(p.id for p in c.scroll(n, scroll_filter=f)[0])}")
