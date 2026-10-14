"""Operations of the test language.

Every operation is a small immutable record. Write operations change state;
query operations produce an observation that the oracles compare with the
reference model. Each op can render itself as qdrant_client Python code so a
minimised failing sequence becomes a copy-pasteable bug report.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple

from . import filters as F

Vec = Tuple[float, ...]

WRITE_KINDS = {"upsert", "update_vector", "set_payload", "set_payload_filter", "overwrite_payload",
               "delete_payload", "delete", "delete_filter", "create_index", "rebuild", "restart"}
QUERY_KINDS = {"search", "count", "scroll", "retrieve"}


@dataclass(frozen=True)
class Op:
    kind: str

    @property
    def is_write(self) -> bool:
        return self.kind in WRITE_KINDS


@dataclass(frozen=True)
class Upsert(Op):
    points: Tuple[Tuple[int, Vec, Tuple[Tuple[str, Any], ...]], ...] = ()

    def __init__(self, points):
        object.__setattr__(self, "kind", "upsert")
        object.__setattr__(self, "points", tuple((int(i), tuple(v), _freeze(p)) for i, v, p in points))

    def ids(self):
        return {p[0] for p in self.points}


@dataclass(frozen=True)
class UpdateVector(Op):
    pid: int = 0
    vector: Vec = ()

    def __init__(self, pid, vector):
        object.__setattr__(self, "kind", "update_vector")
        object.__setattr__(self, "pid", int(pid))
        object.__setattr__(self, "vector", tuple(vector))

    def ids(self):
        return {self.pid}


@dataclass(frozen=True)
class SetPayload(Op):
    pids: Tuple[int, ...] = ()
    payload: Tuple[Tuple[str, Any], ...] = ()

    def __init__(self, pids, payload):
        object.__setattr__(self, "kind", "set_payload")
        object.__setattr__(self, "pids", tuple(int(i) for i in pids))
        object.__setattr__(self, "payload", _freeze(payload))

    def ids(self):
        return set(self.pids)


@dataclass(frozen=True)
class SetPayloadByFilter(Op):
    flt: Any = None
    payload: Tuple[Tuple[str, Any], ...] = ()

    def __init__(self, flt, payload):
        object.__setattr__(self, "kind", "set_payload_filter")
        object.__setattr__(self, "flt", flt)
        object.__setattr__(self, "payload", _freeze(payload))

    def ids(self):
        return None  # unknown statically -> never commutes


@dataclass(frozen=True)
class OverwritePayload(Op):
    pids: Tuple[int, ...] = ()
    payload: Tuple[Tuple[str, Any], ...] = ()

    def __init__(self, pids, payload):
        object.__setattr__(self, "kind", "overwrite_payload")
        object.__setattr__(self, "pids", tuple(int(i) for i in pids))
        object.__setattr__(self, "payload", _freeze(payload))

    def ids(self):
        return set(self.pids)


@dataclass(frozen=True)
class DeletePayload(Op):
    pids: Tuple[int, ...] = ()
    keys: Tuple[str, ...] = ()

    def __init__(self, pids, keys):
        object.__setattr__(self, "kind", "delete_payload")
        object.__setattr__(self, "pids", tuple(int(i) for i in pids))
        object.__setattr__(self, "keys", tuple(keys))

    def ids(self):
        return set(self.pids)


@dataclass(frozen=True)
class Delete(Op):
    pids: Tuple[int, ...] = ()

    def __init__(self, pids):
        object.__setattr__(self, "kind", "delete")
        object.__setattr__(self, "pids", tuple(int(i) for i in pids))

    def ids(self):
        return set(self.pids)


@dataclass(frozen=True)
class DeleteByFilter(Op):
    flt: Any = None

    def __init__(self, flt):
        object.__setattr__(self, "kind", "delete_filter")
        object.__setattr__(self, "flt", flt)

    def ids(self):
        return None


@dataclass(frozen=True)
class CreateIndex(Op):
    key: str = ""
    schema: str = ""

    def __init__(self, key, schema):
        object.__setattr__(self, "kind", "create_index")
        object.__setattr__(self, "key", key)
        object.__setattr__(self, "schema", schema)

    def ids(self):
        return None


@dataclass(frozen=True)
class Rebuild(Op):
    """Change HNSW / optimiser parameters, which makes the server rebuild
    indexes in the background. A no-op for the logical state."""
    m: int = 16

    def __init__(self, m=16):
        object.__setattr__(self, "kind", "rebuild")
        object.__setattr__(self, "m", int(m))

    def ids(self):
        return None


@dataclass(frozen=True)
class Restart(Op):
    """Kill the server process (SIGKILL, no shutdown) and start it again on the
    same storage. Every write acknowledged before the kill was issued with
    wait=true, so by the documented durability guarantee (Q10) the logical state
    must be unchanged. Needs a managed server (see adapters/managed.py)."""

    def __init__(self):
        object.__setattr__(self, "kind", "restart")

    def ids(self):
        return None


@dataclass(frozen=True)
class Search(Op):
    vector: Vec = ()
    flt: Any = None
    k: int = 5
    exact: bool = True
    equiv_of: Optional[int] = None    # index of the op this is an equivalent rewrite of
    rule: Optional[str] = None

    def __init__(self, vector, flt=None, k=5, exact=True, equiv_of=None, rule=None):
        object.__setattr__(self, "kind", "search")
        object.__setattr__(self, "vector", tuple(vector))
        object.__setattr__(self, "flt", flt)
        object.__setattr__(self, "k", int(k))
        object.__setattr__(self, "exact", bool(exact))
        object.__setattr__(self, "equiv_of", equiv_of)
        object.__setattr__(self, "rule", rule)


@dataclass(frozen=True)
class Count(Op):
    flt: Any = None
    equiv_of: Optional[int] = None
    rule: Optional[str] = None

    def __init__(self, flt=None, equiv_of=None, rule=None):
        object.__setattr__(self, "kind", "count")
        object.__setattr__(self, "flt", flt)
        object.__setattr__(self, "equiv_of", equiv_of)
        object.__setattr__(self, "rule", rule)


@dataclass(frozen=True)
class Scroll(Op):
    flt: Any = None
    equiv_of: Optional[int] = None
    rule: Optional[str] = None

    def __init__(self, flt=None, equiv_of=None, rule=None):
        object.__setattr__(self, "kind", "scroll")
        object.__setattr__(self, "flt", flt)
        object.__setattr__(self, "equiv_of", equiv_of)
        object.__setattr__(self, "rule", rule)


@dataclass(frozen=True)
class Retrieve(Op):
    pids: Tuple[int, ...] = ()

    def __init__(self, pids):
        object.__setattr__(self, "kind", "retrieve")
        object.__setattr__(self, "pids", tuple(int(i) for i in pids))


# ----------------------------------------------------------------- helpers
def _freeze(p):
    if isinstance(p, tuple):
        return p
    return tuple(sorted((k, tuple(v) if isinstance(v, list) else v) for k, v in dict(p).items()))


def thaw(p) -> Dict[str, Any]:
    return {k: (list(v) if isinstance(v, tuple) else v) for k, v in p}


def to_code(op: Op, coll: str = "c") -> str:
    """Render one op as qdrant_client code (for repro scripts)."""
    fc = lambda f: F.to_code(F.as_bool(f)) if f is not None else "None"
    if isinstance(op, Upsert):
        pts = ", ".join(f"models.PointStruct(id={i}, vector={list(v)!r}, payload={thaw(p)!r})" for i, v, p in op.points)
        return f"client.upsert({coll!r}, points=[{pts}], wait=True)"
    if isinstance(op, UpdateVector):
        return f"client.update_vectors({coll!r}, points=[models.PointVectors(id={op.pid}, vector={list(op.vector)!r})], wait=True)"
    if isinstance(op, SetPayload):
        return f"client.set_payload({coll!r}, payload={thaw(op.payload)!r}, points={list(op.pids)!r}, wait=True)"
    if isinstance(op, SetPayloadByFilter):
        return f"client.set_payload({coll!r}, payload={thaw(op.payload)!r}, points={fc(op.flt)}, wait=True)"
    if isinstance(op, OverwritePayload):
        return f"client.overwrite_payload({coll!r}, payload={thaw(op.payload)!r}, points={list(op.pids)!r}, wait=True)"
    if isinstance(op, DeletePayload):
        return f"client.delete_payload({coll!r}, keys={list(op.keys)!r}, points={list(op.pids)!r}, wait=True)"
    if isinstance(op, Delete):
        return f"client.delete({coll!r}, points_selector=models.PointIdsList(points={list(op.pids)!r}), wait=True)"
    if isinstance(op, DeleteByFilter):
        return f"client.delete({coll!r}, points_selector=models.FilterSelector(filter={fc(op.flt)}), wait=True)"
    if isinstance(op, CreateIndex):
        return f"client.create_payload_index({coll!r}, field_name={op.key!r}, field_schema={op.schema!r}, wait=True)"
    if isinstance(op, Rebuild):
        return f"client.update_collection({coll!r}, hnsw_config=models.HnswConfigDiff(m={op.m}))"
    if isinstance(op, Restart):
        return "crash_restart()"
    if isinstance(op, Search):
        return (f"print(client.query_points({coll!r}, query={list(op.vector)!r}, query_filter={fc(op.flt)}, limit={op.k}, "
                f"search_params=models.SearchParams(exact={op.exact}), with_payload=True).points)")
    if isinstance(op, Count):
        return f"print(client.count({coll!r}, count_filter={fc(op.flt)}, exact=True))"
    if isinstance(op, Scroll):
        return f"print(client.scroll({coll!r}, scroll_filter={fc(op.flt)}, limit=10000, with_payload=True))"
    if isinstance(op, Retrieve):
        return f"print(client.retrieve({coll!r}, ids={list(op.pids)!r}, with_payload=True, with_vectors=True))"
    raise TypeError(op)


def to_json(op: Op) -> dict:
    d = {"kind": op.kind}
    for k, v in op.__dict__.items():
        if k == "kind":
            continue
        if k == "flt":
            d[k] = F.to_json(F.as_bool(v)) if v is not None else None
        elif k == "points":
            d[k] = [{"id": i, "vector": list(vv), "payload": thaw(p)} for i, vv, p in v]
        elif k == "payload":
            d[k] = thaw(v)
        elif isinstance(v, tuple):
            d[k] = list(v)
        else:
            d[k] = v
    return d


_CLASSES = {"upsert": Upsert, "update_vector": UpdateVector, "set_payload": SetPayload,
            "set_payload_filter": SetPayloadByFilter, "overwrite_payload": OverwritePayload,
            "delete_payload": DeletePayload, "delete": Delete, "delete_filter": DeleteByFilter,
            "create_index": CreateIndex, "rebuild": Rebuild, "restart": Restart, "search": Search, "count": Count,
            "scroll": Scroll, "retrieve": Retrieve}


def from_json(d: dict) -> Op:
    """Inverse of to_json, used to replay recorded findings."""
    d = dict(d)
    kind = d.pop("kind")
    if "flt" in d:
        d["flt"] = F.from_json(d["flt"])
    if kind == "upsert":
        return Upsert([(p["id"], p["vector"], p["payload"]) for p in d["points"]])
    return _CLASSES[kind](**d)
