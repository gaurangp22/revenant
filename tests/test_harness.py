"""Unit tests. Run:  python -m pytest -q tests"""
import random
import warnings

import numpy as np
import pytest

from revenant import filters as F
from revenant import ops as O
from revenant.adapters.faulty import FAULTS, FAULTS_14, FaultySystem
from revenant.campaign import run_campaign
from revenant.executor import run_sequence
from revenant.generator import StatefulGenerator
from revenant.reference import ReferenceModel
from revenant.shrink import make_predicate, shrink

warnings.filterwarnings("ignore")


# ---------------------------------------------------------------- filters
def test_documented_boolean_semantics():
    p = {"city": "London", "color": "red"}
    A, B = F.Match("city", "London"), F.Match("color", "blue")
    assert F.evaluate(F.Bool(should=(A, B)), 1, p)            # should == OR
    assert not F.evaluate(F.Bool(must=(A, B)), 1, p)          # must == AND
    assert not F.evaluate(F.Bool(must_not=(A, B)), 1, p)      # (NOT A) AND (NOT B)
    assert F.evaluate(F.Bool(must_not=(B,)), 1, p)


def test_type_strict_match_and_arrays():
    assert not F.evaluate(F.Match("level", 1), 1, {"level": True})
    assert F.evaluate(F.Match("tags", "x"), 1, {"tags": ["y", "x"]})
    assert F.evaluate(F.MatchAny("tags", ("q", "x")), 1, {"tags": ["y", "x"]})
    assert not F.evaluate(F.Match("tags", "x"), 1, {})


def test_is_empty_and_is_null():
    for p, empty, null in [({}, True, False), ({"k": None}, True, True), ({"k": []}, True, False), ({"k": ["a"]}, False, False)]:
        assert F.evaluate(F.IsEmpty("k"), 1, p) is empty
        assert F.evaluate(F.IsNull("k"), 1, p) is null


def test_range_boundaries():
    assert F.evaluate(F.Range("p", gte=2.0), 1, {"p": 2.0})
    assert not F.evaluate(F.Range("p", gt=2.0), 1, {"p": 2.0})
    assert not F.evaluate(F.Range("p", lt=1), 1, {"p": "a"})


@pytest.mark.parametrize("seed", range(30))
def test_rewrites_preserve_semantics(seed):
    rng = random.Random(seed)
    g = StatefulGenerator(seed)
    ids = list(range(40))
    payloads = {i: g.payload() for i in ids}
    f = g.filt(ids)
    for rule, eq in F.rewrites(f, rng, tuple(ids)):
        for i, p in payloads.items():
            assert F.evaluate(f, i, p) == F.evaluate(eq, i, p), rule


# -------------------------------------------------------------- reference
def test_reference_search_and_delete():
    m = ReferenceModel(2, "Dot")
    m.apply(O.Upsert([(1, (1.0, 0.0), {}), (2, (0.0, 1.0), {}), (3, (0.5, 0.5), {})]))
    assert [i for i, _ in m.answer(O.Search((1.0, 0.0), None, k=2))] == [1, 3]
    m.apply(O.Delete([1, 99]))
    assert [i for i, _ in m.answer(O.Search((1.0, 0.0), None, k=2))] == [3, 2]


def test_reference_payload_ops():
    m = ReferenceModel(2)
    m.apply(O.Upsert([(1, (1.0, 0.0), {"a": 1, "b": 2})]))
    m.apply(O.SetPayload([1], {"b": 3, "c": 4}))
    assert m.points[1][1] == {"a": 1, "b": 3, "c": 4}
    m.apply(O.OverwritePayload([1], {"z": 0}))
    assert m.points[1][1] == {"z": 0}
    m.apply(O.DeletePayload([1], ["z"]))
    assert m.points[1][1] == {}


# ----------------------------------------------------------- harness/e2e
def test_no_false_positives_on_correct_system():
    st = run_campaign(FaultySystem(()), 15, "vecc", n_ops=40)
    assert st.findings == []


@pytest.mark.parametrize("fault", sorted(FAULTS_14))
def test_every_seeded_fault_is_detected(fault):
    st = run_campaign(FaultySystem([fault]), 80, "vecc", n_ops=40, stop_after_first=True, do_shrink=False)
    assert st.findings, fault


