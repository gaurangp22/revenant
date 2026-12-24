"""Adapter for LanceDB (Rust Arrow/Lance columnar engine with deletion vectors,
fragment compaction, BTree/Bitmap/LabelList scalar indexes, and MVCC storage).

Exercises LanceDB's real storage engine:
  - Fixed PyArrow schema supporting all 6 Revenant payload fields including
    arrays (`tags: list<string>`) and nullable fields (`note: string`).
  - Native `merge_insert` upserts, SQL-filtered `update()` and `delete()`.
  - Real Rust scalar indexes (`BTREE`, `BITMAP`, `LABEL_LIST`) via
    `create_scalar_index()`.
  - Real fragment compaction & deletion-vector materialization via `optimize()`.
  - Persistent storage reopen (`reopen()`) to verify MVCC manifest durability.
"""
from __future__ import annotations

import datetime
import math
import shutil
import tempfile
import uuid
from typing import Any, Dict, List, Optional

import numpy as np

from .. import filters as F
from .. import ops as O

_DIST_MAP = {"Euclid": "L2", "Cosine": "cosine", "Dot": "dot"}
_SCALAR_INDEX = {
    "dept": "BTREE",
    "level": "BTREE",
    "price": "BTREE",
    "flag": "BITMAP",
    "tags": "LABEL_LIST",
    "note": "BTREE",
}
_ALL_FIELDS = ("dept", "tags", "level", "price", "flag", "note")


def _sql_lit(v: Any) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    raise TypeError(v)


def _to_lance_sql(cond: Optional[F.Cond], raw_sql_negation: bool = False) -> Optional[str]:
    """Translate Revenant filter AST to LanceDB DataFusion SQL WHERE expression.

    When raw_sql_negation is False (default), wraps clauses in COALESCE(..., false)
    for two-valued negation over nullable Arrow columns. When True, emits raw SQL
    NOT (...) to expose three-valued SQL NULL behavior directly.
    """
    if cond is None:
        return None
    if isinstance(cond, F.Match):
        if cond.key == "tags":
            return f"array_has_any(tags, [{_sql_lit(cond.value)}])"
        return f"({cond.key} = {_sql_lit(cond.value)})"
    if isinstance(cond, F.MatchAny):
        if cond.key == "tags":
            lits = ", ".join(_sql_lit(v) for v in cond.values)
            return f"array_has_any(tags, [{lits}])"
        lits = ", ".join(_sql_lit(v) for v in cond.values)
        return f"({cond.key} IN ({lits}))"
    if isinstance(cond, F.Range):
        parts = []
        if cond.gt is not None:
            parts.append(f"{cond.key} > {_sql_lit(cond.gt)}")
        if cond.gte is not None:
            parts.append(f"{cond.key} >= {_sql_lit(cond.gte)}")
        if cond.lt is not None:
            parts.append(f"{cond.key} < {_sql_lit(cond.lt)}")
        if cond.lte is not None:
            parts.append(f"{cond.key} <= {_sql_lit(cond.lte)}")
        return "(" + " AND ".join(parts) + ")"
    if isinstance(cond, F.IsEmpty):
        if cond.key == "tags":
            return "(tags IS NULL OR array_length(tags) = 0)"
        return f"({cond.key} IS NULL)"
    if isinstance(cond, F.IsNull):
        return f"({cond.key} IS NULL)"
    if isinstance(cond, F.HasId):
        if not cond.ids:
            return "(1 = 0)"
        return f"(id IN ({', '.join(str(i) for i in cond.ids)}))"
    if isinstance(cond, F.Bool):
        parts = []
        for c in cond.must:
            sub = _to_lance_sql(c, raw_sql_negation=raw_sql_negation)
            parts.append(sub if raw_sql_negation else f"COALESCE({sub}, false)")
        if cond.should:
            sh = " OR ".join(
                (_to_lance_sql(c, raw_sql_negation=raw_sql_negation) if raw_sql_negation
                 else f"COALESCE({_to_lance_sql(c, raw_sql_negation=raw_sql_negation)}, false)")
                for c in cond.should
            )
            parts.append(f"({sh})")
        for c in cond.must_not:
            sub = _to_lance_sql(c, raw_sql_negation=raw_sql_negation)
            parts.append(f"(NOT {sub})" if raw_sql_negation else f"(NOT COALESCE({sub}, false))")
        if not parts:
            return "(1 = 1)"
        return "(" + " AND ".join(parts) + ")"
    raise TypeError(cond)


def _row_to_payload(row: dict) -> dict:
    """Reconstruct sparse payload dict from Arrow row (None columns omitted,
    except keeping explicit schema nulls consistent with adapter semantics)."""
    out = {}
    for k in _ALL_FIELDS:
        v = row.get(k)
        if v is None:
            continue
        if isinstance(v, np.ndarray):
            v = v.tolist()
        elif isinstance(v, (np.integer,)):
            v = int(v)
        elif isinstance(v, (np.floating,)):
            v = float(v)
        elif isinstance(v, (np.bool_,)):
            v = bool(v)
        out[k] = v
    return out


