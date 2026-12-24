"""Collect paired runs of the in-memory simulator only."""
import json
import platform
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
from pathlib import Path

from revenant.adapters.faulty import FAULTS, FaultySystem
from revenant.campaign import CONFIGS, run_campaign

ARMS = ("vecc_v2", "mr_only", "random_full", "stateful_crash", "random_crash",
        "stateful_query", "without_mr6")
STARTS = (0, 1000, 2000)


def collect(task):
    fault, arm, start, metric = task
    control = fault is None
    restart = {"restart": 0.06} if fault and fault.startswith("F17_") else None
    st = run_campaign(
        FaultySystem([] if control else [fault]),
        n_sequences=200 if control else 80,
        config=arm,
        seed0=start,
        n_ops=60 if control else 40,
        distance=metric,
        do_shrink=arm == "vecc_v2" and not control,
        stop_after_first=not control,
        weight_overrides=restart,
    )
    first = st.findings[0] if st.findings else {}
    return dict(
        fault=fault,
        config=arm,
        start=start,
        distance=metric,
        sequences=st.sequences,
        executed=st.ops_executed,
        seconds=st.seconds,
        timing=st.meta["timing_breakdown"],
        warnings=st.warnings,
        findings=len(st.findings),
        first={k: v for k, v in first.items() if k != "repro"},
    )


if __name__ == "__main__":
    import sys
    dest = Path(sys.argv[1] if len(sys.argv) > 1 else "results/rerun")
    dest.mkdir(parents=True, exist_ok=True)
    tasks = [
        (f, c, s, "Cosine" if f.startswith("F19_") else "Dot")
        for f in sorted(FAULTS) for c in ARMS for s in STARTS
    ]
    tasks.extend((None, "vecc_v2", 0, d) for d in ("Dot", "Cosine", "Euclid"))
    meta = dict(
        python=platform.python_version(),
        platform=platform.platform(),
        versions={p: version(p) for p in ("numpy", "scipy", "qdrant-client", "matplotlib")},
        configs={c: CONFIGS[c] for c in ARMS},
        starts=STARTS,
    )
    with (dest / "runs.jsonl").open("x", encoding="utf8") as out, ProcessPoolExecutor(4) as pool:
        (dest / "environment.json").write_text(json.dumps(meta, indent=2))
        for row in pool.map(collect, tasks):
            print(json.dumps(row), file=out, flush=True)
