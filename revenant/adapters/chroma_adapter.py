"""Adapter for ChromaDB (PersistentClient: Rust/HNSWlib + SQLite/WAL metadata store).

ChromaDB differs architecturally from Qdrant in three important ways:
  1. It provides no `exact=true` full-scan bypass on vector search: all k-NN
     queries traverse the HNSWlib index. Even so, every approximation-independent
     oracle (O1 phantom point, O2 filter soundness, O3 completeness on get(),
     O4 count, O6 score fidelity, O7/O8 payload/vector fidelity, O9 ordering,
     E1 error-freedom, MR1-MR4, MR6, MR7) remains exact!
  2. ChromaDB's documented metadata contract restricts values to flat scalars
     (str, int, float, bool); arrays and null values are not supported natively
     and are omitted/projected cleanly when adapting payloads.
  3. ChromaDB uses SQLite + WAL + persistent HNSW segments on disk; calling
     `reopen()` closes and reopens the PersistentClient on the same directory
     to verify durability/persistence invariance (MR7).
"""
from __future__ import annotations

import math
import shutil
import tempfile
import uuid
from typing import Any, Dict, List, Optional

import numpy as np

from .. import filters as F
from .. import ops as O

_DIST_MAP = {"Euclid": "l2", "Cosine": "cosine", "Dot": "ip"}


def _clean_payload(p: dict) -> dict:
    """ChromaDB metadata accepts str, int, float, bool (no None, no list)."""
    out = {}
    for k, v in p.items():
        if v is None or isinstance(v, (list, tuple)):
            continue
        out[k] = v
    return out


def _negate_chroma(c: F.Cond) -> dict:
    """Push negation down via De Morgan's laws into ChromaDB scalar operators."""
    if isinstance(c, F.Match):
        return {c.key: {"$ne": c.value}}
    if isinstance(c, F.MatchAny):
        return {c.key: {"$nin": list(c.values)}}
    if isinstance(c, F.Range):
        neg = []
        if c.gt is not None:
            neg.append({c.key: {"$lte": c.gt}})
        if c.gte is not None:
            neg.append({c.key: {"$lt": c.gte}})
        if c.lt is not None:
            neg.append({c.key: {"$gte": c.lt}})
        if c.lte is not None:
            neg.append({c.key: {"$gt": c.lte}})
        if len(neg) == 1:
            return neg[0]
        return {"$or": neg}
    if isinstance(c, F.Bool):
        # NOT(must[A,B] AND should[C,D] AND must_not[E]) == OR(NOT A, NOT B, AND(NOT C, NOT D), E)
        disj = []
        for x in c.must:
            disj.append(_negate_chroma(x))
        if c.should:
            conj = [_negate_chroma(x) for x in c.should]
            disj.append(conj[0] if len(conj) == 1 else {"$and": conj})
        for x in c.must_not:
            w = _to_chroma_where(x)
            if w is not None:
                disj.append(w)
        if len(disj) == 1:
            return disj[0]
        return {"$or": disj}
    raise NotImplementedError(f"ChromaDB does not support negating {type(c).__name__}")


def _to_chroma_where(cond: Optional[F.Cond]) -> Optional[dict]:
    """Translate a scalar-compatible Revenant filter AST to ChromaDB's `where` dict."""
    if cond is None:
        return None
    if isinstance(cond, F.Match):
        return {cond.key: {"$eq": cond.value}}
    if isinstance(cond, F.MatchAny):
        return {cond.key: {"$in": list(cond.values)}}
    if isinstance(cond, F.Range):
        clauses = []
        if cond.gt is not None:
            clauses.append({cond.key: {"$gt": cond.gt}})
        if cond.gte is not None:
            clauses.append({cond.key: {"$gte": cond.gte}})
        if cond.lt is not None:
            clauses.append({cond.key: {"$lt": cond.lt}})
        if cond.lte is not None:
            clauses.append({cond.key: {"$lte": cond.lte}})
        if len(clauses) == 1:
            return clauses[0]
        return {"$and": clauses}
    if isinstance(cond, F.Bool):
        parts = []
        for c in cond.must:
            w = _to_chroma_where(c)
            if w is not None:
                parts.append(w)
        if cond.should:
            sh = [_to_chroma_where(c) for c in cond.should]
            sh = [w for w in sh if w is not None]
            if len(sh) == 1:
                parts.append(sh[0])
            elif len(sh) > 1:
                parts.append({"$or": sh})
        for c in cond.must_not:
            parts.append(_negate_chroma(c))
        if not parts:
            return None
        if len(parts) == 1:
            return parts[0]
        return {"$and": parts}
    raise NotImplementedError(f"ChromaDB does not support {type(cond).__name__}")


