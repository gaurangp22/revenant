"""Check defect D3 (must_not equal to the positive condition is ignored on an indexed field)
on every downloaded Qdrant release. Deterministic; about 2 s per release.

    python experiments/d3_versions.py --root <dir from setup_versions.sh> --out results/d3_versions.json
"""
import argparse
import json
import os
import sys
import warnings

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from veccontract.adapters.managed import ManagedQdrant  # noqa: E402


def check(url):
    warnings.simplefilter("ignore")
    from qdrant_client import QdrantClient, models as m
    c = QdrantClient(url=url)
    M = lambda k, x: m.FieldCondition(key=k, match=m.MatchValue(value=x))
    flt = m.Filter(must=[M("tag", "a")], must_not=[M("tag", "a")])
    out = {}
    for indexed in (False, True):
        n = "d3"
        if c.collection_exists(n):
            c.delete_collection(n)
        c.create_collection(n, vectors_config=m.VectorParams(size=2, distance=m.Distance.DOT))
        if indexed:
            c.create_payload_index(n, "tag", m.PayloadSchemaType.KEYWORD, wait=True)
        c.upsert(n, points=[m.PointStruct(id=1, vector=[1, 0], payload={"tag": "a"}),
                            m.PointStruct(id=2, vector=[0, 1], payload={"tag": "a"}),
                            m.PointStruct(id=3, vector=[1, 1], payload={"tag": "b"})], wait=True)
        out["indexed" if indexed else "plain"] = {
            "scroll": sorted(int(p.id) for p in c.scroll(n, scroll_filter=flt)[0]),
            "count": c.count(n, count_filter=flt, exact=True).count,
            "search": sorted(int(p.id) for p in c.query_points(n, query=[1, 1], query_filter=flt, limit=10,
                                                                  search_params=m.SearchParams(exact=True)).points)}
        c.delete_collection(n)
    out["bug"] = bool(out["indexed"]["scroll"] or out["indexed"]["count"] or out["indexed"]["search"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--out", default="results/d3_versions.json")
    a = ap.parse_args()
    vs = sorted((v for v in os.listdir(os.path.join(a.root, "srv")) if v.count(".") == 2 and os.path.exists(os.path.join(a.root, "srv", v, "qdrant"))), key=lambda v: tuple(int(x) for x in v.split(".")))
    res = []
    for v in vs:
        s = ManagedQdrant(os.path.join(a.root, "srv", v, "qdrant"), port=6398)
        s.start()
        try:
            r = check(s.url)
        finally:
            s.stop()
        r["server"] = v
        res.append(r)
        print(v, "BUG" if r["bug"] else "ok", r["indexed"])
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
