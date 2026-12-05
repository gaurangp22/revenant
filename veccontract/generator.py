"""Random operation-sequence generators.

StatefulGenerator  - VecContract's generator. Tracks the logical state with
                     its own reference model so every operation is valid
                     (updates target existing points, filters use real
                     payload values, ids are re-used after deletion so that
                     resurrection bugs are reachable, query vectors are drawn
                     near existing points, duplicate vectors create ties).
RandomGenerator    - baseline. Uniform choice of operation type, ids drawn
                     from a large pool, filters over random values; no state
                     awareness. Mirrors black-box random API testing.
"""
from __future__ import annotations

import random
from typing import Dict, List, Optional

import numpy as np

from . import filters as F
from . import ops as O
from .reference import ReferenceModel

DEPTS = ["hr", "eng", "ops", "law"]
TAGS = ["x", "y", "z", "w"]
NOTES = ["n1", "n2"]
PRICES = [i * 0.5 for i in range(21)]          # 0.0 .. 10.0 on a 0.5 grid (exact in binary)
FIELD_SCHEMA = {"dept": "keyword", "tags": "keyword", "level": "integer", "price": "float", "flag": "bool"}

DEFAULT_WEIGHTS = {
    "upsert": 0.20, "update_vector": 0.06, "set_payload": 0.08, "set_payload_filter": 0.04,
    "overwrite_payload": 0.04, "delete_payload": 0.04, "delete": 0.08, "delete_filter": 0.04,
    "create_index": 0.03, "rebuild": 0.03,
    "search": 0.20, "count": 0.06, "scroll": 0.06, "retrieve": 0.04,
    # crash-restart needs a server the harness controls; enabled with --restart-weight.
    # Kept last with weight 0 so that existing seeds generate the same sequences.
    "restart": 0.0,
}