class ChromaAdapter:
    name = "chromadb"
    supports_persistence = True
    supports_exact_search = False
    supports_arrays = False
    supports_null = False

    def __init__(self, path: Optional[str] = None):
        self._own_dir = path is None
        self.path = path or tempfile.mkdtemp(prefix="vc_chroma_")
        self.client = None
        self.col = None
        self.coll_name = None
        self.dim = 8
        self.distance = "Dot"

    @property
    def semantics(self) -> dict:
        return {
            "set_payload_null_deletes": False,
            # ChromaDB is operator-dependent ($ne/$nin include missing keys, while
            # $lt/$lte/$gt/$gte exclude them); flag three_valued_null=True so TLP-V
            # range partitions do not raise false alarms on missing keys.
            "three_valued_null": True,
        }

    def _open_client(self):
        import chromadb
        self.client = chromadb.PersistentClient(path=self.path)

    def reset(self, dim: int, distance: str) -> None:
        self.dim = dim
        self.distance = distance
        if self.client is None:
            self._open_client()
        if self.coll_name is not None:
            try:
                self.client.delete_collection(self.coll_name)
            except Exception:
                pass
        self.coll_name = "vc_" + uuid.uuid4().hex[:10]
        self.col = self.client.create_collection(
            name=self.coll_name,
            metadata={"hnsw:space": _DIST_MAP[distance], "hnsw:M": 8, "hnsw:construction_ef": 32},
        )

    def reopen(self) -> None:
        """Close and reopen the PersistentClient on the same storage path (MR7 / Restart)."""
        self.col = None
        self.client = None
        self._open_client()
        self.col = self.client.get_collection(name=self.coll_name)

    def close(self) -> None:
        if self.client is not None and self.coll_name is not None:
            try:
                self.client.delete_collection(self.coll_name)
            except Exception:
                pass
        self.col = None
        self.client = None
        if self._own_dir:
            shutil.rmtree(self.path, ignore_errors=True)

    def _convert_score(self, raw_dist: float) -> float:
        """Convert ChromaDB distance into Revenant's canonical score convention."""
        if self.distance == "Euclid":
            # Chroma l2 space returns squared L2 distance
            return math.sqrt(max(0.0, float(raw_dist)))
        if self.distance == "Cosine":
            # Chroma cosine space returns cosine distance = 1 - cos_sim
            return 1.0 - float(raw_dist)
        # Chroma ip space returns 1 - dot(a, b)
        return 1.0 - float(raw_dist)

    def apply(self, op: O.Op) -> None:
        if isinstance(op, O.Upsert):
            # Chroma rejects duplicate IDs within a single upsert batch (DuplicateIDError);
            # deduplicate keeping last-write-wins so stateful campaigns continue past batch dups.
            dedup = {}
            for i, v, p in op.points:
                dedup[str(i)] = (list(v), _clean_payload(O.thaw(p)))
            ids = list(dedup.keys())
            vecs = [v for v, _ in dedup.values()]
            metas = [m if m else None for _, m in dedup.values()]
            self.col.upsert(ids=ids, embeddings=vecs, metadatas=metas)
        elif isinstance(op, O.UpdateVector):
            self.col.update(ids=[str(op.pid)], embeddings=[list(op.vector)])
        elif isinstance(op, O.SetPayload):
            upd = _clean_payload(O.thaw(op.payload))
            if not upd:
                return
            cur = self.col.get(ids=[str(i) for i in op.pids], include=["metadatas"])
            ids, metas = [], []
            for sid, m in zip(cur["ids"], cur["metadatas"]):
                merged = dict(m or {})
                merged.update(upd)
                ids.append(sid)
                metas.append(merged)
            if ids:
                self.col.update(ids=ids, metadatas=metas)
        elif isinstance(op, O.SetPayloadByFilter):
            upd = _clean_payload(O.thaw(op.payload))
            if not upd:
                return
            w = _to_chroma_where(F.as_bool(op.flt))
            cur = self.col.get(where=w, include=["metadatas"])
            ids, metas = [], []
            for sid, m in zip(cur["ids"], cur["metadatas"]):
                merged = dict(m or {})
                merged.update(upd)
                ids.append(sid)
                metas.append(merged)
            if ids:
                self.col.update(ids=ids, metadatas=metas)
        elif isinstance(op, O.OverwritePayload):
            new_m = _clean_payload(O.thaw(op.payload))
            cur = self.col.get(ids=[str(i) for i in op.pids], include=["embeddings"])
            ids, vecs, metas = [], [], []
            for sid, v in zip(cur["ids"], cur["embeddings"]):
                ids.append(sid)
                vecs.append(list(v))
                metas.append(dict(new_m) if new_m else None)
            if ids:
                # Chroma update() merges metadata, so full overwrite requires delete+upsert
                self.col.delete(ids=ids)
                self.col.upsert(ids=ids, embeddings=vecs, metadatas=metas)
        elif isinstance(op, O.DeletePayload):
            cur = self.col.get(ids=[str(i) for i in op.pids], include=["metadatas", "embeddings"])
            ids, vecs, metas = [], [], []
            for sid, v, m in zip(cur["ids"], cur["embeddings"], cur["metadatas"]):
                nm = {k: val for k, val in (m or {}).items() if k not in op.keys}
                ids.append(sid)
                vecs.append(list(v))
                metas.append(nm if nm else None)
            if ids:
                # Chroma update() merges metadata, so removing keys requires delete+upsert
                self.col.delete(ids=ids)
                self.col.upsert(ids=ids, embeddings=vecs, metadatas=metas)
        elif isinstance(op, O.Delete):
            if op.pids:
                self.col.delete(ids=[str(i) for i in op.pids])
        elif isinstance(op, O.DeleteByFilter):
            w = _to_chroma_where(F.as_bool(op.flt))
            self.col.delete(where=w)
        elif isinstance(op, O.CreateIndex):
            # Chroma indexes all metadata keys automatically in SQLite
            pass
        elif isinstance(op, O.Rebuild):
            # Force persistence flush & reload of HNSW segment
            self.reopen()
        elif isinstance(op, O.Restart):
            self.reopen()
        else:
            raise TypeError(op)

    def query(self, op: O.Op):
        if isinstance(op, O.Search):
            w = _to_chroma_where(F.as_bool(op.flt)) if op.flt is not None else None
            n_total = self.col.count()
            if n_total == 0:
                return []
            n_res = min(op.k, n_total)
            res = self.col.query(
                query_embeddings=[list(op.vector)],
                n_results=n_res,
                where=w,
                include=["metadatas", "distances"],
            )
            ids = res["ids"][0]
            dists = res["distances"][0]
            metas = res["metadatas"][0]
            return [(int(sid), self._convert_score(d), dict(m or {}))
                    for sid, d, m in zip(ids, dists, metas)]
        if isinstance(op, O.Count):
            if op.flt is None:
                return int(self.col.count())
            w = _to_chroma_where(F.as_bool(op.flt))
            res = self.col.get(where=w, include=[])
            return len(res["ids"])
        if isinstance(op, O.Scroll):
            w = _to_chroma_where(F.as_bool(op.flt)) if op.flt is not None else None
            res = self.col.get(where=w, include=["metadatas"])
            return {int(sid): dict(m or {}) for sid, m in zip(res["ids"], res["metadatas"])}
        if isinstance(op, O.Retrieve):
            res = self.col.get(ids=[str(i) for i in op.pids], include=["embeddings", "metadatas"])
            out = {}
            for sid, v, m in zip(res["ids"], res["embeddings"], res["metadatas"]):
                vec = np.asarray(v, dtype=np.float64)
                if self.distance == "Cosine":
                    n = np.linalg.norm(vec)
                    if n > 0:
                        vec = vec / n
                out[int(sid)] = (vec, dict(m or {}))
            return out
        raise TypeError(op)
