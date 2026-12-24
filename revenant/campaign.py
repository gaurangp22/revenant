"""Testing campaigns: generate -> run -> (shrink) -> record."""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from . import ops as O
from . import reference as R
from .executor import run_sequence
from .generator import DEFAULT_WEIGHTS, RandomGenerator, StatefulGenerator
from .metamorphic import check_relations
from .oracles import ORACLES
from .shrink import any_of, make_predicate, repro_script, shrink

# Configurations compared in the evaluation (paper RQ1/RQ3):
CONFIGS = {
    "vecc":           dict(gen="stateful", oracle="full",  mr=True,
                           relations=("MR1_idempotence", "MR2_order", "MR4_fresh_rebuild", "MR5_index_transparency")),
    "vecc_v2":        dict(gen="stateful", oracle="full",  mr=True,
                           relations=("MR1_idempotence", "MR2_order", "MR4_fresh_rebuild", "MR5_index_transparency",
                                      "MR6_algebraic_laws", "MR7_persistence_invariance")),
    "stateful_query": dict(gen="stateful", oracle="full",  mr=False, relations=()),
    "without_mr6":    dict(gen="stateful", oracle="crash", mr=True,
                           relations=("MR1_idempotence", "MR2_order", "MR4_fresh_rebuild", "MR5_index_transparency")),
    "stateful_crash": dict(gen="stateful", oracle="crash", mr=False, relations=()),
    "random_full":    dict(gen="random",   oracle="full",  mr=False, relations=()),
    "random_crash":   dict(gen="random",   oracle="crash", mr=False, relations=()),
    "mr_only":        dict(gen="stateful", oracle="crash", mr=True,
                           relations=("MR1_idempotence", "MR2_order", "MR4_fresh_rebuild", "MR5_index_transparency",
                                      "MR6_algebraic_laws")),
}


@dataclass
class CampaignStats:
    sequences: int = 0
    ops_generated: int = 0
    ops_executed: int = 0
    ops_skipped: int = 0
    kinds: Dict[str, int] = field(default_factory=dict)
    transitions: set = field(default_factory=set)
    warnings: Dict[str, int] = field(default_factory=dict)
    findings: List[dict] = field(default_factory=list)
    seconds: float = 0.0
    meta: Dict[str, object] = field(default_factory=dict)

    def to_json(self):
        return {"sequences": self.sequences, "ops_generated": self.ops_generated, "ops_executed": self.ops_executed,
                "ops_skipped": self.ops_skipped,
                # valid = not skipped by a failed precondition; ops never reached because a
                # sequence stopped at its first violation are excluded
                "valid_op_rate": self.ops_executed / max(1, self.ops_executed + self.ops_skipped),
                "kinds": self.kinds, "transition_coverage": len(self.transitions), "warnings": self.warnings,
                "n_findings": len(self.findings), "seconds": round(self.seconds, 2), **self.meta}


def run_campaign(system, n_sequences: int, config: str = "vecc", seed0: int = 0, n_ops: int = 40, dim: int = 8,
                 distance: str = "Dot", id_pool: int = 60, do_shrink: bool = True, stop_after_first: bool = False,
                 out_dir: Optional[str] = None, server_url: str = "http://localhost:6333", log_every: int = 0,
                 init_points=(15, 30), null_semantics: str = "declared", disable_ops=(),
                 weight_overrides: Optional[Dict[str, float]] = None) -> CampaignStats:
    """null_semantics: "declared" (the adapter's `semantics`), "auto" (probe the target),
    "delete" or "store" (forced). The value used and the observed one go into summary.json.
    disable_ops: operation kinds the generator must not produce (for ablations)."""
    observed = system.probe_null_semantics() if hasattr(system, "probe_null_semantics") else None
    if null_semantics == "declared":
        modelled = bool(getattr(system, "semantics", {}).get("set_payload_null_deletes", False))
    elif null_semantics == "auto":
        modelled = bool(observed)
    elif null_semantics in ("delete", "store"):
        modelled = null_semantics == "delete"
    else:
        raise ValueError(null_semantics)
    prev = R.configure(set_payload_null_deletes=modelled)
    try:
        st = _run_campaign(system, n_sequences, config, seed0, n_ops, dim, distance, id_pool, do_shrink,
                           stop_after_first, out_dir, server_url, log_every, init_points,
                           meta={"null_semantics": {"mode": null_semantics, "modelled_deletes": modelled,
                                                    "observed_deletes": observed},
                                 "disabled_ops": sorted(disable_ops), "weight_overrides": weight_overrides or {}},
                           weights={k: (0.0 if k in disable_ops else (weight_overrides or {}).get(k, w))
                                    for k, w in DEFAULT_WEIGHTS.items()})
    finally:
        R.configure(**prev)
    return st