@pytest.mark.parametrize("fault,dist,w_over", [
    ("F15_indexed_contradiction_skip", "Dot", None),
    ("F16_compaction_resurrects_filter_deletes", "Dot", None),
    ("F17_restart_drops_unflushed", "Dot", {"restart": 0.08}),
    ("F18_indexed_range_lte_as_lt", "Dot", None),
    ("F19_update_vector_skips_cosine_norm", "Cosine", None),
    ("F20_delete_payload_leaves_stale_index", "Dot", None),
])
def test_extended_faults_v2_detected(fault, dist, w_over):
    st = run_campaign(FaultySystem([fault]), 60, "vecc_v2", n_ops=40, distance=dist,
                      stop_after_first=True, do_shrink=False, weight_overrides=w_over)
    assert st.findings, fault


def test_mr6_algebraic_laws_catches_d3_class_immediately():
    # F15 mirrors Qdrant D3: MR6 catches it directly on the first sequence with an indexed field
    st = run_campaign(FaultySystem(["F15_indexed_contradiction_skip"]), 20, "mr_only", n_ops=40,
                      stop_after_first=True, do_shrink=False)
    assert st.findings and st.findings[0]["violation"]["oracle"] == "MR6_algebraic_laws"


def test_mr6_catches_upper_range_monotonicity_bug():
    # A system whose strict upper bound (<) returns points excluded by (<=) violates MR6
    class BrokenUpperRange(FaultySystem):
        def query(self, op):
            if isinstance(op, O.Scroll) and isinstance(op.flt, F.Range) and op.flt.lt is not None:
                return dict(self.m.points)  # erroneously returns all points for k < b
            return super().query(op)

    ops = [O.Upsert([(i, tuple([1.0] * 8), {"level": i, "price": float(i)}) for i in range(1, 10)])]
    viols = check_relations(BrokenUpperRange(()), ops, 8, "Dot", seed=0, id_pool=20,
                            relations=("MR6_algebraic_laws",))
    assert viols and viols[0].oracle == "MR6_algebraic_laws" and viols[0].details.get("op") == "<"


def test_shrinker_produces_small_failing_sequence():
    sysm = FaultySystem(["F10_exact_search_skips_kth"])
    for s in range(50):
        ops = StatefulGenerator(s).generate()
        r = run_sequence(sysm, ops, 8, "Dot")
        if r.first and r.first.oracle == "O5_exact_topk":
            pred = make_predicate(sysm, 8, "Dot", "O5_exact_topk")
            small = shrink(ops[: r.first.step + 1], pred)
            assert pred(small) and len(small) <= 3
            return
    pytest.fail("no failing sequence found")


def test_local_mode_smoke():
    pytest.importorskip("qdrant_client")
    from revenant.adapters.qdrant_adapter import QdrantAdapter
    st = run_campaign(QdrantAdapter(":memory:"), 3, "vecc", n_ops=30)
    assert st.ops_executed > 0 and st.findings == []


# ------------------------------------------------- MR4 (fresh rebuild)
from revenant.metamorphic import check_relations


def _mr4_fires(fault, seeds=range(60)):
    sysm = FaultySystem([fault])
    for s in seeds:
        ops = StatefulGenerator(s, n_ops=40).generate()
        if check_relations(sysm, ops, 8, "Dot", seed=s, id_pool=60, relations=("MR4_fresh_rebuild",)):
            return True
    return False


@pytest.mark.parametrize("fault", ["F08_overwrite_merges", "F09_upsert_keeps_old_payload",
                                   "F13_set_payload_filter_ignores_must_not"])
def test_mr4_silent_when_system_is_self_consistent(fault):
    """These faults give a *wrong but self-consistent* state. MR4 compares the
    system with itself, so it must not fire; the per-query oracles catch them."""
    assert not _mr4_fires(fault, seeds=range(25))


@pytest.mark.parametrize("fault", ["F02_stale_payload_index", "F07_count_includes_tombstones",
                                   "F11_stale_vector_until_rebuild"])
