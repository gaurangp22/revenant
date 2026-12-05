"""Adapter for DuckDB + VSS (HNSW vector index extension with experimental
persistence, HNSW index compaction, ART scalar indexes, and SQL filtering).

DuckDB-VSS represents the emerging embedded analytical VDBMS class (C++ core):
  - Fixed-size FLOAT[d] vector column with `CREATE INDEX ... USING HNSW`
  - `SET hnsw_enable_experimental_persistence = true`
  - `PRAGMA hnsw_compact_index('idx_vec')` + `CHECKPOINT` on Rebuild
  - Real persistent `.duckdb` file reopen on Restart / MR7
  - Supports ALL 6 payload fields including arrays (`VARCHAR[]`) and NULLs.
"""
from __future__ import annotations

import math
import os
import shutil
import tempfile
import uuid
from typing import Any, Optional

import numpy as np

from .. import filters as F
from .. import ops as O

_ALL_FIELDS = ("dept", "tags", "level", "price", "flag", "note")
_VSS_METRIC = {"Euclid": "l2sq", "Cosine": "cosine", "Dot": "ip"}
_DIST_FN = {
    "Euclid": "array_distance",
    "Cosine": "array_cosine_distance",
    "Dot": "array_negative_inner_product",
}


def _sql_lit(v: Any) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return "'" + v.replace("'", "''") + "'"
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_sql_lit(x) for x in v) + "]::VARCHAR[]"
    raise TypeError(v)


def _to_duck_sql(cond: Optional[F.Cond]) -> Optional[str]:
    """Translate VecContract filter AST to DuckDB SQL WHERE expression with
    two-valued Boolean semantics via COALESCE(..., FALSE)."""
    if cond is None:
        return None
    if isinstance(cond, F.Match):
        if cond.key == "tags":
            return f"list_contains(tags, {_sql_lit(cond.value)})"
        return f"({cond.key} = {_sql_lit(cond.value)})"
    if isinstance(cond, F.MatchAny):
        if cond.key == "tags":
            ors = " OR ".join(f"list_contains(tags, {_sql_lit(v)})" for v in cond.values)
            return f"({ors})"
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
            return "(tags IS NULL OR len(tags) = 0)"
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
            parts.append(f"COALESCE({_to_duck_sql(c)}, FALSE)")
        if cond.should:
            sh = " OR ".join(f"COALESCE({_to_duck_sql(c)}, FALSE)" for c in cond.should)
            parts.append(f"({sh})")
        for c in cond.must_not:
            parts.append(f"(NOT COALESCE({_to_duck_sql(c)}, FALSE))")
        if not parts:
            return "(1 = 1)"
        return "(" + " AND ".join(parts) + ")"
    raise TypeError(cond)


def _row_to_payload(vals) -> dict:
    out = {}
    for k, v in zip(_ALL_FIELDS, vals):
        if v is None:
            continue
        out[k] = list(v) if k == "tags" else v
    return out


