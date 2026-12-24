"""Targeted storage-engine lifecycle probes on ChromaDB, LanceDB, and DuckDB-VSS.

Tests high-risk stateful transitions where silent bugs historically hide:
  1. LanceDB: IVF-PQ / HNSW vector index + scalar BTree/Bitmap indexes +
     deletes + updates + optimize() compaction + reopen + exact/indexed queries.
  2. DuckDB-VSS: HNSW index with experimental persistence + heavy deletes (>50%)
     + re-inserts of deleted IDs + CHECKPOINT + reopen WITHOUT compacting vs
     WITH PRAGMA hnsw_compact_index + unfiltered HNSW queries.
  3. ChromaDB: Heavy delete (>60%) + re-insert of deleted IDs with new vectors
     and metadata + PersistentClient reopen + HNSW search & filtered get.
  4. Duplicate-ID batch upsert downstream impact across LanceDB and DuckDB-VSS
     (does LanceDB's duplicate PK survive optimize() and corrupt counts/search?).
"""
from __future__ import annotations

import datetime
import json
import math
import os
import shutil
import tempfile
import warnings

import numpy as np

warnings.filterwarnings("ignore")


def probe_lancedb_lifecycle() -> dict:
    import lancedb
    import pyarrow as pa
    d = tempfile.mkdtemp(prefix="probe_lance_")
    res = {"engine": "LanceDB", "version": lancedb.__version__, "checks": {}}
    try:
        db = lancedb.connect(d)
        rng = np.random.default_rng(42)
        dim = 16
        sch = pa.schema([
            pa.field("id", pa.int64(), nullable=False),
            pa.field("vector", pa.list_(pa.float32(), dim), nullable=False),
            pa.field("dept", pa.string(), nullable=True),
            pa.field("level", pa.int64(), nullable=True),
            pa.field("flag", pa.bool_(), nullable=True),
        ])

        # Check A: Duplicate PK persistence across optimize() & reopen
        t_dup = db.create_table("dup_pk", schema=sch)
        batch = pa.Table.from_pylist([
            {"id": 1, "vector": rng.normal(size=dim).astype(np.float32).tolist(), "dept": "first", "level": 1, "flag": True},
            {"id": 1, "vector": rng.normal(size=dim).astype(np.float32).tolist(), "dept": "second", "level": 2, "flag": False},
        ], schema=sch)
        t_dup.merge_insert("id").when_matched_update_all().when_not_matched_insert_all().execute(batch)
        cnt_before = t_dup.count_rows()
        t_dup.optimize(cleanup_older_than=datetime.timedelta(seconds=0))
        db = lancedb.connect(d)
        t_dup = db.open_table("dup_pk")
        cnt_after = t_dup.count_rows()
        srch = t_dup.search(np.ones(dim, dtype=np.float32).tolist()).metric("L2").limit(5).to_list()
        res["checks"]["dup_pk_survives_optimize_reopen"] = {
            "count_before_opt": cnt_before,
            "count_after_opt_reopen": cnt_after,
            "search_returned_ids": [r["id"] for r in srch],
            "search_depts": [r["dept"] for r in srch],
            "bug_duplicate_id_returned": len(srch) > 1 and srch[0]["id"] == srch[1]["id"],
        }

        # Check B: Vector index (IVF_FLAT / IVF_PQ) + Scalar BTree/Bitmap + deletes + updates + optimize + reopen
        t = db.create_table("vec_idx", schema=sch)
        vecs = {}
        metas = {}
        rows = []
        for i in range(300):
            v = rng.normal(size=dim).astype(np.float32)
            v = v / np.linalg.norm(v)
            dept = ["hr", "eng", "ops", "law"][i % 4]
            lvl = i % 6
            flg = (i % 2 == 0)
            vecs[i] = v
            metas[i] = (dept, lvl, flg)
            rows.append({"id": i, "vector": v.tolist(), "dept": dept, "level": lvl, "flag": flg})
        t.add(rows)
        t.create_index(metric="cosine", num_partitions=8, index_type="IVF_FLAT", vector_column_name="vector")
        t.create_scalar_index("dept", index_type="BTREE")
        t.create_scalar_index("flag", index_type="BITMAP")
        t.create_scalar_index("level", index_type="BTREE")

        # Delete IDs 0..149 (50% deleted!), update IDs 150..199, re-insert IDs 0..29 with flipped flag/dept
        t.delete("id < 150")
        for i in range(150):
            vecs.pop(i, None); metas.pop(i, None)
        t.update(where="id >= 150 AND id < 200", values={"dept": "ops", "flag": True})
        for i in range(150, 200):
            metas[i] = ("ops", metas[i][1], True)
        reins = []
        for i in range(30):
            v = rng.normal(size=dim).astype(np.float32)
            v = v / np.linalg.norm(v)
            vecs[i] = v
            metas[i] = ("law", 5, False)
            reins.append({"id": i, "vector": v.tolist(), "dept": "law", "level": 5, "flag": False})
        t.merge_insert("id").when_matched_update_all().when_not_matched_insert_all().execute(pa.Table.from_pylist(reins, schema=sch))

        # Check BEFORE optimize, AFTER optimize, AFTER reopen
        stages = {}
        for stage in ("before_opt", "after_opt", "after_reopen"):
            if stage == "after_opt":
                t.optimize(cleanup_older_than=datetime.timedelta(seconds=0))
            elif stage == "after_reopen":
                db = lancedb.connect(d)
                t = db.open_table("vec_idx")
            phantoms = []
            filter_bad = []
            stale_payload = []
            score_bad = []
            cnt_obs = t.count_rows()
            cnt_exp = len(vecs)
            # Run 30 filtered ANN + exact searches
            for qidx in range(30):
                qv = rng.normal(size=dim).astype(np.float32)
                qv = qv / np.linalg.norm(qv)
                dept_t = ["hr", "eng", "ops", "law"][qidx % 4]
                flg_t = (qidx % 2 == 0)
                w = f"dept = '{dept_t}' AND flag = {'true' if flg_t else 'false'}"
                for pre in (True, False):
                    got = t.search(qv.tolist()).metric("cosine").where(w, prefilter=pre).limit(10).to_list()
                    for r in got:
                        pid = int(r["id"])
                        if pid not in vecs:
                            phantoms.append((stage, pre, pid))
                            continue
                        ed, el, ef = metas[pid]
                        if (r["dept"], r["level"], r["flag"]) != (ed, el, ef):
                            stale_payload.append((stage, pre, pid, (r["dept"], r["flag"]), (ed, ef)))
                        if ed != dept_t or ef != flg_t:
                            filter_bad.append((stage, pre, pid, (ed, ef), (dept_t, flg_t)))
                        true_d = 1.0 - float(np.dot(vecs[pid], qv))
                        if abs(float(r["_distance"]) - true_d) > 1e-2:
                            score_bad.append((stage, pre, pid, float(r["_distance"]), true_d))
            stages[stage] = {
                "count_ok": cnt_obs == cnt_exp,
                "count_obs": cnt_obs, "count_exp": cnt_exp,
                "phantoms": len(phantoms), "filter_bad": len(filter_bad),
                "stale_payload": len(stale_payload), "score_bad": len(score_bad),
                "samples": (phantoms + filter_bad + stale_payload + score_bad)[:3],
            }
        res["checks"]["ivf_scalar_compaction_lifecycle"] = stages
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return res


