"""Brute-force reference model.

A dictionary id -> (vector, payload) plus an exhaustive k-NN search. It is
slow and obviously correct, which is the point: it is the oracle for every
approximation-independent property.

Score conventions follow Qdrant: Dot and Cosine return similarity (higher is
better); Euclid returns distance (lower is better). For Cosine, vectors are
normalised on write, as Qdrant does.
"""
from __future__ import annotations

import copy
import os
from typing import Dict, List, Optional, Tuple

import numpy as np

from . import filters as F
from . import ops as O


# Semantics the model follows where the vendor documentation is silent and
# implementations disagree. Set per target by the campaign from the adapter's
# declared `semantics` (or the --null-semantics CLI flag).
#
#   set_payload_null_deletes: the Qdrant server (observed on 1.12.6, 1.13.0 and
#   1.19.1) removes a key when set_payload sets it to null, while upsert and
#   overwrite_payload store null, and qdrant-client local mode stores null in all
#   three. The documentation does not say which is intended.
SEMANTICS = {"set_payload_null_deletes": os.environ.get("VC_SETPAYLOAD_NULL_DELETES") == "1"}


def configure(**kw) -> dict:
    """Update SEMANTICS; returns the previous values so callers can restore them."""
    prev = dict(SEMANTICS)
    for k, v in kw.items():
        if k not in SEMANTICS:
            raise KeyError(k)
        SEMANTICS[k] = bool(v)
    return prev


def _merge(payload: dict, update: dict) -> None:
    for k, v in update.items():
        if v is None and SEMANTICS["set_payload_null_deletes"]:
            payload.pop(k, None)
        else:
            payload[k] = v


class ReferenceModel:
    def __init__(self, dim: int, distance: str = "Dot"):
        assert distance in ("Dot", "Cosine", "Euclid")
        self.dim = dim
        self.distance = distance
        self.points: Dict[int, Tuple[np.ndarray, dict]] = {}
        self.indexes: Dict[str, str] = {}

    # ------------------------------------------------------------ helpers
    def clone(self) -> "ReferenceModel":
        return copy.deepcopy(self)

    def _vec(self, v) -> np.ndarray:
        a = np.asarray(v, dtype=np.float64)
        if self.distance == "Cosine":
            n = np.linalg.norm(a)
            a = a / n if n > 0 else a
        return a

    def score(self, a: np.ndarray, q: np.ndarray) -> float:
        if self.distance == "Euclid":
            return float(np.linalg.norm(a - q))
        return float(a @ q)

    @property
    def higher_is_better(self) -> bool:
        return self.distance != "Euclid"

    def matching(self, flt) -> List[int]:
        if flt is None:
            return sorted(self.points)
        return sorted(i for i, (_, p) in self.points.items() if F.evaluate(flt, i, p))

    # ----------------------------------------------------- preconditions
    def precondition(self, op: O.Op) -> bool:
        """Is `op` valid in the current state? Invalid ops are skipped in
        both the system under test and the model (QuickCheck-style)."""
        if isinstance(op, (O.UpdateVector,)):
            return op.pid in self.points
        if isinstance(op, (O.SetPayload, O.OverwritePayload, O.DeletePayload)):
            return len(op.pids) > 0 and all(i in self.points for i in op.pids)
        if isinstance(op, O.Retrieve):
            return len(op.pids) > 0
        return True

    # ------------------------------------------------------------- writes
    def apply(self, op: O.Op) -> None:
        if isinstance(op, O.Upsert):
            for i, v, p in op.points:
                self.points[i] = (self._vec(v), O.thaw(p))
        elif isinstance(op, O.UpdateVector):
            _, p = self.points[op.pid]
            self.points[op.pid] = (self._vec(op.vector), p)
        elif isinstance(op, O.SetPayload):
            for i in op.pids:
                _merge(self.points[i][1], O.thaw(op.payload))
        elif isinstance(op, O.SetPayloadByFilter):
            for i in self.matching(op.flt):
                _merge(self.points[i][1], O.thaw(op.payload))
        elif isinstance(op, O.OverwritePayload):
            for i in op.pids:
                v, _ = self.points[i]
                self.points[i] = (v, O.thaw(op.payload))
        elif isinstance(op, O.DeletePayload):
            for i in op.pids:
                for k in op.keys:
                    self.points[i][1].pop(k, None)
        elif isinstance(op, O.Delete):
            for i in op.pids:
                self.points.pop(i, None)
        elif isinstance(op, O.DeleteByFilter):
            for i in self.matching(op.flt):
                del self.points[i]
        elif isinstance(op, O.CreateIndex):
            self.indexes[op.key] = op.schema
        elif isinstance(op, (O.Rebuild, O.Restart)):
            pass
        else:
            raise TypeError(op)

    # ------------------------------------------------------------ queries
    def search_scores(self, vector, flt) -> List[Tuple[int, float]]:
        """All matching points with their scores, best first; ties by id."""
        q = self._vec(vector)
        sc = [(i, self.score(self.points[i][0], q)) for i in self.matching(flt)]
        sign = -1.0 if self.higher_is_better else 1.0
        sc.sort(key=lambda t: (sign * t[1], t[0]))
        return sc

    def answer(self, op: O.Op):
        if isinstance(op, O.Search):
            return self.search_scores(op.vector, op.flt)[: op.k]
        if isinstance(op, O.Count):
            return len(self.matching(op.flt))
        if isinstance(op, O.Scroll):
            return {i: copy.deepcopy(self.points[i][1]) for i in self.matching(op.flt)}
        if isinstance(op, O.Retrieve):
            return {i: (self.points[i][0].copy(), copy.deepcopy(self.points[i][1]))
                    for i in op.pids if i in self.points}
        raise TypeError(op)
