"""Command line:

    python -m veccontract --target http://localhost:6333 --sequences 500 --ops 60 --out results/qdrant_run1
    python -m veccontract --target :memory: --sequences 50            # qdrant-client local mode
    python -m veccontract --target fake --faults F01_resurrect_after_rebuild --sequences 100
"""
import argparse
import json

from .adapters.faulty import FAULTS, FaultySystem
from .adapters.qdrant_adapter import STRESS_PROFILE, QdrantAdapter
from .campaign import CONFIGS, run_campaign


def main(argv=None):
    ap = argparse.ArgumentParser(prog="veccontract")
    ap.add_argument("--target", default=":memory:", help="Qdrant URL, ':memory:' for local mode, or 'fake'")
    ap.add_argument("--faults", nargs="*", default=[], help=f"seeded faults for --target fake: {sorted(FAULTS)}")
    ap.add_argument("--config", default="vecc", choices=sorted(CONFIGS))
    ap.add_argument("--sequences", type=int, default=100)
    ap.add_argument("--ops", type=int, default=40)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--dim", type=int, default=8)
    ap.add_argument("--distance", default="Dot", choices=["Dot", "Cosine", "Euclid"])
    ap.add_argument("--id-pool", type=int, default=60)
    ap.add_argument("--init-points", type=int, nargs=2, default=None, metavar=("MIN", "MAX"),
                    help="size of the initial batch; default 15 30 (fake/local) or 150 250 (server, so vacuum can trigger)")
    ap.add_argument("--no-shrink", action="store_true")
    ap.add_argument("--no-profile", action="store_true", help="do not lower optimiser thresholds on a real server")
    ap.add_argument("--null-semantics", default="declared", choices=["declared", "auto", "delete", "store"],
                    help="how the reference model treats set_payload(key=null): the target's declared behaviour "
                         "(server: delete key; local mode: store null), probe the target, or force one")
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    server = a.target.startswith("http")
    init = tuple(a.init_points) if a.init_points else ((150, 250) if server else (15, 30))
    if server and a.id_pool == 60:
        a.id_pool = 400
    if a.target == "fake":
        system = FaultySystem(a.faults)
    else:
        system = QdrantAdapter(a.target, profile=None if a.no_profile else STRESS_PROFILE)
    st = run_campaign(system, a.sequences, a.config, a.seed, a.ops, a.dim, a.distance, a.id_pool,
                      do_shrink=not a.no_shrink, out_dir=a.out, server_url=a.target, log_every=max(1, a.sequences // 10), init_points=init,
                      null_semantics=a.null_semantics)
    print(json.dumps(st.to_json(), indent=1))
    for x in st.findings[:10]:
        print(x["violation"]["oracle"], "seed", x["seed"], "-", x["violation"]["message"][:160])
    system.close()


if __name__ == "__main__":
    main()