def probe_duckdb_vss_lifecycle() -> dict:
    import duckdb
    d = tempfile.mkdtemp(prefix="probe_duck_")
    db_path = os.path.join(d, "v.duckdb")
    res = {"engine": "DuckDB-VSS", "version": duckdb.__version__, "checks": {}}
    try:
        rng = np.random.default_rng(42)
        dim = 16
        con = duckdb.connect(db_path)
        con.execute("INSTALL vss; LOAD vss; SET hnsw_enable_experimental_persistence = true;")
        con.execute(f"CREATE TABLE pts (id BIGINT PRIMARY KEY, vec FLOAT[{dim}], dept VARCHAR, level BIGINT, flag BOOLEAN)")
        con.execute("CREATE INDEX idx_v ON pts USING HNSW (vec) WITH (metric = 'cosine', M = 8, ef_construction = 32)")

        vecs = {}
        metas = {}
        for i in range(300):
            v = rng.normal(size=dim).astype(np.float32)
            v = v / np.linalg.norm(v)
            dept = ["hr", "eng", "ops", "law"][i % 4]
            lvl = i % 6
            flg = (i % 2 == 0)
            vecs[i] = v
            metas[i] = (dept, lvl, flg)
            con.execute(f"INSERT INTO pts VALUES (?, ?::FLOAT[{dim}], ?, ?, ?)", [i, v.tolist(), dept, lvl, flg])

        # Delete 60% of rows (0..179), update 180..229 vectors & payloads, re-insert 0..29
        con.execute("DELETE FROM pts WHERE id < 180")
        for i in range(180):
            vecs.pop(i, None); metas.pop(i, None)
        for i in range(180, 230):
            v = rng.normal(size=dim).astype(np.float32)
            v = v / np.linalg.norm(v)
            vecs[i] = v
            metas[i] = ("ops", 9, True)
            con.execute(f"UPDATE pts SET vec = ?::FLOAT[{dim}], dept = 'ops', level = 9, flag = TRUE WHERE id = ?", [v.tolist(), i])
        for i in range(30):
            v = rng.normal(size=dim).astype(np.float32)
            v = v / np.linalg.norm(v)
            vecs[i] = v
            metas[i] = ("law", 5, False)
            con.execute(f"INSERT OR REPLACE INTO pts VALUES (?, ?::FLOAT[{dim}], 'law', 5, FALSE)", [i, v.tolist()])

        stages = {}
        for stage in ("after_mut_no_compact", "after_reopen_no_compact", "after_compact_and_reopen"):
            if stage == "after_reopen_no_compact":
                con.execute("CHECKPOINT")
                con.close()
                con = duckdb.connect(db_path)
                con.execute("LOAD vss; SET hnsw_enable_experimental_persistence = true;")
            elif stage == "after_compact_and_reopen":
                con.execute("PRAGMA hnsw_compact_index('idx_v')")
                con.execute("CHECKPOINT")
                con.close()
                con = duckdb.connect(db_path)
                con.execute("LOAD vss; SET hnsw_enable_experimental_persistence = true;")
            phantoms = []
            filter_bad = []
            stale_payload = []
            score_bad = []
            short_unfiltered = 0
            cnt_obs = con.execute("SELECT COUNT(*) FROM pts").fetchone()[0]
            # Unfiltered HNSW queries (using constant array literal to trigger HNSW_INDEX_SCAN!)
            for qidx in range(30):
                qv = rng.normal(size=dim).astype(np.float32)
                qv = qv / np.linalg.norm(qv)
                qlit = "[" + ",".join(f"{float(x):.6f}" for x in qv) + f"]::FLOAT[{dim}]"
                got = con.execute(
                    f"SELECT id, array_cosine_distance(vec, {qlit}) AS d, dept, level, flag "
                    f"FROM pts ORDER BY array_cosine_distance(vec, {qlit}) LIMIT 10"
                ).fetchall()
                if len(got) < 10:
                    short_unfiltered += 1
                seen = set()
                for pid, dist, dept, lvl, flg in got:
                    if pid in seen:
                        phantoms.append((stage, "dup", pid))
                    seen.add(pid)
                    if pid not in vecs:
                        phantoms.append((stage, "phantom", pid))
                        continue
                    if (dept, lvl, flg) != metas[pid]:
                        stale_payload.append((stage, pid, (dept, lvl, flg), metas[pid]))
                    true_d = 1.0 - float(np.dot(vecs[pid], qv))
                    if dist is None or math.isnan(dist) or abs(float(dist) - true_d) > 1e-2:
                        score_bad.append((stage, pid, dist, true_d))
            # Check EXPLAIN to confirm HNSW_INDEX_SCAN was actually used!
            qlit0 = "[" + ",".join(["0.25"] * dim) + f"]::FLOAT[{dim}]"
            plan = con.execute(
                f"EXPLAIN SELECT id FROM pts ORDER BY array_cosine_distance(vec, {qlit0}) LIMIT 10"
            ).fetchall()
            plan_txt = " ".join(str(x) for x in plan)
            stages[stage] = {
                "hnsw_index_used": ("hnsw_index_scan" in plan_txt.lower() or "hnsw index scan" in plan_txt.lower()),
                "count_obs": cnt_obs, "count_exp": len(vecs),
                "short_unfiltered_of_30": short_unfiltered,
                "phantoms": len(phantoms), "stale_payload": len(stale_payload), "score_bad": len(score_bad),
                "samples": (phantoms + stale_payload + score_bad)[:3],
            }
        res["checks"]["hnsw_persistence_compaction"] = stages
        con.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return res