class _Base:
    def __init__(self, seed: int, dim: int = 8, distance: str = "Dot", n_ops: int = 40,
                 id_pool: int = 60, p_equiv: float = 0.35, p_exact: float = 0.7,
                 weights: Optional[Dict[str, float]] = None, init_points=(15, 30),
                 schema_mode: str = "full"):
        """schema_mode:
             'full'     - Qdrant full JSON payload (arrays, null, IsEmpty/IsNull/HasId)
             'columnar' - LanceDB / DuckDB (arrays, missing==NULL, no separate IsNull vs missing)
             'scalar'   - ChromaDB (flat scalar fields only: dept, level, price, flag; no arrays/null/HasId)
        """
        self.init_points = init_points
        self.schema_mode = schema_mode
        self.rng = random.Random(seed)
        self.np = np.random.default_rng(seed)
        self.dim, self.distance, self.n_ops = dim, distance, n_ops
        self.id_pool, self.p_equiv, self.p_exact = id_pool, p_equiv, p_exact
        self.weights = dict(weights or DEFAULT_WEIGHTS)
        self.group = 0

    # ------------------------------------------------------------ values
    def vec(self):
        return tuple(round(float(x), 3) for x in self.np.normal(size=self.dim))

    def payload(self) -> dict:
        r = self.rng
        if self.schema_mode == "scalar":
            # Every key populated with flat scalar so 3-valued $ne matches 2-valued semantics cleanly
            return {
                "dept": r.choice(DEPTS),
                "level": r.randint(0, 5),
                "price": r.choice(PRICES),
                "flag": r.random() < 0.5,
            }
        p = {}
        if r.random() < 0.85: p["dept"] = r.choice(DEPTS)
        if r.random() < 0.80: p["tags"] = r.sample(TAGS, r.randint(0, 3))
        if r.random() < 0.85: p["level"] = r.randint(0, 5)
        if r.random() < 0.85: p["price"] = r.choice(PRICES)
        if r.random() < 0.70: p["flag"] = r.random() < 0.5
        if self.schema_mode == "full":
            if r.random() < 0.40: p["note"] = None if r.random() < 0.5 else r.choice(NOTES)
        elif self.schema_mode == "columnar":
            if r.random() < 0.40: p["note"] = r.choice(NOTES)
        return p

    def partial_payload(self) -> dict:
        full = self.payload() or {"level": self.rng.randint(0, 5)}
        keys = self.rng.sample(sorted(full), self.rng.randint(1, len(full)))
        return {k: full[k] for k in keys}

    def leaf(self, ids) -> F.Cond:
        r = self.rng
        if self.schema_mode == "scalar":
            c = r.randrange(6)
            if c == 0: return F.Match("dept", r.choice(DEPTS))
            if c == 1: return F.Match("level", r.randint(0, 5))
            if c == 2: return F.Match("flag", r.random() < 0.5)
            if c == 3: return F.MatchAny("dept", tuple(r.sample(DEPTS, 2)))
            key = "price" if c == 4 else "level"
            grid = PRICES if key == "price" else list(range(6))
            a, b = sorted(r.sample(grid, 2))
            lo = {r.choice(["gt", "gte"]): a} if r.random() < 0.8 else {}
            hi = {r.choice(["lt", "lte"]): b} if (r.random() < 0.8 or not lo) else {}
            return F.Range(key, **lo, **hi)
        c = r.randrange(10 if self.schema_mode == "columnar" else 11)
        if self.schema_mode == "columnar" and c == 9:
            c = 10  # skip IsNull (columnar engines unify NULL and missing -> use IsEmpty)
        if c == 0: return F.Match("dept", r.choice(DEPTS))
        if c == 1: return F.Match("level", r.randint(0, 5))
        if c == 2: return F.Match("flag", r.random() < 0.5)
        if c == 3: return F.Match("tags", r.choice(TAGS))
        if c == 4: return F.MatchAny("dept", tuple(r.sample(DEPTS, 2)))
        if c == 5: return F.MatchAny("tags", tuple(r.sample(TAGS, 2)))
        if c in (6, 7):
            key = "price" if c == 6 else "level"
            grid = PRICES if key == "price" else list(range(6))
            a, b = sorted(r.sample(grid, 2))
            lo = {r.choice(["gt", "gte"]): a} if r.random() < 0.8 else {}
            hi = {r.choice(["lt", "lte"]): b} if (r.random() < 0.8 or not lo) else {}
            return F.Range(key, **lo, **hi)
        if c == 8: return F.IsEmpty(r.choice(["tags", "note", "dept"]))
        if c == 9: return F.IsNull("note")
        pool = sorted(ids) or [0]
        return F.HasId(tuple(sorted(r.sample(pool, min(len(pool), r.randint(1, 4))))))

    def filt(self, ids, depth: int = 0) -> F.Bool:
        r = self.rng
        if self.schema_mode == "scalar":
            # Chroma supports flat/nested $and/$or over leaf conditions and $ne/$nin on atomic predicates
            must = tuple(self.leaf(ids) for _ in range(r.choice([0, 1, 1, 2])))
            should = tuple(self.leaf(ids) for _ in range(r.choice([0, 0, 2])))
            must_not = tuple(self.leaf(ids) for _ in range(r.choice([0, 0, 1])))
            if not (must or should or must_not):
                must = (self.leaf(ids),)
            return F.Bool(must=must, should=should, must_not=must_not)
        def clause():
            return self.filt(ids, depth + 1) if (depth < 1 and r.random() < 0.3) else self.leaf(ids)
        must = tuple(clause() for _ in range(r.choice([0, 1, 1, 2])))
        should = tuple(clause() for _ in range(r.choice([0, 0, 2, 3])))
        must_not = tuple(clause() for _ in range(r.choice([0, 0, 1])))
        if not (must or should or must_not):
            must = (self.leaf(ids),)
        return F.Bool(must=must, should=should, must_not=must_not)

    def maybe_filter(self, ids):
        return None if self.rng.random() < 0.25 else self.filt(ids)


