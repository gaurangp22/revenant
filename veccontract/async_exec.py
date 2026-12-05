"""Asynchronous (wait=false) and concurrent reader/writer contract testing.

Closes the synchronous-only limitation of prior work by testing two exact
properties that hold even when writes are applied asynchronously:

  O10_async_convergence  - After issuing writes with wait=false (or interleaved
      concurrent queries) and waiting for the collection to reach quiescence
      (collection status == green / optimizer idle), the final logical state
      MUST agree with the sequential reference model (Q1, Q2, Q7).
  O11_async_monotonicity - During concurrent queries issued while async writes
      are in flight, a query may legally observe either the pre-write or
      post-write state of a point, but MUST NEVER observe:
        (a) an out-of-thin-air ID that was never inserted in the history, or
        (b) a torn/corrupted payload that does not match ANY historical version
            of that point's payload produced by the write sequence!
"""
from __future__ import annotations

import concurrent.futures
import time
from dataclasses import dataclass, field
from typing import Dict, List, Sequence, Set, Tuple

from . import ops as O
from .oracles import Violation, check, norm_payload
from .reference import ReferenceModel


@dataclass
class AsyncRunReport:
    violations: List[Violation] = field(default_factory=list)
    writes_issued: int = 0
    concurrent_queries: int = 0
    quiescence_ms: float = 0.0
    final_probes_checked: int = 0


def _collect_valid_versions(ops: Sequence[O.Op], dim: int, distance: str) -> Tuple[ReferenceModel, Set[int], Dict[int, List[dict]]]:
    """Compute the final reference state AND the set of all legal historical
    payloads every point ID ever held during the sequence."""
    ref = ReferenceModel(dim, distance)
    ever_ids: Set[int] = set()
    valid_payloads: Dict[int, List[dict]] = {}
    for op in ops:
        if not op.is_write or not ref.precondition(op):
            continue
        ref.apply(op)
        for pid, (_, payload) in ref.points.items():
            ever_ids.add(pid)
            np_ = norm_payload(payload)
            hist = valid_payloads.setdefault(pid, [])
            if np_ not in hist:
                hist.append(np_)
    return ref, ever_ids, valid_payloads


def run_async_concurrent_sequence(
    qdrant_adapter,
    ops: Sequence[O.Op],
    dim: int,
    distance: str,
    probe_ops: Sequence[O.Op],
    quiescence_timeout: float = 30.0,
) -> AsyncRunReport:
    """Run writes asynchronously (wait=False) on Qdrant while a concurrent
    reader thread fires queries, then wait for quiescence and check exact
    convergence against the reference model.
    """
    from qdrant_client import models as m
    from . import filters as F
    from . import reference as R

    prev_sem = R.configure(set_payload_null_deletes=bool(getattr(qdrant_adapter, "semantics", {}).get("set_payload_null_deletes", True)))
    try:
        return _run_async_concurrent_sequence_impl(qdrant_adapter, ops, dim, distance, probe_ops, quiescence_timeout, m, F)
    finally:
        R.configure(**prev_sem)