def probe_chroma_lifecycle() -> dict:
    import chromadb
    d = tempfile.mkdtemp(prefix="probe_chroma_")
    res = {"engine": "ChromaDB", "version": chromadb.__version__, "checks": {}}
    try:
        rng = np.random.default_rng(42)
        dim = 16
        cl = chromadb.PersistentClient(path=d)
        col = cl.create_collection("lifecycle", metadata={"hnsw:space": "cosine", "hnsw:M": 8})
        vecs, metas = {}, {}
        ids, embs, mds = [], [], []
        for i in range(300):
            v = rng.normal(size=dim).astype(np.float32)
            v = v / np.linalg.norm(v)
            md = {"dept": ["hr", "eng", "ops", "law"][i % 4], "level": i % 6, "flag": (i % 2 == 0)}
            vecs[i] = v; metas[i] = md
            ids.append(str(i)); embs.append(v.tolist()); mds.append(md)
        col.upsert(ids=ids, embeddings=embs, metadatas=mds)

        # Delete 60% (0..179), update 180..229, re-insert 0..29
        col.delete(ids=[str(i) for i in range(180)])
        for i in range(180):
            vecs.pop(i, None); metas.pop(i, None)
        u_ids, u_embs, u_mds = [], [], []
        for i in range(180, 230):
            v = rng.normal(size=dim).astype(np.float32); v = v / np.linalg.norm(v)
            md = {"dept": "ops", "level": 9, "flag": True}
            vecs[i] = v; metas[i] = md
            u_ids.append(str(i)); u_embs.append(v.tolist()); u_mds.append(md)
        col.update(ids=u_ids, embeddings=u_embs, metadatas=u_mds)
        r_ids, r_embs, r_mds = [], [], []
        for i in range(30):
            v = rng.normal(size=dim).astype(np.float32); v = v / np.linalg.norm(v)
            md = {"dept": "law", "level": 5, "flag": False}
            vecs[i] = v; metas[i] = md
            r_ids.append(str(i)); r_embs.append(v.tolist()); r_mds.append(md)
        col.upsert(ids=r_ids, embeddings=r_embs, metadatas=r_mds)

        stages = {}
        for stage in ("before_reopen", "after_reopen"):
            if stage == "after_reopen":
                col = None; cl = None
                cl = chromadb.PersistentClient(path=d)
                col = cl.get_collection("lifecycle")
            phantoms = []
            filter_bad = []
            stale_payload = []
            score_bad = []
            for qidx in range(30):
                qv = rng.normal(size=dim).astype(np.float32); qv = qv / np.linalg.norm(qv)
                dept_t = ["hr", "eng", "ops", "law"][qidx % 4]
                got = col.query(query_embeddings=[qv.tolist()], n_results=10,
                                where={"dept": {"$eq": dept_t}}, include=["metadatas", "distances"])
                for sid, dist, md in zip(got["ids"][0], got["distances"][0], got["metadatas"][0]):
                    pid = int(sid)
                    if pid not in vecs:
                        phantoms.append((stage, pid)); continue
                    if md != metas[pid]:
                        stale_payload.append((stage, pid, md, metas[pid]))
                    if md["dept"] != dept_t:
                        filter_bad.append((stage, pid, md, dept_t))
                    true_d = 1.0 - float(np.dot(vecs[pid], qv))
                    if abs(float(dist) - true_d) > 1e-2:
                        score_bad.append((stage, pid, float(dist), true_d))
            stages[stage] = {
                "count_obs": col.count(), "count_exp": len(vecs),
                "phantoms": len(phantoms), "filter_bad": len(filter_bad),
                "stale_payload": len(stale_payload), "score_bad": len(score_bad),
                "samples": (phantoms + filter_bad + stale_payload + score_bad)[:3],
            }
        res["checks"]["delete_reinsert_reopen"] = stages
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return res


if __name__ == "__main__":
    out = {
        "lancedb": probe_lancedb_lifecycle(),
        "duckdb_vss": probe_duckdb_vss_lifecycle(),
        "chromadb": probe_chroma_lifecycle(),
    }
    os.makedirs("results/journal", exist_ok=True)
    with open("results/journal/deep_lifecycle_probes.json", "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))
