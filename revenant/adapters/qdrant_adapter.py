"""Adapter for Qdrant, via qdrant-client.

target:
  ":memory:"                -> qdrant-client local mode (pure Python, no server).
                               Useful for developing the harness; it does NOT
                               exercise the Rust engine, its HNSW index, payload
                               indexes or optimisers.
  "http://localhost:6333"   -> a real Qdrant server (e.g. Docker). This is the
                               configuration the paper's experiments need.

The "stress" profile lowers optimiser thresholds so that vacuum, merge and
HNSW indexing happen within short test sequences on a real server. The
numbers are deliberately small; if your Qdrant version rejects one of them,
adjust it in STRESS_PROFILE.
"""
from __future__ import annotations

import uuid
from typing import Optional

import numpy as np

from .. import filters as F
from .. import ops as O

STRESS_PROFILE = dict(
    optimizers=dict(deleted_threshold=0.05, vacuum_min_vector_number=100,
                    default_segment_number=2, indexing_threshold=1, flush_interval_sec=1),
    hnsw=dict(m=8, ef_construct=32, full_scan_threshold=10),
)

_SCHEMA = {"keyword": "KEYWORD", "integer": "INTEGER", "float": "FLOAT", "bool": "BOOL"}


class QdrantAdapter:
    name = "qdrant"

    def __init__(self, target: str = ":memory:", profile: Optional[dict] = STRESS_PROFILE, timeout: int = 60,
                 server=None):
        """server: an optional ManagedQdrant; required for the restart operation."""
        from qdrant_client import QdrantClient
        self.server = server
        if server is not None:
            target = server.url
        self.target = target
        self.local = target == ":memory:" or not target.startswith("http")
        self.client = QdrantClient(location=target, timeout=timeout) if self.local else QdrantClient(url=target, timeout=timeout)
        self.profile = profile
        self.coll = None

    # ------------------------------------------------------------ semantics
    @property
    def semantics(self) -> dict:
        """Declared behaviour where the docs are silent (see reference.SEMANTICS).
        Server: set_payload(null) removes the key. Local mode is a Python library
        whose behaviour changed (it stored null before qdrant-client 1.20 and
        removes the key from 1.20), so for local mode it is observed once and cached."""
        if not self.local:
            return {"set_payload_null_deletes": True}
        if not hasattr(self, "_local_null_deletes"):
            self._local_null_deletes = self.probe_null_semantics()
        return {"set_payload_null_deletes": self._local_null_deletes}

    def probe_null_semantics(self) -> bool:
        """Observe whether this target removes a key on set_payload(null)."""
        from qdrant_client import models as m
        c = "vc_probe_" + uuid.uuid4().hex[:8]
        try:
            self.client.create_collection(c, vectors_config=m.VectorParams(size=2, distance=m.Distance.DOT))
            self.client.upsert(c, points=[m.PointStruct(id=1, vector=[1.0, 0.0], payload={"a": "x"})], wait=True)
            self.client.set_payload(c, payload={"a": None}, points=[1], wait=True)
            return "a" not in (self.client.retrieve(c, ids=[1], with_payload=True)[0].payload or {})
        finally:
            try:
                self.client.delete_collection(c)
            except Exception:
                pass

    # ------------------------------------------------------------ lifecycle
    def reset(self, dim: int, distance: str) -> None:
        from qdrant_client import models as m
        if self.coll is not None:
            try:
                self.client.delete_collection(self.coll)
            except Exception:
                pass
        self.coll = "vc_" + uuid.uuid4().hex[:10]
        kw = {}
        if self.profile and not self.local:
            kw["optimizers_config"] = m.OptimizersConfigDiff(**self.profile["optimizers"])
            kw["hnsw_config"] = m.HnswConfigDiff(**self.profile["hnsw"])
        self.client.create_collection(
            self.coll, vectors_config=m.VectorParams(size=dim, distance=getattr(m.Distance, distance.upper())), **kw)
        self.dim, self.distance = dim, distance

    def close(self) -> None:
        if self.coll is not None:
            try:
                self.client.delete_collection(self.coll)
            except Exception:
                pass
            self.coll = None

    # --------------------------------------------------------------- writes
    def apply(self, op: O.Op) -> None:
        from qdrant_client import models as m
        c, cl = self.coll, self.client
        q = lambda f: F.to_qdrant(F.as_bool(f))
        if isinstance(op, O.Upsert):
            cl.upsert(c, points=[m.PointStruct(id=i, vector=list(v), payload=O.thaw(p)) for i, v, p in op.points], wait=True)
        elif isinstance(op, O.UpdateVector):
            cl.update_vectors(c, points=[m.PointVectors(id=op.pid, vector=list(op.vector))], wait=True)
        elif isinstance(op, O.SetPayload):
            cl.set_payload(c, payload=O.thaw(op.payload), points=list(op.pids), wait=True)
        elif isinstance(op, O.SetPayloadByFilter):
            cl.set_payload(c, payload=O.thaw(op.payload), points=q(op.flt), wait=True)
        elif isinstance(op, O.OverwritePayload):
            cl.overwrite_payload(c, payload=O.thaw(op.payload), points=list(op.pids), wait=True)
        elif isinstance(op, O.DeletePayload):
            cl.delete_payload(c, keys=list(op.keys), points=list(op.pids), wait=True)
        elif isinstance(op, O.Delete):
            cl.delete(c, points_selector=m.PointIdsList(points=list(op.pids)), wait=True)
        elif isinstance(op, O.DeleteByFilter):
            cl.delete(c, points_selector=m.FilterSelector(filter=q(op.flt)), wait=True)
        elif isinstance(op, O.CreateIndex):
            cl.create_payload_index(c, field_name=op.key, field_schema=getattr(m.PayloadSchemaType, _SCHEMA[op.schema]), wait=True)
        elif isinstance(op, O.Rebuild):
            if not self.local:
                cl.update_collection(c, hnsw_config=m.HnswConfigDiff(m=op.m))
        elif isinstance(op, O.Restart):
            if self.server is None:
                raise RuntimeError("the restart operation needs a managed server (--server-binary)")
            self.server.crash_restart()
        else:
            raise TypeError(op)

    # -------------------------------------------------------------- queries
    def query(self, op: O.Op):
        from qdrant_client import models as m
        c, cl = self.coll, self.client
        q = (lambda f: F.to_qdrant(F.as_bool(f)) if f is not None else None)
        if isinstance(op, O.Search):
            res = cl.query_points(c, query=list(op.vector), query_filter=q(op.flt), limit=op.k,
                                  search_params=m.SearchParams(exact=op.exact), with_payload=True).points
            return [(int(p.id), float(p.score), dict(p.payload or {})) for p in res]
        if isinstance(op, O.Count):
            return int(cl.count(c, count_filter=q(op.flt), exact=True).count)
        if isinstance(op, O.Scroll):
            out, offset = {}, None
            while True:
                pts, offset = cl.scroll(c, scroll_filter=q(op.flt), limit=64, offset=offset, with_payload=True)
                for p in pts:
                    out[int(p.id)] = dict(p.payload or {})
                if offset is None:
                    break
            return out
        if isinstance(op, O.Retrieve):
            res = cl.retrieve(c, ids=list(op.pids), with_payload=True, with_vectors=True)
            return {int(p.id): (np.asarray(p.vector, dtype=np.float64), dict(p.payload or {})) for p in res}
        raise TypeError(op)