class StatefulGenerator(_Base):
    def generate(self) -> List[O.Op]:
        r = self.rng
        model = ReferenceModel(self.dim, self.distance)
        seq: List[O.Op] = []
        # seed the collection with a batch so queries are meaningful
        first = O.Upsert([(i, self.vec(), self.payload()) for i in r.sample(range(self.id_pool), min(self.id_pool, r.randint(*self.init_points)))])
        seq.append(first); model.apply(first)
        kinds, w = zip(*self.weights.items())
        while len(seq) < self.n_ops:
            k = r.choices(kinds, w)[0]
            live = sorted(model.points)
            op = self._make(k, model, live)
            if op is None or not model.precondition(op):
                continue
            if op.is_write:
                model.apply(op)
            seq.append(op)
            if not op.is_write and op.kind in ("search", "count", "scroll") and op.flt is not None and r.random() < self.p_equiv:
                rws = F.rewrites(op.flt, r, tuple(range(self.id_pool)))
                if self.schema_mode == "scalar":
                    rws = [(rn, rf) for rn, rf in rws if rn in ("wrap", "single_or", "shuffle", "any_to_or+range_split")]
                if rws:
                    rule, eq = r.choice(rws)
                    g = self.group; self.group += 1
                    seq[-1] = _with_group(op, g, "orig")
                    seq.append(_with_group(_replace_filter(op, eq), g, rule))
        return seq[: self.n_ops + 1]

    def _make(self, k, model, live):
        r = self.rng
        if k == "upsert":
            pts = []
            for _ in range(r.randint(1, 6)):
                i = r.randrange(self.id_pool)
                v = model.points[r.choice(live)][0] if (live and r.random() < 0.1 and self.distance != "Cosine") else self.vec()
                pts.append((i, tuple(round(float(x), 3) for x in v), self.payload()))
            return O.Upsert(pts)
        if not live and k not in ("search", "count", "scroll"):
            return None
        if k == "update_vector":
            return O.UpdateVector(r.choice(live), self.vec())
        if k == "set_payload":
            return O.SetPayload(r.sample(live, min(len(live), r.randint(1, 3))), self.partial_payload())
        if k == "set_payload_filter":
            return O.SetPayloadByFilter(self.filt(live), self.partial_payload())
        if k == "overwrite_payload":
            return O.OverwritePayload(r.sample(live, min(len(live), r.randint(1, 2))), self.payload())
        if k == "delete_payload":
            key_pool = ["dept", "level", "price", "flag"] if self.schema_mode == "scalar" else (sorted(FIELD_SCHEMA) + ["note"])
            return O.DeletePayload(r.sample(live, min(len(live), r.randint(1, 3))), r.sample(key_pool, r.randint(1, 2)))
        if k == "delete":
            ids = r.sample(live, min(len(live), r.randint(1, 4)))
            if r.random() < 0.2:
                ids.append(r.randrange(self.id_pool))     # deleting a missing id must be harmless
            return O.Delete(ids)
        if k == "delete_filter":
            return O.DeleteByFilter(self.filt(live))
        if k == "create_index":
            key = r.choice(sorted(FIELD_SCHEMA))
            return O.CreateIndex(key, FIELD_SCHEMA[key])
        if k == "rebuild":
            return O.Rebuild(r.choice([4, 8, 16]))
        if k == "restart":
            return O.Restart()
        if k == "search":
            if live and r.random() < 0.6:
                base = np.asarray(model.points[r.choice(live)][0])
                v = tuple(round(float(x), 3) for x in base + self.np.normal(scale=0.05, size=self.dim))
            else:
                v = self.vec()
            return O.Search(v, self.maybe_filter(live), k=r.randint(1, 10), exact=r.random() < self.p_exact)
        if k == "count":
            return O.Count(self.maybe_filter(live))
        if k == "scroll":
            return O.Scroll(self.maybe_filter(live))
        if k == "retrieve":
            ids = r.sample(live, min(len(live), r.randint(1, 4))) + ([r.randrange(self.id_pool)] if r.random() < 0.3 else [])
            return O.Retrieve(ids)
        raise ValueError(k)


class RandomGenerator(_Base):
    """State-unaware baseline: uniform op types, ids from a large pool."""

    def generate(self) -> List[O.Op]:
        r = self.rng
        pool = list(range(1000))
        kinds = [k for k, w in self.weights.items() if w > 0]
        seq = []
        for _ in range(self.n_ops):
            k = r.choice(kinds)
            ids = r.sample(pool, r.randint(1, 3))
            if k == "upsert":
                op = O.Upsert([(i, self.vec(), self.payload()) for i in ids])
            elif k == "update_vector": op = O.UpdateVector(ids[0], self.vec())
            elif k == "set_payload": op = O.SetPayload(ids, self.partial_payload())
            elif k == "set_payload_filter": op = O.SetPayloadByFilter(self.filt(ids), self.partial_payload())
            elif k == "overwrite_payload": op = O.OverwritePayload(ids, self.payload())
            elif k == "delete_payload": op = O.DeletePayload(ids, [r.choice(sorted(FIELD_SCHEMA))])
            elif k == "delete": op = O.Delete(ids)
            elif k == "delete_filter": op = O.DeleteByFilter(self.filt(ids))
            elif k == "create_index":
                key = r.choice(sorted(FIELD_SCHEMA)); op = O.CreateIndex(key, FIELD_SCHEMA[key])
            elif k == "rebuild": op = O.Rebuild(r.choice([4, 8, 16]))
            elif k == "restart": op = O.Restart()
            elif k == "search": op = O.Search(self.vec(), self.maybe_filter(ids), k=r.randint(1, 10), exact=r.random() < self.p_exact)
            elif k == "count": op = O.Count(self.maybe_filter(ids))
            elif k == "scroll": op = O.Scroll(self.maybe_filter(ids))
            else: op = O.Retrieve(ids)
            seq.append(op)
        return seq


def _replace_filter(op, flt):
    if isinstance(op, O.Search):
        return O.Search(op.vector, flt, op.k, op.exact)
    if isinstance(op, O.Count):
        return O.Count(flt)
    return O.Scroll(flt)


def _with_group(op, g, rule):
    if isinstance(op, O.Search):
        return O.Search(op.vector, op.flt, op.k, op.exact, equiv_of=g, rule=rule)
    if isinstance(op, O.Count):
        return O.Count(op.flt, equiv_of=g, rule=rule)
    return O.Scroll(op.flt, equiv_of=g, rule=rule)