def _run_campaign(system, n_sequences, config, seed0, n_ops, dim, distance, id_pool, do_shrink,
                  stop_after_first, out_dir, server_url, log_every, init_points, meta, weights=None) -> CampaignStats:
    cfg = CONFIGS[config]
    Gen = StatefulGenerator if cfg["gen"] == "stateful" else RandomGenerator
    st = CampaignStats(meta=meta)
    # a server's background work makes some failures intermittent: let the shrinker retry once
    shrink_attempts = 2 if str(server_url).startswith("http") else 1
    t0 = time.time()
    t_gen = t_exec = t_mr = t_shrink = 0.0
    rels = cfg.get("relations", ("MR1_idempotence", "MR2_order", "MR4_fresh_rebuild", "MR5_index_transparency"))
    schema_mode = ("scalar" if not getattr(system, "supports_arrays", True)
                   else ("columnar" if not getattr(system, "supports_null", True) else "full"))
    for s in range(seed0, seed0 + n_sequences):
        tg0 = time.time()
        ops = Gen(s, dim=dim, distance=distance, n_ops=n_ops, id_pool=id_pool, init_points=init_points,
                  weights=weights, schema_mode=schema_mode).generate()
        t_gen += time.time() - tg0
        te0 = time.time()
        r = run_sequence(system, ops, dim, distance, oracle_mode=cfg["oracle"])
        t_exec += time.time() - te0
        st.sequences += 1
        st.ops_generated += len(ops)
        st.ops_executed += r.executed
        st.ops_skipped += r.skipped
        for k, v in r.kinds.items():
            st.kinds[k] = st.kinds.get(k, 0) + v
        st.transitions |= r.transitions
        for w in r.warnings:
            st.warnings[w.oracle] = st.warnings.get(w.oracle, 0) + 1
        viol = r.first
        if viol is None and cfg["mr"]:
            tm0 = time.time()
            mv = check_relations(system, ops, dim, distance, seed=s, id_pool=id_pool, relations=rels)
            t_mr += time.time() - tm0
            viol = mv[0] if mv else None
            if viol is not None:
                viol.details["sequence_level"] = True
        if viol is not None:
            finding = {"seed": s, "config": config, "violation": viol.to_json(), "original_len": len(ops)}
            ts0 = time.time()
            if do_shrink and not viol.details.get("sequence_level"):
                pred = make_predicate(system, dim, distance, viol.oracle, attempts=shrink_attempts)
                prefix = ops[: viol.step + 1]
                # On a real server, failures can depend on background optimizer timing.
                # Record reproducibility over 3 replays before attempting delta debugging.
                reps = sum(1 for _ in range(3) if pred(prefix))
                finding["reproduced_of_3"] = reps
                finding["flaky"] = reps < 3
                small = prefix
                if reps:
                    try:
                        small = shrink(prefix, pred)
                    except AssertionError:
                        small = prefix
                again = run_sequence(system, small, dim, distance, stop_at_first=False)
                msg = next((v.message for v in again.violations if v.oracle == viol.oracle), viol.message)
                finding["minimised_len"] = len(small)
                finding["minimised"] = [O.to_json(o) for o in small]
                finding["minimised_message"] = msg
                finding["repro"] = repro_script(small, dim, distance, server_url,
                                                header=f"Oracle {viol.oracle} ({ORACLES[viol.oracle][2]})\n"
                                                       f"Observed on the minimised sequence: {msg}")
            elif do_shrink and viol.details.get("sequence_level"):
                name = viol.oracle
                pred1 = lambda cand: any(v.oracle == name for v in
                                         check_relations(system, cand, dim, distance, seed=s, id_pool=id_pool, relations=(name,)))
                writes = [o for o in ops if o.is_write]
                reps = sum(1 for _ in range(3) if pred1(writes))
                finding["reproduced_of_3"] = reps
                finding["flaky"] = reps < 3
                small = writes
                if reps:
                    try:
                        small = shrink(writes, any_of(pred1, shrink_attempts))
                    except AssertionError:
                        small = writes
                finding["minimised_len"] = len(small)
                finding["minimised"] = [O.to_json(o) for o in small]
                finding["repro"] = repro_script(small, dim, distance, server_url,
                                                header=f"Relation {name}: run these writes, then compare the probe queries "
                                                       f"with the variant history described in metamorphic.py")
            t_shrink += time.time() - ts0
            st.findings.append(finding)
            if stop_after_first:
                break
        if log_every and st.sequences % log_every == 0:
            print(f"[{config}] {st.sequences}/{n_sequences} sequences, {len(st.findings)} findings", flush=True)
    st.seconds = time.time() - t0
    st.meta["timing_breakdown"] = {
        "gen_sec": round(t_gen, 3),
        "exec_sec": round(t_exec, 3),
        "mr_sec": round(t_mr, 3),
        "shrink_sec": round(t_shrink, 3),
    }
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "summary.json"), "w") as f:
            json.dump(st.to_json(), f, indent=1)
        with open(os.path.join(out_dir, "findings.jsonl"), "w") as f:
            for x in st.findings:
                f.write(json.dumps(x) + "\n")
        for j, x in enumerate(st.findings):
            if "repro" in x:
                with open(os.path.join(out_dir, f"repro_{j:03d}_{x['violation']['oracle']}.py"), "w") as f:
                    f.write(x["repro"])
    return st