def test_mr4_detects_internal_inconsistency(fault):
    """These faults make query answers disagree with the system's own contents."""
    assert _mr4_fires(fault)


def test_mr4_independent_of_reference_null_semantics():
    """A system that deletes a key on set_payload(null) is self-consistent, so MR4
    must stay silent even though the reference model stores null."""
    class NullDeletes(FaultySystem):
        def apply(self, op):
            ids = None
            if isinstance(op, O.SetPayload):
                ids = list(op.pids)
            elif isinstance(op, O.SetPayloadByFilter):
                ids = self._match(op.flt)      # matching set *before* the write
            super().apply(op)
            if ids is not None:
                for k, v in O.thaw(op.payload).items():
                    if v is None:
                        for i in ids:
                            if i in self.m.points:
                                self.m.points[i][1].pop(k, None)
    sysm = NullDeletes(())
    for s in range(25):
        ops = StatefulGenerator(s, n_ops=40).generate()
        assert not check_relations(sysm, ops, 8, "Dot", seed=s, id_pool=60, relations=("MR4_fresh_rebuild",)), s


# ------------------------------------- metrics and null semantics
from revenant import reference as R


class _NullDeletes(FaultySystem):
    """Behaves like the Qdrant server: set_payload(key=None) removes the key."""
    semantics = {"set_payload_null_deletes": True}

    def apply(self, op):
        ids = list(op.pids) if isinstance(op, O.SetPayload) else (
            self._match(op.flt) if isinstance(op, O.SetPayloadByFilter) else None)
        super().apply(op)
        if ids is not None:
            for k, v in O.thaw(op.payload).items():
                if v is None:
                    for i in ids:
                        if i in self.m.points:
                            self.m.points[i][1].pop(k, None)


def test_valid_op_rate_ignores_ops_not_reached():
    st = run_campaign(FaultySystem(["F10_exact_search_skips_kth"]), 20, "vecc", n_ops=40, do_shrink=False)
    j = st.to_json()
    assert st.findings and j["ops_executed"] < j["ops_generated"]   # sequences stopped early
    assert j["ops_skipped"] == 0 and j["valid_op_rate"] == 1.0


def test_null_semantics_declared_store_and_restore():
    before = dict(R.SEMANTICS)
    ok = run_campaign(_NullDeletes(()), 30, "vecc", n_ops=40, do_shrink=False)          # declared: delete
    assert ok.findings == [] and ok.to_json()["null_semantics"]["modelled_deletes"] is True
    bad = run_campaign(_NullDeletes(()), 30, "vecc", n_ops=40, do_shrink=False, null_semantics="store")
    assert bad.findings, "forcing documented-literal semantics must expose the divergence"
    assert R.SEMANTICS == before, "campaign must restore global semantics"


def test_local_mode_null_semantics_probe():
    pytest.importorskip("qdrant_client")
    from importlib.metadata import version
    from revenant.adapters.qdrant_adapter import QdrantAdapter
    a = QdrantAdapter(":memory:")
    # qdrant-client local mode stored null on set_payload before 1.20; from 1.20
    # it removes the key, as the server does. The probe must report what it sees,
    # and the declared semantics for local mode must follow the probe.
    major, minor = (int(x) for x in version("qdrant-client").split(".")[:2])
    deletes = (major, minor) >= (1, 20)
    assert a.probe_null_semantics() is deletes
    assert a.semantics == {"set_payload_null_deletes": deletes}


# ------------------------------------------------- replay and reproducers
def test_ops_json_round_trip():
    for seed in range(20):
        for op in StatefulGenerator(seed, n_ops=60, id_pool=60).generate():
            assert O.to_json(O.from_json(O.to_json(op))) == O.to_json(op)


