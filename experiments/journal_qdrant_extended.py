"""Extended Qdrant v1.20.3 experiments for the Q1 journal study:

  1. Latest release verification (v1.20.3): Dot, Cosine, Euclid + MR6 algebraic
     laws + D3 regression check + Windows hard-kill crash-restarts (Q10).
  2. High-dimensional graph-forced regime (d=128, initial batch 450-550 points,
     segment size > 250 KB >> 10 KB full-scan threshold) closing the 8D scan
     limitation of the conference version.
  3. Asynchronous (wait=false) + concurrent reader/writer stress testing
     checking O10_async_convergence and O11_async_monotonicity.
  4. Dimensionality & collection-size overhead breakdown (d in {8, 64, 128, 384})
     measuring reference-model vs SUT wall-clock cost.
"""
from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request

from veccontract import filters as F
from veccontract import ops as O
from veccontract.adapters.managed import ManagedQdrant
from veccontract.adapters.qdrant_adapter import QdrantAdapter, STRESS_PROFILE
from veccontract.async_exec import run_async_concurrent_sequence
from veccontract.campaign import run_campaign
from veccontract.generator import StatefulGenerator
from veccontract.metamorphic import probes


def run_d3_check(url: str) -> dict:
    from qdrant_client import QdrantClient, models as m
    cl = QdrantClient(url=url, timeout=30)
    c = "vc_d3_check"
    if cl.collection_exists(c):
        cl.delete_collection(c)
    cl.create_collection(c, vectors_config=m.VectorParams(size=4, distance=m.Distance.DOT))
    cl.create_payload_index(c, "flag", m.PayloadSchemaType.BOOL, wait=True)
    cl.upsert(c, points=[
        m.PointStruct(id=1, vector=[1, 0, 0, 0], payload={"flag": True}),
        m.PointStruct(id=2, vector=[0, 1, 0, 0], payload={"flag": False}),
    ], wait=True)
    cond = m.FieldCondition(key="flag", match=m.MatchValue(value=True))
    cnt = cl.count(c, count_filter=m.Filter(must=[cond], must_not=[cond]), exact=True).count
    cl.delete_collection(c)
    return {"version": cl.info().version, "d3_contradiction_count": cnt, "d3_fixed": cnt == 0}


def run_highdim_graph_forced(url: str, n_sequences: int = 20, dim: int = 128) -> dict:
    """Force HNSW graph construction and filtered graph traversal with d=128
    and 450-550 points (> 250 KB raw vectors >> 10 KB full_scan_threshold)."""
    from qdrant_client import QdrantClient
    a = QdrantAdapter(url, profile=STRESS_PROFILE)
    cl = QdrantClient(url=url, timeout=60)
    st = run_campaign(
        a, n_sequences=n_sequences, config="vecc_v2", seed0=2000, n_ops=45, dim=dim,
        distance="Cosine", id_pool=700, do_shrink=False, init_points=(450, 550),
        null_semantics="auto",
    )
    # Also measure indexed_vectors_count on one freshly seeded high-dim collection after wait
    a.reset(dim, "Cosine")
    g = StatefulGenerator(999, dim=dim, distance="Cosine", n_ops=45, id_pool=700, init_points=(500, 500))
    ops = g.generate()
    for op in ops[:15]:
        if op.is_write:
            try:
                a.apply(op)
            except Exception:
                pass
    # Wait up to 8s for HNSW indexing to finish and inspect collection info
    indexed = 0
    points_cnt = 0
    for _ in range(40):
        info = cl.get_collection(a.coll)
        indexed = info.indexed_vectors_count or 0
        points_cnt = info.points_count or 0
        if indexed > 0 and str(info.status).lower().endswith("green"):
            break
        time.sleep(0.2)
    a.close()
    res = st.to_json()
    res["dim"] = dim
    res["sample_points_count"] = points_cnt
    res["sample_indexed_vectors_count"] = indexed
    res["findings_sample"] = st.findings[:5]
    return res


