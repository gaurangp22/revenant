"""A simulated vector database with *seeded* faults.

Purpose: measure whether each oracle can detect realistic classes of
silent logic bugs (fault injection / mutation analysis), independently of
whether the real engine currently has bugs. Each fault mirrors a failure
mode named in the proposal or the VDBMS bug studies: resurrected deletes,
stale payload indexes, wrong boolean semantics, boundary errors, stale
vectors after update, pagination loss, and so on.

With faults=() the system is exactly the reference model, which gives a
zero-false-positive sanity check of the harness itself.
"""
from __future__ import annotations

import copy
from typing import Dict, Iterable, Tuple

import numpy as np

from .. import filters as F
from .. import ops as O
from ..reference import ReferenceModel

FAULTS = {
    "F01_resurrect_after_rebuild": "Points deleted since the last rebuild reappear after an index rebuild / payload-index creation (tombstone lost).",
    "F02_stale_payload_index": "After a payload index is created on key k, filters on k use the payload value captured at index-creation time.",
    "F03_must_not_nested_should": "must_not[should[A,B,...]] is evaluated as must_not[A] (only the first disjunct is negated).",
    "F04_is_empty_ignores_empty_list": "IsEmpty(k) does not match k = [].",
    "F05_range_gte_as_gt": "Range(gte=x) excludes the boundary value x.",
    "F06_delete_filter_skips_updated": "delete-by-filter skips points whose payload was changed by set_payload after insertion.",
    "F07_count_includes_tombstones": "count() without a filter also counts points deleted since the last rebuild.",
    "F08_overwrite_merges": "overwrite_payload merges keys instead of replacing the payload.",
    "F09_upsert_keeps_old_payload": "Re-upserting an existing id updates the vector but keeps the old payload.",
    "F10_exact_search_skips_kth": "Exact search with k >= 3 returns the (k+1)-th neighbour instead of the k-th.",
    "F11_stale_vector_until_rebuild": "update_vectors is visible to retrieve() but search keeps using the old vector until a rebuild.",
    "F12_match_any_first_element": "MatchAny on an array field only inspects the first array element.",
    "F13_set_payload_filter_ignores_must_not": "set_payload with a filter selector ignores the filter's must_not clauses.",
    "F14_scroll_drops_page_boundary": "Filtered scroll silently drops the 11th result when more than 10 points match.",
}


def _eval(cond, pid, payload, faults, stale: Dict[str, Dict[int, object]], ignore_must_not=False) -> bool:
    """Evaluator with fault hooks; mirrors filters.evaluate otherwise."""
    def P(key):
        # payload as seen through a (possibly stale) payload index
        if "F02_stale_payload_index" in faults and key in stale and pid in stale[key]:
            v = stale[key][pid]
            d = dict(payload)
            if v is _MISSING:
                d.pop(key, None)
            else:
                d[key] = v
            return d
        return payload

    if isinstance(cond, F.Bool):
        if cond.must and not all(_eval(c, pid, payload, faults, stale, ignore_must_not) for c in cond.must):
            return False
        if cond.should and not any(_eval(c, pid, payload, faults, stale, ignore_must_not) for c in cond.should):
            return False
        if cond.must_not and not ignore_must_not:
            for c in cond.must_not:
                if "F03_must_not_nested_should" in faults and isinstance(c, F.Bool) and c.should and not c.must and not c.must_not:
                    c = c.should[0]
                if _eval(c, pid, payload, faults, stale, ignore_must_not):
                    return False
        return True
    if isinstance(cond, F.IsEmpty) and "F04_is_empty_ignores_empty_list" in faults:
        p = P(cond.key)
        return cond.key not in p or p[cond.key] is None
    if isinstance(cond, F.Range) and "F05_range_gte_as_gt" in faults and cond.gte is not None:
        cond = F.Range(cond.key, gt=cond.gte if cond.gt is None else max(cond.gt, cond.gte), lt=cond.lt, lte=cond.lte)
    if isinstance(cond, F.MatchAny) and "F12_match_any_first_element" in faults:
        p = P(cond.key)
        v = p.get(cond.key, None)
        if isinstance(v, list):
            p = dict(p)
            p[cond.key] = v[:1]
        return F.evaluate(cond, pid, p)
    key = getattr(cond, "key", None)
    return F.evaluate(cond, pid, P(key) if key else payload)


class _Missing:
    pass


_MISSING = _Missing()


