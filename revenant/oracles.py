"""Oracles: compare one observation from the system under test with the
reference model's answer.

Oracle classes (see paper, Table 1 / Section 4.3):
  EXACT   - approximation-independent; any mismatch is a violation.
  APPROX  - involves ANN ranking; mismatches are recorded as warnings only.

Each oracle names the documented contract(s) it checks (Q1..Q8, M1..M4).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import numpy as np

from . import filters as F
from . import ops as O

ORACLES = {
    "O1_phantom_point":    ("EXACT", "Q1,Q7", "A result contains a point that does not exist (deleted or never inserted)."),
    "O2_filter_soundness": ("EXACT", "Q4",    "A result contains a point that does not satisfy the filter."),
    "O3_completeness":     ("EXACT", "Q1,Q4", "A scroll/retrieve result is missing a point that exists and matches."),
    "O4_count":            ("EXACT", "Q1,Q4", "count() differs from the number of matching points."),
    "O5_exact_topk":       ("EXACT", "Q5",    "Exact-mode top-k differs from brute force (tie-aware)."),
    "O6_score_fidelity":   ("EXACT", "Q5,Q8", "A returned score differs from the true distance of that point."),
    "O7_payload_fidelity": ("EXACT", "Q1,Q3", "A returned payload differs from the point's current payload."),
    "O8_vector_fidelity":  ("EXACT", "Q1",    "A retrieved vector differs from the point's current vector."),
    "O9_ordering":         ("EXACT", "Q8",    "Search results are not sorted by score."),
    "E1_unexpected_error": ("EXACT", "-",     "A valid operation raised an error."),
    "MR3_equiv_filter":    ("EXACT", "Q4",    "Logically equivalent filters returned different answers."),
    "MR1_idempotence":     ("EXACT", "Q3",    "Repeating every write changed the final state."),
    "MR2_order":           ("EXACT", "Q2",    "Reordering commuting writes changed the final state."),
    "MR4_fresh_rebuild":   ("EXACT", "Q6,Q7", "A mutated collection differs from a fresh collection loaded with its own retrieved contents."),
    "MR5_index_transparency": ("EXACT", "Q6", "Adding payload indexes changed query answers."),
    "MR6_algebraic_laws":  ("EXACT", "Q4,Q6", "Filter algebra invariant violated (contradiction non-empty, TLP-V partition mismatch, or range non-monotonicity)."),
    "MR7_persistence_invariance": ("EXACT", "Q7", "Reopening a persistent collection/database changed exact query answers."),
    "O10_async_convergence": ("EXACT", "Q1,Q2", "After asynchronous writes reach quiescence, final state differs from the reference model."),
    "O11_async_monotonicity": ("EXACT", "Q1,Q7", "During asynchronous/concurrent execution, a query observed an impossible phantom ID or torn payload."),
    "A1_ann_recall":       ("APPROX", "Q8",   "ANN recall@k below threshold."),
    "A2_ann_short":        ("APPROX", "Q8",   "ANN search returned fewer than min(k, #matching) results."),
}

SCORE_ATOL, SCORE_RTOL, VEC_ATOL = 1e-3, 1e-4, 1e-4


@dataclass
class Violation:
    oracle: str
    step: int
    message: str
    details: Dict[str, Any] = field(default_factory=dict)

    @property
    def kind(self) -> str:
        return ORACLES[self.oracle][0]

    def to_json(self) -> dict:
        return {"oracle": self.oracle, "class": self.kind, "contracts": ORACLES[self.oracle][1],
                "step": self.step, "message": self.message, "details": _jsonable(self.details)}


def _jsonable(x):
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [_jsonable(v) for v in x]
    if isinstance(x, np.ndarray):
        return [float(v) for v in x]
    if isinstance(x, (np.floating,)):
        return float(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    return x


def norm_payload(p: dict) -> dict:
    return {k: (list(v) if isinstance(v, (list, tuple)) else v) for k, v in (p or {}).items()}


def close(a: float, b: float) -> bool:
    return abs(a - b) <= SCORE_ATOL + SCORE_RTOL * max(abs(a), abs(b))


def check(op: O.Op, step: int, ref, observed, recall_threshold: float = 0.5) -> List[Violation]:
    """Return EXACT violations and APPROX warnings for one query op."""
    out: List[Violation] = []
    live = ref.points
    flt = F.as_bool(op.flt) if getattr(op, "flt", None) is not None else None

    def matches(i):
        return flt is None or F.evaluate(flt, i, live[i][1])

    if isinstance(op, O.Search):
        q = ref._vec(op.vector)
        ids = [i for i, _, _ in observed]
        for i, s, p in observed:
            if i not in live:
                out.append(Violation("O1_phantom_point", step, f"search returned id {i}, which does not exist", {"id": i}))
                continue
            if not matches(i):
                out.append(Violation("O2_filter_soundness", step, f"search returned id {i}, which does not satisfy the filter",
                                     {"id": i, "payload": live[i][1]}))
            true = ref.score(live[i][0], q)
            if not close(s, true):
                out.append(Violation("O6_score_fidelity", step, f"id {i}: score {s:.6f} != true {true:.6f}", {"id": i}))
            if norm_payload(p) != norm_payload(live[i][1]):
                out.append(Violation("O7_payload_fidelity", step, f"id {i}: payload {p} != {live[i][1]}", {"id": i}))
        scores = [s for _, s, _ in observed]
        sign = 1 if ref.higher_is_better else -1
        if len(observed) > op.k:
            out.append(Violation("O9_ordering", step, f"search returned {len(observed)} > k={op.k} results"))
        if any(math.isnan(s) or math.isinf(s) for s in scores):
            out.append(Violation("O9_ordering", step, f"non-finite score in result: {scores}"))
        elif any(
            sign * (scores[j] - scores[j + 1]) < -(SCORE_ATOL + SCORE_RTOL * max(abs(scores[j]), abs(scores[j + 1])))
            for j in range(len(scores) - 1)
        ):
            out.append(Violation("O9_ordering", step, f"scores not sorted: {scores}"))
        if len(set(ids)) != len(ids):
            out.append(Violation("O9_ordering", step, f"duplicate ids in result: {ids}"))
        expected = ref.answer(op)
        if op.exact:
            if len(observed) != len(expected):
                out.append(Violation("O5_exact_topk", step, f"exact search returned {len(observed)} results, expected {len(expected)}",
                                     {"observed": ids, "expected": [i for i, _ in expected]}))
            else:
                es = sorted((s for _, s in expected), reverse=ref.higher_is_better)
                os_ = sorted(scores, reverse=ref.higher_is_better)
                if not all(close(a, b) for a, b in zip(es, os_)):
                    out.append(Violation("O5_exact_topk", step, "exact top-k differs from brute force",
                                         {"observed": [(i, s) for i, s, _ in observed], "expected": expected}))
        else:
            full = ref.search_scores(op.vector, op.flt)
            want = min(op.k, len(full))
            if len(observed) < want:
                out.append(Violation("A2_ann_short", step, f"ANN returned {len(observed)} < {want}"))
            if want:
                kth = full[want - 1][1]
                good = sum(1 for _, s, _ in observed if (s >= kth - SCORE_ATOL if ref.higher_is_better else s <= kth + SCORE_ATOL))
                rec = good / want
                if rec < recall_threshold:
                    out.append(Violation("A1_ann_recall", step, f"recall@{op.k} = {rec:.2f}", {"recall": rec}))
        return out

    if isinstance(op, O.Count):
        exp = ref.answer(op)
        if observed != exp:
            out.append(Violation("O4_count", step, f"count = {observed}, expected {exp}"))
        return out

    if isinstance(op, O.Scroll):
        exp = ref.answer(op)
        for i, p in observed.items():
            if i not in live:
                out.append(Violation("O1_phantom_point", step, f"scroll returned id {i}, which does not exist", {"id": i}))
            elif not matches(i):
                out.append(Violation("O2_filter_soundness", step, f"scroll returned id {i}, which does not satisfy the filter",
                                     {"id": i, "payload": live[i][1]}))
            elif norm_payload(p) != norm_payload(live[i][1]):
                out.append(Violation("O7_payload_fidelity", step, f"id {i}: payload {p} != {live[i][1]}", {"id": i}))
        missing = sorted(set(exp) - set(observed))
        if missing:
            out.append(Violation("O3_completeness", step, f"scroll is missing matching ids {missing}", {"missing": missing}))
        return out

    if isinstance(op, O.Retrieve):
        exp = ref.answer(op)
        for i, (v, p) in observed.items():
            if i not in live:
                out.append(Violation("O1_phantom_point", step, f"retrieve returned id {i}, which does not exist", {"id": i}))
                continue
            if v is not None and (len(v) != len(live[i][0]) or not np.allclose(v, live[i][0], atol=VEC_ATOL)):
                out.append(Violation("O8_vector_fidelity", step, f"id {i}: vector differs", {"id": i}))
            if norm_payload(p) != norm_payload(live[i][1]):
                out.append(Violation("O7_payload_fidelity", step, f"id {i}: payload {p} != {live[i][1]}", {"id": i}))
        missing = sorted(set(exp) - set(observed))
        if missing:
            out.append(Violation("O3_completeness", step, f"retrieve is missing existing ids {missing}", {"missing": missing}))
        return out
    raise TypeError(op)


def same_answer(op: O.Op, a, b, higher_is_better: bool) -> bool:
    """System-vs-system comparison used by the metamorphic relations."""
    if isinstance(op, O.Count):
        return a == b
    if isinstance(op, O.Scroll):
        return set(a) == set(b) and all(norm_payload(a[i]) == norm_payload(b[i]) for i in a)
    if isinstance(op, O.Retrieve):
        def _vec_eq(va, vb):
            if va is None and vb is None:
                return True
            if va is None or vb is None:
                return False
            return len(va) == len(vb) and np.allclose(va, vb, atol=VEC_ATOL)
        return set(a) == set(b) and all(_vec_eq(a[i][0], b[i][0]) and
                                        norm_payload(a[i][1]) == norm_payload(b[i][1]) for i in a)
    if isinstance(op, O.Search):
        if len(a) != len(b):
            return False
        sa = sorted((s for _, s, _ in a), reverse=higher_is_better)
        sb = sorted((s for _, s, _ in b), reverse=higher_is_better)
        return all(close(x, y) for x, y in zip(sa, sb))
    raise TypeError(op)