def _run_async_concurrent_sequence_impl(qdrant_adapter, ops, dim, distance, probe_ops, quiescence_timeout, m, F) -> AsyncRunReport:
    report = AsyncRunReport()
    final_ref, ever_ids, valid_payloads = _collect_valid_versions(ops, dim, distance)
    qdrant_adapter.reset(dim, distance)
    c = qdrant_adapter.coll
    cl = qdrant_adapter.client

    writes = []
    queries = []
    ref_sim = ReferenceModel(dim, distance)
    for op in ops:
        if not ref_sim.precondition(op):
            continue
        if op.is_write:
            ref_sim.apply(op)
            writes.append(op)
        else:
            queries.append(op)

    stop_reader = False
    reader_violations: List[Violation] = []

    def _apply_async(op: O.Op) -> None:
        q = lambda f: F.to_qdrant(F.as_bool(f))
        if isinstance(op, O.Upsert):
            cl.upsert(c, points=[m.PointStruct(id=i, vector=list(v), payload=O.thaw(p)) for i, v, p in op.points], wait=False)
        elif isinstance(op, O.UpdateVector):
            cl.update_vectors(c, points=[m.PointVectors(id=op.pid, vector=list(op.vector))], wait=False)
        elif isinstance(op, O.SetPayload):
            cl.set_payload(c, payload=O.thaw(op.payload), points=list(op.pids), wait=False)
        elif isinstance(op, O.SetPayloadByFilter):
            cl.set_payload(c, payload=O.thaw(op.payload), points=q(op.flt), wait=False)
        elif isinstance(op, O.OverwritePayload):
            cl.overwrite_payload(c, payload=O.thaw(op.payload), points=list(op.pids), wait=False)
        elif isinstance(op, O.DeletePayload):
            cl.delete_payload(c, keys=list(op.keys), points=list(op.pids), wait=False)
        elif isinstance(op, O.Delete):
            cl.delete(c, points_selector=m.PointIdsList(points=list(op.pids)), wait=False)
        elif isinstance(op, O.DeleteByFilter):
            cl.delete(c, points_selector=m.FilterSelector(filter=q(op.flt)), wait=False)
        elif isinstance(op, O.CreateIndex):
            _SCHEMA = {"keyword": "KEYWORD", "integer": "INTEGER", "float": "FLOAT", "bool": "BOOL"}
            cl.create_payload_index(c, field_name=op.key, field_schema=getattr(m.PayloadSchemaType, _SCHEMA[op.schema]), wait=False)
        elif isinstance(op, O.Rebuild):
            cl.update_collection(c, hnsw_config=m.HnswConfigDiff(m=op.m))

    def _reader_loop() -> int:
        n_q = 0
        idx = 0
        while not stop_reader and queries:
            qop = queries[idx % len(queries)]
            idx += 1
            try:
                obs = qdrant_adapter.query(qop)
                n_q += 1
            except Exception:
                continue
            # Check O11_async_monotonicity: no out-of-thin-air IDs or torn payloads
            if isinstance(qop, O.Search):
                for pid, _, payload in obs:
                    if pid not in ever_ids:
                        reader_violations.append(Violation(
                            "O11_async_monotonicity", n_q,
                            f"concurrent search observed out-of-thin-air id {pid}", {"id": pid}))
                        return n_q
                    np_ = norm_payload(payload)
                    if np_ not in valid_payloads.get(pid, []):
                        reader_violations.append(Violation(
                            "O11_async_monotonicity", n_q,
                            f"concurrent search observed torn payload for id {pid}: {np_}",
                            {"id": pid, "observed": np_}))
                        return n_q
            elif isinstance(qop, O.Scroll):
                for pid, payload in obs.items():
                    if pid not in ever_ids:
                        reader_violations.append(Violation(
                            "O11_async_monotonicity", n_q,
                            f"concurrent scroll observed out-of-thin-air id {pid}", {"id": pid}))
                        return n_q
                    np_ = norm_payload(payload)
                    if np_ not in valid_payloads.get(pid, []):
                        reader_violations.append(Violation(
                            "O11_async_monotonicity", n_q,
                            f"concurrent scroll observed torn payload for id {pid}: {np_}",
                            {"id": pid, "observed": np_}))
                        return n_q
        return n_q

    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        fut = ex.submit(_reader_loop)
        try:
            for w in writes:
                _apply_async(w)
                report.writes_issued += 1
        finally:
            stop_reader = True
            report.concurrent_queries = fut.result(timeout=30)

    report.violations.extend(reader_violations)

    # Barrier: issue one waited no-op/delete on a non-existent ID + wait for collection GREEN
    t0 = time.time()
    cl.delete(c, points_selector=m.PointIdsList(points=[999999999]), wait=True)
    while time.time() - t0 < quiescence_timeout:
        info = cl.get_collection(c)
        if str(info.status).lower().endswith("green"):
            break
        time.sleep(0.1)
    report.quiescence_ms = round((time.time() - t0) * 1000.0, 2)

    # Check O10_async_convergence across all probe queries against final_ref
    for j, pop in enumerate(probe_ops):
        try:
            obs = qdrant_adapter.query(pop)
        except Exception as e:
            report.violations.append(Violation("E1_unexpected_error", j, f"post-quiescence probe failed: {e}"))
            continue
        report.final_probes_checked += 1
        for v in check(pop, j, final_ref, obs):
            if v.kind == "EXACT":
                report.violations.append(Violation(
                    "O10_async_convergence", j,
                    f"post-quiescence {v.oracle}: {v.message}",
                    {"inner_oracle": v.oracle, **v.details},
                ))
                break
        if report.violations:
            break
    return report
