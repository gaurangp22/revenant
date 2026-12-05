"""Deep cross-vendor stateful testing campaigns on three additional production VDBMSs:
ChromaDB (1.5.9), LanceDB (0.42.1), and DuckDB-VSS (2.0.1).

Runs VecContract v2 (exact oracles O1-O9, E1 + MR1-MR7 including algebraic filter
laws and persistence invariance) across all three distance metrics (Dot, Cosine,
Euclid) with restarts/reopens and index/compaction lifecycles enabled.
"""
from __future__ import annotations

import json
import os
import time
import warnings

from veccontract.adapters.chroma_adapter import ChromaAdapter
from veccontract.adapters.duckdb_vss_adapter import DuckDBVSSAdapter
from veccontract.adapters.lancedb_adapter import LanceDBAdapter
from veccontract.campaign import run_campaign

warnings.filterwarnings("ignore")


def main():
    engines = [
        ("chromadb", ChromaAdapter, 25, 45),
        ("lancedb", LanceDBAdapter, 20, 40),
        ("duckdb_vss", DuckDBVSSAdapter, 25, 45),
    ]
    results = {}
    t_all = time.time()
    out = "results/journal/multivdbms_campaigns.json"
    os.makedirs(os.path.dirname(out), exist_ok=True)

    for ename, cls, n_seq, n_ops in engines:
        results[ename] = {}
        for dist in ("Dot", "Cosine", "Euclid"):
            a = cls()
            try:
                st = run_campaign(
                    a, n_sequences=n_seq, config="vecc_v2", seed0=300, n_ops=n_ops,
                    dim=8, distance=dist, id_pool=60, do_shrink=False,
                    weight_overrides={"restart": 0.04},
                )
                d = st.to_json()
                d["findings_summary"] = [
                    {
                        "seed": f["seed"],
                        "oracle": f["violation"]["oracle"],
                        "message": f["violation"]["message"],
                        "details": f["violation"].get("details", {}),
                    }
                    for f in st.findings
                ]
                results[ename][dist] = d
                print(
                    f"[{ename:10s} | {dist:6s}] seqs={st.sequences} ops={st.ops_executed} "
                    f"findings={len(st.findings)} warnings={st.warnings} sec={st.seconds:.1f}s",
                    flush=True,
                )
                for f in d["findings_summary"][:5]:
                    print(f"   -> seed={f['seed']} {f['oracle']}: {f['message'][:180]}", flush=True)
                with open(out, "w") as fp:
                    json.dump(results, fp, indent=2)
            finally:
                a.close()

    results["total_seconds"] = round(time.time() - t_all, 2)
    with open(out, "w") as f:
        json.dump(results, f, indent=2)
    print(f"Saved {out} in {results['total_seconds']}s", flush=True)


if __name__ == "__main__":
    main()
