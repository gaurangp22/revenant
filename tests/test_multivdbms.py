"""Unit and integration tests for the Revenant cross-vendor adapters,
algebraic laws (MR6), persistence invariance (MR7), and extended faults.
"""
import warnings
import pytest

from revenant import filters as F
from revenant import ops as O
from revenant.campaign import run_campaign

warnings.filterwarnings("ignore")


def test_chroma_overwrite_replaces_metadata():
    pytest.importorskip("chromadb")
    from revenant.adapters.chroma_adapter import ChromaAdapter
    a = ChromaAdapter()
    try:
        a.reset(4, "Euclid")
        a.apply(O.Upsert([(1, (1.0, 0.0, 0.0, 0.0), {"dept": "hr", "level": 3})]))
        a.apply(O.OverwritePayload([1], {"dept": "ops"}))
        got = a.query(O.Retrieve([1]))
        assert got[1][1] == {"dept": "ops"}, got
        a.apply(O.OverwritePayload([1], {}))
        got2 = a.query(O.Retrieve([1]))
        assert got2[1][1] == {}, got2
    finally:
        a.close()


def test_lancedb_raw_sql_negation_flag():
    from revenant.adapters.lancedb_adapter import _to_lance_sql
    flt = F.Bool(must_not=(F.Match("dept", "hr"),))
    wrapped = _to_lance_sql(flt, raw_sql_negation=False)
    raw = _to_lance_sql(flt, raw_sql_negation=True)
    assert "COALESCE" in wrapped
    assert "COALESCE" not in raw and "NOT" in raw


def test_chroma_adapter_smoke_and_persistence():
    pytest.importorskip("chromadb")
    from revenant.adapters.chroma_adapter import ChromaAdapter
    a = ChromaAdapter()
    try:
        st = run_campaign(a, n_sequences=2, config="vecc_v2", seed0=0, n_ops=20,
                          dim=4, distance="Euclid", id_pool=30, do_shrink=False,
                          weight_overrides={"restart": 0.05})
        assert st.ops_executed > 0
        # Ensure zero exact logic bugs on clean smoke seeds (excluding DupID in delete if hit)
        non_dupid = [f for f in st.findings if "DuplicateIDError" not in f["violation"]["message"]]
        assert non_dupid == [], non_dupid
    finally:
        a.close()


def test_lancedb_adapter_smoke_and_persistence():
    pytest.importorskip("lancedb")
    from revenant.adapters.lancedb_adapter import LanceDBAdapter
    a = LanceDBAdapter()
    try:
        st = run_campaign(a, n_sequences=2, config="vecc_v2", seed0=0, n_ops=20,
                          dim=4, distance="Cosine", id_pool=30, do_shrink=False,
                          weight_overrides={"restart": 0.05})
        assert st.ops_executed > 0
        assert st.findings == [], st.findings
    finally:
        a.close()


def test_duckdb_vss_adapter_smoke_and_persistence():
    pytest.importorskip("duckdb")
    from revenant.adapters.duckdb_vss_adapter import DuckDBVSSAdapter
    a = DuckDBVSSAdapter()
    try:
        st = run_campaign(a, n_sequences=2, config="vecc_v2", seed0=0, n_ops=20,
                          dim=4, distance="Cosine", id_pool=30, do_shrink=False,
                          weight_overrides={"restart": 0.05})
        assert st.ops_executed > 0
        assert st.findings == [], st.findings
    finally:
        a.close()