class LanceDBAdapter:
    name = "lancedb"
    supports_persistence = True
    supports_exact_search = True
    supports_arrays = True
    supports_null = False  # Columnar Arrow table conflates missing key with SQL NULL

    def __init__(self, path: Optional[str] = None, raw_sql_negation: bool = False):
        """raw_sql_negation: if True, omits COALESCE(..., false) wrapper to probe
        3-valued SQL NULL divergence directly."""
        self._own_dir = path is None
        self.path = path or tempfile.mkdtemp(prefix="vc_lancedb_")
        self.raw_sql_negation = raw_sql_negation
        self.db = None
        self.table = None
        self.table_name = None
        self.dim = 8
        self.distance = "Dot"

    @property
    def semantics(self) -> dict:
        return {
            "set_payload_null_deletes": True,
            "three_valued_null": self.raw_sql_negation,
        }

    def _schema(self, dim: int):
        import pyarrow as pa
        return pa.schema([
            pa.field("id", pa.int64(), nullable=False),
            pa.field("vector", pa.list_(pa.float32(), dim), nullable=False),
            pa.field("dept", pa.string(), nullable=True),
            pa.field("tags", pa.list_(pa.string()), nullable=True),
            pa.field("level", pa.int64(), nullable=True),
            pa.field("price", pa.float64(), nullable=True),
            pa.field("flag", pa.bool_(), nullable=True),
            pa.field("note", pa.string(), nullable=True),
        ])

    def _make_row(self, pid: int, vec, payload: dict) -> dict:
        arr = np.asarray(vec, dtype=np.float32)
        if self.distance == "Cosine":
            n = float(np.linalg.norm(arr))
            if n > 0:
                arr = arr / n
        row = {"id": int(pid), "vector": arr.tolist()}
        for k in _ALL_FIELDS:
            v = payload.get(k, None)
            if k == "tags" and v is not None:
                v = list(v)
            row[k] = v
        return row

    def reset(self, dim: int, distance: str) -> None:
        import lancedb
        self.dim = dim
        self.distance = distance
        if self.db is None:
            self.db = lancedb.connect(self.path)
        if self.table_name is not None:
            try:
                self.db.drop_table(self.table_name)
            except Exception:
                pass
        self.table_name = "vc_" + uuid.uuid4().hex[:10]
        self.table = self.db.create_table(self.table_name, schema=self._schema(dim))

    def reopen(self) -> None:
        import lancedb
        self.table = None
        self.db = lancedb.connect(self.path)
        self.table = self.db.open_table(self.table_name)

    def close(self) -> None:
        if self.db is not None and self.table_name is not None:
            try:
                self.db.drop_table(self.table_name)
            except Exception:
                pass
        self.table = None
        self.db = None
        if self._own_dir:
            shutil.rmtree(self.path, ignore_errors=True)

    def _convert_score(self, raw_dist: float) -> float:
        if self.distance == "Euclid":
            # LanceDB L2 returns squared L2 distance
            return math.sqrt(max(0.0, float(raw_dist)))
        if self.distance == "Cosine":
            return 1.0 - float(raw_dist)
        # LanceDB dot metric returns 1 - dot(a, b)
        return 1.0 - float(raw_dist)

    def _where(self, flt) -> Optional[str]:
        if flt is None:
            return None
        return _to_lance_sql(F.as_bool(flt), raw_sql_negation=self.raw_sql_negation)

    def apply(self, op: O.Op) -> None:
        import pyarrow as pa
        if isinstance(op, O.Upsert):
            # Deduplicate batch keeping last write (Qdrant/SQL last-write-wins)
            dedup = {}
            for i, v, p in op.points:
                dedup[int(i)] = (v, O.thaw(p))
            rows = [self._make_row(i, v, p) for i, (v, p) in dedup.items()]
            tbl_batch = pa.Table.from_pylist(rows, schema=self._schema(self.dim))
            (
                self.table.merge_insert("id")
                .when_matched_update_all()
                .when_not_matched_insert_all()
                .execute(tbl_batch)
            )
        elif isinstance(op, O.UpdateVector):
            arr = np.asarray(op.vector, dtype=np.float32)
            if self.distance == "Cosine":
                n = float(np.linalg.norm(arr))
                if n > 0:
                    arr = arr / n
            # Preserve payload, replace vector via merge_insert
            existing = self.table.search().where(f"id = {op.pid}").to_list()
            if existing:
                row = dict(existing[0])
                row["vector"] = arr.tolist()
                batch = pa.Table.from_pylist([row], schema=self._schema(self.dim))
                self.table.merge_insert("id").when_matched_update_all().execute(batch)
        elif isinstance(op, O.SetPayload):
            upd = O.thaw(op.payload)
            if not upd:
                return
            id_list = ", ".join(str(i) for i in op.pids)
            sql_vals = {k: _sql_lit(v) for k, v in upd.items() if k in _ALL_FIELDS and k != "tags"}
            if sql_vals:
                self.table.update(where=f"id IN ({id_list})", values_sql=sql_vals)
            if "tags" in upd:
                # Array columns updated cleanly via read-modify merge_insert
                rows = self.table.search().where(f"id IN ({id_list})").to_list()
                for r in rows:
                    r["tags"] = list(upd["tags"]) if upd["tags"] is not None else None
                if rows:
                    batch = pa.Table.from_pylist(rows, schema=self._schema(self.dim))
                    self.table.merge_insert("id").when_matched_update_all().execute(batch)
        elif isinstance(op, O.SetPayloadByFilter):
            upd = O.thaw(op.payload)
            if not upd:
                return
            w = self._where(op.flt)
            rows = self.table.search().where(w).to_list()
            if not rows:
                return
            for r in rows:
                for k, v in upd.items():
                    if k in _ALL_FIELDS:
                        r[k] = list(v) if (k == "tags" and v is not None) else v
            batch = pa.Table.from_pylist(rows, schema=self._schema(self.dim))
            self.table.merge_insert("id").when_matched_update_all().execute(batch)
        elif isinstance(op, O.OverwritePayload):
            upd = O.thaw(op.payload)
            id_list = ", ".join(str(i) for i in op.pids)
            rows = self.table.search().where(f"id IN ({id_list})").to_list()
            for r in rows:
                for k in _ALL_FIELDS:
                    v = upd.get(k, None)
                    r[k] = list(v) if (k == "tags" and v is not None) else v
            if rows:
                batch = pa.Table.from_pylist(rows, schema=self._schema(self.dim))
                self.table.merge_insert("id").when_matched_update_all().execute(batch)
        elif isinstance(op, O.DeletePayload):
            id_list = ", ".join(str(i) for i in op.pids)
            sql_vals = {k: "NULL" for k in op.keys if k in _ALL_FIELDS and k != "tags"}
            if sql_vals:
                self.table.update(where=f"id IN ({id_list})", values_sql=sql_vals)
            if "tags" in op.keys:
                rows = self.table.search().where(f"id IN ({id_list})").to_list()
                for r in rows:
                    r["tags"] = None
                if rows:
                    batch = pa.Table.from_pylist(rows, schema=self._schema(self.dim))
                    self.table.merge_insert("id").when_matched_update_all().execute(batch)
        elif isinstance(op, O.Delete):
            if op.pids:
                id_list = ", ".join(str(i) for i in op.pids)
                self.table.delete(f"id IN ({id_list})")
        elif isinstance(op, O.DeleteByFilter):
            w = self._where(op.flt)
            self.table.delete(w)
        elif isinstance(op, O.CreateIndex):
            idx_type = _SCALAR_INDEX.get(op.key, "BTREE")
            if self.table.count_rows() > 0:
                self.table.create_scalar_index(op.key, index_type=idx_type, replace=True)
        elif isinstance(op, O.Rebuild):
            # Force fragment compaction + deletion-vector materialization + old version pruning
            self.table.optimize(cleanup_older_than=datetime.timedelta(seconds=0))
        elif isinstance(op, O.Restart):
            self.reopen()
        else:
            raise TypeError(op)

    def query(self, op: O.Op):
        if isinstance(op, O.Search):
            qvec = np.asarray(op.vector, dtype=np.float32)
            if self.distance == "Cosine":
                n = float(np.linalg.norm(qvec))
                if n > 0:
                    qvec = qvec / n
            q = self.table.search(qvec.tolist()).metric(_DIST_MAP[self.distance]).limit(op.k)
            w = self._where(op.flt)
            if w is not None:
                q = q.where(w, prefilter=True)
            if op.exact:
                q = q.bypass_vector_index()
            rows = q.to_list()
            return [(int(r["id"]), self._convert_score(r["_distance"]), _row_to_payload(r)) for r in rows]
        if isinstance(op, O.Count):
            w = self._where(op.flt)
            return int(self.table.count_rows(w))
        if isinstance(op, O.Scroll):
            w = self._where(op.flt)
            q = self.table.search()
            if w is not None:
                q = q.where(w)
            rows = q.limit(100000).to_list()
            return {int(r["id"]): _row_to_payload(r) for r in rows}
        if isinstance(op, O.Retrieve):
            if not op.pids:
                return {}
            id_list = ", ".join(str(i) for i in op.pids)
            rows = self.table.search().where(f"id IN ({id_list})").limit(len(op.pids) + 10).to_list()
            return {
                int(r["id"]): (np.asarray(r["vector"], dtype=np.float64), _row_to_payload(r))
                for r in rows
            }
        raise TypeError(op)
