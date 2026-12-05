"""Run an operation sequence on a system under test in lock-step with the
reference model, checking oracles after every query."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from . import ops as O
from .oracles import Violation, check, same_answer
from .reference import ReferenceModel


@dataclass
class RunResult:
    violations: List[Violation] = field(default_factory=list)   # EXACT only
    warnings: List[Violation] = field(default_factory=list)     # APPROX
    executed: int = 0
    skipped: int = 0
    kinds: Dict[str, int] = field(default_factory=dict)
    transitions: set = field(default_factory=set)   # (last write kind, query kind)
    observations: Dict[int, object] = field(default_factory=dict)

    @property
    def first(self) -> Optional[Violation]:
        return self.violations[0] if self.violations else None


def run_sequence(system, ops: Sequence[O.Op], dim: int, distance: str,
                 oracle_mode: str = "full", stop_at_first: bool = True,
                 recall_threshold: float = 0.5, keep_observations: bool = False) -> RunResult:
    """oracle_mode:
         "full"  - all oracles (VecContract)
         "crash" - only E1_unexpected_error (baseline: crash/exception oracle)
    """
    ref = ReferenceModel(dim, distance)
    system.reset(dim, distance)
    res = RunResult()
    groups: Dict[int, tuple] = {}
    last_write = "none"
    for step, op in enumerate(ops):
        if not ref.precondition(op):
            res.skipped += 1
            continue
        res.executed += 1
        res.kinds[op.kind] = res.kinds.get(op.kind, 0) + 1
        try:
            if op.is_write:
                system.apply(op)
            else:
                obs = system.query(op)
        except Exception as e:  # noqa: BLE001 - any error on a valid op is a finding
            res.violations.append(Violation("E1_unexpected_error", step, f"{type(e).__name__}: {e}"[:500], {"op": op.kind}))
            if stop_at_first:
                break
            if op.is_write:
                ref.apply(op)
            continue
        if op.is_write:
            ref.apply(op)
            last_write = op.kind
            continue
        res.transitions.add((last_write, op.kind))
        if keep_observations:
            res.observations[step] = obs
        if oracle_mode == "crash":
            continue
        check_op = op
        if isinstance(op, O.Search) and op.exact and not getattr(system, "supports_exact_search", True):
            check_op = O.Search(op.vector, op.flt, op.k, exact=False, equiv_of=op.equiv_of, rule=op.rule)
        for v in check(check_op, step, ref, obs, recall_threshold):
            (res.violations if v.kind == "EXACT" else res.warnings).append(v)
        g = getattr(op, "equiv_of", None)
        if isinstance(op, O.Search) and (not op.exact or not getattr(system, "supports_exact_search", True)):
            g = None   # ANN answers may legitimately differ between equivalent filters
        if g is not None:
            if g in groups and groups[g][0].kind == op.kind:
                first_op, first_obs = groups[g]
                if not same_answer(op, first_obs, obs, ref.higher_is_better):
                    res.violations.append(Violation("MR3_equiv_filter", step,
                                                    f"rule {op.rule!r}: answer differs from the original filter", {"rule": op.rule}))
            else:
                groups[g] = (op, obs)
        if stop_at_first and res.violations:
            break
    return res