def test_self_checking_reproducer(tmp_path):
    """A reproducer replays its sequence and compares the last answer with the model.
    On a correct implementation (local mode) it must report no violation; with a
    corrupted expectation it must report one."""
    import subprocess
    import sys
    from revenant.shrink import repro_script
    ops = StatefulGenerator(3, n_ops=25, id_pool=40).generate()
    ops = ops[: max(i for i, o in enumerate(ops) if o.kind in ("scroll", "count")) + 1]
    src = repro_script(ops, 8, "Dot")
    assert "EXPECTED = " in src
    good = tmp_path / "good.py"
    good.write_text(src)
    p = subprocess.run([sys.executable, "-W", "ignore", str(good), ":memory:", "2"], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    assert "violated in 0 of 2 runs" in p.stdout
    bad = tmp_path / "bad.py"
    bad.write_text(src.replace("EXPECTED = {'kind': 'count', 'value': ", "EXPECTED = {'kind': 'count', 'value': 1000 + ")
                   .replace("EXPECTED = {'kind': 'scroll', 'value': {", "EXPECTED = {'kind': 'scroll', 'value': {99999: {}, "))
    p = subprocess.run([sys.executable, "-W", "ignore", str(bad), ":memory:", "1"], capture_output=True, text=True)
    assert p.returncode == 1 and "VIOLATION" in p.stdout, p.stdout + p.stderr


def test_disable_ops_removes_kind():
    from revenant.generator import DEFAULT_WEIGHTS
    w = {k: (0.0 if k == "rebuild" else v) for k, v in DEFAULT_WEIGHTS.items()}
    for seed in range(10):
        assert all(o.kind != "rebuild" for o in StatefulGenerator(seed, n_ops=80, weights=w).generate())


def test_mr_only_config_detects_self_inconsistency():
    # F07 (tombstones counted) makes the system disagree with a fresh copy of itself: MR4 must see it
    st = run_campaign(FaultySystem(["F07_count_includes_tombstones"]), 30, "mr_only", 0, 40, do_shrink=False)
    assert st.findings and all(f["violation"]["oracle"].startswith("MR") for f in st.findings)


def test_o9_checks_limit_nan_and_relative_tolerance():
    from revenant import oracles as OR
    m = ReferenceModel(2, "Dot")
    m.apply(O.Upsert([(1, (1000.0, 0.0), {}), (2, (1000.0, 0.0), {}), (3, (999.0, 0.0), {})]))
    op = O.Search((1000.0, 0.0), None, k=2, exact=True)
    # Returning > k results must trigger O9
    over = [(1, 1e6, {}), (2, 1e6, {}), (3, 999e3, {})]
    assert any(v.oracle == "O9_ordering" and "> k=" in v.message for v in OR.check(op, 0, m, over))
    # NaN score must trigger O9
    nan_obs = [(1, float("nan"), {}), (2, 1e6, {})]
    assert any(v.oracle == "O9_ordering" and "non-finite" in v.message for v in OR.check(op, 0, m, nan_obs))
    # Tiny relative float jitter on large Dot scores (1e6 vs 1e6 + 0.05) stays within rtol=1e-4
    jitter = [(1, 1e6, {}), (2, 1e6 + 0.05, {})]
    assert not any(v.oracle == "O9_ordering" for v in OR.check(op, 0, m, jitter))


def test_faulty_system_clean_under_null_delete_semantics():
    # Fault-free FaultySystem must stay consistent with ReferenceModel when null_semantics="delete"
    st = run_campaign(FaultySystem(()), 25, "vecc_v2", n_ops=40, null_semantics="delete", do_shrink=False)
    assert st.findings == [], st.findings


@pytest.mark.skipif(not __import__("os").environ.get("VC_QDRANT_BINARY"),
                    reason="set VC_QDRANT_BINARY to a qdrant binary to test crash-restart")
def test_managed_crash_restart_keeps_acknowledged_writes():
    import os
    from revenant.adapters.managed import ManagedQdrant
    from revenant.adapters.qdrant_adapter import QdrantAdapter
    srv = ManagedQdrant(os.environ["VC_QDRANT_BINARY"], port=6395)
    srv.start()
    try:
        a = QdrantAdapter(server=srv)
        ops = [O.Upsert([(i, [float(i), 1.0], {"k": "a"}) for i in range(20)]), O.Delete([3, 4]),
               O.Restart(), O.Count(None), O.Scroll(None)]
        r = run_sequence(a, ops, 2, "Dot", stop_at_first=False)
        assert srv.restarts == 1 and not r.violations, r.violations
        a.close()
    finally:
        srv.stop()