def run_async_campaign(url: str, n_sequences: int = 30) -> dict:
    a = QdrantAdapter(url, profile=STRESS_PROFILE)
    total_writes = 0
    total_conc_q = 0
    quiescence_ms = []
    violations = []
    t0 = time.time()
    for s in range(n_sequences):
        ops = StatefulGenerator(5000 + s, dim=8, distance="Dot", n_ops=50, id_pool=250,
                                init_points=(150, 200)).generate()
        pr = probes(5000 + s, dim=8, id_pool=250)
        rep = run_async_concurrent_sequence(a, ops, dim=8, distance="Dot", probe_ops=pr)
        total_writes += rep.writes_issued
        total_conc_q += rep.concurrent_queries
        quiescence_ms.append(rep.quiescence_ms)
        if rep.violations:
            violations.append({"seed": 5000 + s, "violations": [v.to_json() for v in rep.violations]})
    a.close()
    return {
        "sequences": n_sequences,
        "total_async_writes": total_writes,
        "total_concurrent_queries": total_conc_q,
        "median_quiescence_ms": round(sorted(quiescence_ms)[len(quiescence_ms) // 2], 2),
        "max_quiescence_ms": round(max(quiescence_ms), 2),
        "n_violations": len(violations),
        "violations": violations[:5],
        "seconds": round(time.time() - t0, 2),
    }


def run_overhead_sweep(url: str) -> list:
    """Measure reference model vs SUT latency across dimensions d in {8, 64, 128, 384}."""
    from veccontract.reference import ReferenceModel
    rows = []
    a = QdrantAdapter(url, profile=STRESS_PROFILE)
    for dim in (8, 64, 128, 384):
        sut_t = 0.0
        ref_t = 0.0
        n_ops_exec = 0
        for s in range(5):
            ops = StatefulGenerator(8000 + s, dim=dim, distance="Cosine", n_ops=40, id_pool=300,
                                    init_points=(180, 200)).generate()
            ref = ReferenceModel(dim, "Cosine")
            a.reset(dim, "Cosine")
            for op in ops:
                if not ref.precondition(op):
                    continue
                n_ops_exec += 1
                t0 = time.perf_counter()
                if op.is_write:
                    a.apply(op)
                else:
                    a.query(op)
                sut_t += time.perf_counter() - t0
                t1 = time.perf_counter()
                if op.is_write:
                    ref.apply(op)
                else:
                    ref.answer(op)
                ref_t += time.perf_counter() - t1
        total = sut_t + ref_t
        rows.append({
            "dim": dim,
            "ops_executed": n_ops_exec,
            "sut_sec": round(sut_t, 3),
            "ref_sec": round(ref_t, 3),
            "ref_overhead_pct": round(100.0 * ref_t / max(1e-9, total), 2),
            "ops_per_sec": round(n_ops_exec / max(1e-9, total), 1),
        })
    a.close()
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", required=True)
    ap.add_argument("--out", default="results/journal/qdrant_extended.json")
    args = ap.parse_args()

    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    os.environ["no_proxy"] = "127.0.0.1,localhost"

    srv = ManagedQdrant(args.binary, port=6393)
    ver = srv.start()
    print(f"Started Qdrant {ver} at {srv.url}", flush=True)
    results = {"version": ver}
    try:
        # 1. D3 regression check
        results["d3_check"] = run_d3_check(srv.url)
        print("D3 check:", results["d3_check"], flush=True)

        # 2. Standard 3-distance campaign on v1.20.3 with vecc_v2 (includes MR6!)
        results["distances"] = {}
        a = QdrantAdapter(server=srv, profile=STRESS_PROFILE)
        for dist in ("Dot", "Cosine", "Euclid"):
            st = run_campaign(a, n_sequences=30, config="vecc_v2", seed0=100, n_ops=60, dim=8,
                              distance=dist, id_pool=400, do_shrink=False, init_points=(150, 250),
                              null_semantics="auto")
            dres = st.to_json()
            dres["findings_sample"] = st.findings[:5]
            results["distances"][dist] = dres
            print(f"Qdrant {ver} {dist}: findings={len(st.findings)}, ops={st.ops_executed}, sec={st.seconds:.1f}", flush=True)

        # 3. Crash-restart campaign on v1.20.3
        srv.restarts = 0
        st_cr = run_campaign(a, n_sequences=15, config="vecc_v2", seed0=500, n_ops=50, dim=8,
                             distance="Dot", id_pool=300, do_shrink=False, init_points=(120, 180),
                             null_semantics="auto", weight_overrides={"restart": 0.04})
        cr_res = st_cr.to_json()
        cr_res["total_hard_restarts"] = srv.restarts
        cr_res["findings_sample"] = st_cr.findings[:5]
        results["crash_restart"] = cr_res
        print(f"Qdrant {ver} crash-restart: restarts={srv.restarts}, findings={len(st_cr.findings)}", flush=True)
        a.close()

        # 4. High-dim graph-forced campaign (d=128)
        results["highdim_128"] = run_highdim_graph_forced(srv.url, n_sequences=20, dim=128)
        print(f"Qdrant {ver} d=128 graph-forced: findings={results['highdim_128']['n_findings']}, "
              f"indexed={results['highdim_128']['sample_indexed_vectors_count']}/{results['highdim_128']['sample_points_count']}", flush=True)

        # 5. Async (wait=false) + concurrent reader/writer campaign
        results["async_concurrent"] = run_async_campaign(srv.url, n_sequences=30)
        print(f"Qdrant {ver} async+concurrent: writes={results['async_concurrent']['total_async_writes']}, "
              f"conc_q={results['async_concurrent']['total_concurrent_queries']}, violations={results['async_concurrent']['n_violations']}", flush=True)

        # 6. Overhead & dimensionality sweep
        results["overhead_sweep"] = run_overhead_sweep(srv.url)
        print("Overhead sweep:", results["overhead_sweep"], flush=True)
    finally:
        srv.stop()

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(results, f, indent=2)
    print(f"Saved {args.out}", flush=True)


if __name__ == "__main__":
    main()