class DuckDBVSSAdapter:
    name = "duckdb-vss"
    supports_persistence = True
    supports_exact_search = True
    supports_arrays = True
    supports_null = False

    def __init__(self, path: Optional[str] = None, enable_hnsw: bool = True):
        self._own_dir = path is None
        self.dir = path or tempfile.mkdtemp(prefix="vc_duckdb_")
        self.db_path = os.path.join(self.dir, "vc.duckdb")
        self.enable_hnsw = enable_hnsw
        self.con = None
        self.dim = 8
        self.distance = "Dot"
        self._hnsw_created = False
        self._scalar_indexes = set()

    @property
    def semantics(self) -> dict:
        return {"set_payload_null_deletes": True, "three_valued_null": False}

    def _connect(self):
        import duckdb
        con = duckdb.connect(self.db_path)
        if self.enable_hnsw:
            try:
                con.execute("LOAD vss;")
            except Exception:
                con.execute("INSTALL vss; LOAD vss;")
            con.execute("SET hnsw_enable_experimental_persistence = true;")
        self.con = con

    def reset(self, dim: int, distance: str) -> None:
        self.dim = dim
        self.distance = distance
        if self.con is not None:
            try:
                self.con.close()
            except Exception:
                pass
            self.con = None
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        wal = self.db_path + ".wal"
        if os.path.exists(wal):
            os.remove(wal)
        self._connect()
        self.con.execute(f"""
            CREATE TABLE pts (
                id BIGINT PRIMARY KEY,
                vec FLOAT[{dim}] NOT NULL,
                dept VARCHAR,
                tags VARCHAR[],
                level BIGINT,
                price DOUBLE,
                flag BOOLEAN,
                note VARCHAR
            )
        """)
        self._hnsw_created = False
        self._scalar_indexes = set()
        if self.enable_hnsw:
            metric = _VSS_METRIC[distance]
            self.con.execute(
                f"CREATE INDEX idx_vec ON pts USING HNSW (vec) WITH (metric = '{metric}', M = 8, ef_construction = 32)"
            )
            self._hnsw_created = True

    def reopen(self) -> None:
        if self.con is not None:
            self.con.execute("CHECKPOINT")
            self.con.close()
            self.con = None
        self._connect()

    def close(self) -> None:
        if self.con is not None:
            try:
                self.con.close()
            except Exception:
                pass
            self.con = None
        if self._own_dir:
            shutil.rmtree(self.dir, ignore_errors=True)

    def _vec_list(self, v) -> list:
        arr = np.asarray(v, dtype=np.float32)
        if self.distance == "Cosine":
            n = float(np.linalg.norm(arr))
            if n > 0:
                arr = arr / n
        return arr.tolist()

    def _convert_score(self, raw_dist: float) -> float:
        if self.distance == "Euclid":
            return float(raw_dist)  # array_distance is Euclidean L2
        if self.distance == "Cosine":
            return 1.0 - float(raw_dist)
        # array_negative_inner_product returns -dot(a, b)
        return -float(raw_dist)

    def apply(self, op: O.Op) -> None:
        if isinstance(op, O.Upsert):
            for i, v, p in op.points:
                pd = O.thaw(p)
                self.con.execute(
                    f"INSERT OR REPLACE INTO pts VALUES (?, ?::FLOAT[{self.dim}], ?, ?, ?, ?, ?, ?)",
                    [int(i), self._vec_list(v), pd.get("dept"), pd.get("tags"),
                     pd.get("level"), pd.get("price"), pd.get("flag"), pd.get("note")],
                )
        elif isinstance(op, O.UpdateVector):
            self.con.execute(
                f"UPDATE pts SET vec = ?::FLOAT[{self.dim}] WHERE id = ?",
                [self._vec_list(op.vector), int(op.pid)],
            )
        elif isinstance(op, O.SetPayload):
            upd = O.thaw(op.payload)
            cols = [k for k in upd if k in _ALL_FIELDS]
            if not cols or not op.pids:
                return
            sets = ", ".join(f"{k} = {_sql_lit(upd[k])}" for k in cols)
            ids = ", ".join(str(i) for i in op.pids)
            self.con.execute(f"UPDATE pts SET {sets} WHERE id IN ({ids})")
        elif isinstance(op, O.SetPayloadByFilter):
            upd = O.thaw(op.payload)
            cols = [k for k in upd if k in _ALL_FIELDS]
            if not cols:
                return
            sets = ", ".join(f"{k} = {_sql_lit(upd[k])}" for k in cols)
            w = _to_duck_sql(F.as_bool(op.flt))
            self.con.execute(f"UPDATE pts SET {sets} WHERE {w}")
        elif isinstance(op, O.OverwritePayload):
            upd = O.thaw(op.payload)
            if not op.pids:
                return
            sets = ", ".join(f"{k} = {_sql_lit(upd.get(k, None))}" for k in _ALL_FIELDS)
            ids = ", ".join(str(i) for i in op.pids)
            self.con.execute(f"UPDATE pts SET {sets} WHERE id IN ({ids})")
        elif isinstance(op, O.DeletePayload):
            cols = [k for k in op.keys if k in _ALL_FIELDS]
            if not cols or not op.pids:
                return
            sets = ", ".join(f"{k} = NULL" for k in cols)
            ids = ", ".join(str(i) for i in op.pids)
            self.con.execute(f"UPDATE pts SET {sets} WHERE id IN ({ids})")
        elif isinstance(op, O.Delete):
            if op.pids:
                ids = ", ".join(str(i) for i in op.pids)
                self.con.execute(f"DELETE FROM pts WHERE id IN ({ids})")
        elif isinstance(op, O.DeleteByFilter):
            w = _to_duck_sql(F.as_bool(op.flt))
            self.con.execute(f"DELETE FROM pts WHERE {w}")
        elif isinstance(op, O.CreateIndex):
            if op.key in _ALL_FIELDS and op.key != "tags" and op.key not in self._scalar_indexes:
                self.con.execute(f"CREATE INDEX idx_{op.key} ON pts ({op.key})")
                self._scalar_indexes.add(op.key)
        elif isinstance(op, O.Rebuild):
            if self._hnsw_created:
                self.con.execute("PRAGMA hnsw_compact_index('idx_vec')")
            self.con.execute("CHECKPOINT")
        elif isinstance(op, O.Restart):
            self.reopen()
        else:
            raise TypeError(op)

    def query(self, op: O.Op):
        if isinstance(op, O.Search):
            qvec = self._vec_list(op.vector)
            fn = _DIST_FN[self.distance]
            w = _to_duck_sql(F.as_bool(op.flt)) if op.flt is not None else None
            where_sql = f"WHERE {w}" if w is not None else ""
            # DuckDB's vss HNSW optimizer rule requires a SQL constant array literal
            # for HNSW_INDEX_SCAN; for exact=True we add +0.0 to force a flat exact scan.
            if op.exact:
                rows = self.con.execute(
                    f"SELECT id, {fn}(vec, ?::FLOAT[{self.dim}]) AS d, dept, tags, level, price, flag, note "
                    f"FROM pts {where_sql} ORDER BY ({fn}(vec, ?::FLOAT[{self.dim}]) + 0.0) ASC, id ASC LIMIT {int(op.k)}",
                    [qvec, qvec],
                ).fetchall()
            else:
                qlit = "[" + ",".join(f"{float(x):.7g}" for x in qvec) + f"]::FLOAT[{self.dim}]"
                rows = self.con.execute(
                    f"SELECT id, {fn}(vec, {qlit}) AS d, dept, tags, level, price, flag, note "
                    f"FROM pts {where_sql} ORDER BY {fn}(vec, {qlit}) ASC LIMIT {int(op.k)}"
                ).fetchall()
            return [(int(r[0]), self._convert_score(r[1]), _row_to_payload(r[2:])) for r in rows]
        if isinstance(op, O.Count):
            w = _to_duck_sql(F.as_bool(op.flt)) if op.flt is not None else None
            where_sql = f"WHERE {w}" if w is not None else ""
            return int(self.con.execute(f"SELECT COUNT(*) FROM pts {where_sql}").fetchone()[0])
        if isinstance(op, O.Scroll):
            w = _to_duck_sql(F.as_bool(op.flt)) if op.flt is not None else None
            where_sql = f"WHERE {w}" if w is not None else ""
            rows = self.con.execute(
                f"SELECT id, dept, tags, level, price, flag, note FROM pts {where_sql}"
            ).fetchall()
            return {int(r[0]): _row_to_payload(r[1:]) for r in rows}
        if isinstance(op, O.Retrieve):
            if not op.pids:
                return {}
            ids = ", ".join(str(i) for i in op.pids)
            rows = self.con.execute(
                f"SELECT id, vec, dept, tags, level, price, flag, note FROM pts WHERE id IN ({ids})"
            ).fetchall()
            return {int(r[0]): (np.asarray(r[1], dtype=np.float64), _row_to_payload(r[2:])) for r in rows}
        raise TypeError(op)