class FaultySystem:
    name = "faulty-sim"

    def __init__(self, faults: Iterable[str] = ()):
        self.faults = frozenset(faults)
        unknown = self.faults - set(FAULTS)
        assert not unknown, unknown

    def reset(self, dim: int, distance: str) -> None:
        self.m = ReferenceModel(dim, distance)
        self.tomb: Dict[int, Tuple[np.ndarray, dict]] = {}
        self.stale: Dict[str, Dict[int, object]] = {}
        self.updated_payload: set = set()
        self.search_vec: Dict[int, np.ndarray] = {}   # F11: vector used by search

    def close(self):
        pass

    # ------------------------------------------------------------------
    def _match(self, flt, ignore_must_not=False):
        if flt is None:
            return sorted(self.m.points)
        return sorted(i for i, (_, p) in self.m.points.items()
                      if _eval(F.as_bool(flt), i, p, self.faults, self.stale, ignore_must_not))

    def _rebuild_event(self):
        if "F01_resurrect_after_rebuild" in self.faults:
            for i, pt in self.tomb.items():
                if i not in self.m.points:
                    self.m.points[i] = pt
        self.tomb = {}
        self.search_vec = {}

    def apply(self, op: O.Op) -> None:
        m, fz = self.m, self.faults
        if isinstance(op, O.Upsert):
            for i, v, p in op.points:
                if "F09_upsert_keeps_old_payload" in fz and i in m.points:
                    m.points[i] = (m._vec(v), m.points[i][1])
                else:
                    m.points[i] = (m._vec(v), O.thaw(p))
                self.tomb.pop(i, None)
                self.search_vec.pop(i, None)
                self.updated_payload.discard(i)
        elif isinstance(op, O.UpdateVector):
            if "F11_stale_vector_until_rebuild" in fz and op.pid not in self.search_vec:
                self.search_vec[op.pid] = m.points[op.pid][0]
            m.apply(op)
        elif isinstance(op, O.SetPayload):
            m.apply(op)
            self.updated_payload |= set(op.pids)
        elif isinstance(op, O.SetPayloadByFilter):
            ids = self._match(op.flt, ignore_must_not="F13_set_payload_filter_ignores_must_not" in fz)
            for i in ids:
                m.points[i][1].update(O.thaw(op.payload))
            self.updated_payload |= set(ids)
        elif isinstance(op, O.OverwritePayload):
            if "F08_overwrite_merges" in fz:
                for i in op.pids:
                    m.points[i][1].update(O.thaw(op.payload))
            else:
                m.apply(op)
        elif isinstance(op, (O.Delete,)):
            for i in op.pids:
                if i in m.points:
                    self.tomb[i] = m.points.pop(i)
        elif isinstance(op, O.DeleteByFilter):
            for i in self._match(op.flt):
                if "F06_delete_filter_skips_updated" in fz and i in self.updated_payload:
                    continue
                self.tomb[i] = m.points.pop(i)
        elif isinstance(op, O.DeletePayload):
            m.apply(op)
        elif isinstance(op, O.CreateIndex):
            if "F02_stale_payload_index" in fz:
                self.stale[op.key] = {i: copy.deepcopy(p.get(op.key, _MISSING)) for i, (_, p) in m.points.items()}
            m.apply(op)
            self._rebuild_event()
        elif isinstance(op, O.Rebuild):
            self._rebuild_event()
        elif isinstance(op, O.Restart):
            pass    # the simulator has no durability faults
        else:
            raise TypeError(op)

    def query(self, op: O.Op):
        m, fz = self.m, self.faults
        if isinstance(op, O.Search):
            q = m._vec(op.vector)
            sc = []
            for i in self._match(op.flt):
                v = self.search_vec.get(i, m.points[i][0])
                sc.append((i, m.score(v, q)))
            sign = -1.0 if m.higher_is_better else 1.0
            sc.sort(key=lambda t: (sign * t[1], t[0]))
            if op.exact and "F10_exact_search_skips_kth" in fz and op.k >= 3 and len(sc) > op.k:
                sc = sc[: op.k - 1] + [sc[op.k]]
            else:
                sc = sc[: op.k]
            return [(i, s, copy.deepcopy(m.points[i][1])) for i, s in sc]
        if isinstance(op, O.Count):
            n = len(self._match(op.flt))
            if op.flt is None and "F07_count_includes_tombstones" in fz:
                n += len(self.tomb)
            return n
        if isinstance(op, O.Scroll):
            ids = self._match(op.flt)
            if op.flt is not None and "F14_scroll_drops_page_boundary" in fz and len(ids) > 10:
                ids = ids[:10] + ids[11:]
            return {i: copy.deepcopy(m.points[i][1]) for i in ids}
        if isinstance(op, O.Retrieve):
            return {i: (m.points[i][0].copy(), copy.deepcopy(m.points[i][1])) for i in op.pids if i in m.points}
        raise TypeError(op)
