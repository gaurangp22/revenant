"""Sequence-level metamorphic relations.

These compare the system under test with *itself* on two related
operation histories, so they do not depend on the reference model being
right. The comparison uses a fixed probe set of exact queries run on the
final state of each execution.

  MR1_idempotence        S        vs  S with every write repeated   (Q3)
  MR2_order              S        vs  S with adjacent commuting writes swapped (Q2)
  MR4_fresh_rebuild      S        vs  a fresh collection loaded with the points the
                                      system *itself* returns for S (Q6, Q7)
  MR5_index_transparency S        vs  S with payload indexes on every field created first (Q6)

MR4 takes its fresh collection's contents from the system's own answer to
the first probe (retrieve every id in the pool, with vectors and payloads).
It therefore checks internal consistency: a collection that reached its
state through mutation and background reorganisation must answer queries
exactly like a freshly loaded collection holding what the system says it
contains. Stale payload indexes, tombstones counted as live points, or a
search path using an old vector all break that equivalence, while a
systematic difference between the system and our reading of the
documentation does not (that is the per-query oracles' job).
"""
from __future__ import annotations

import random
from typing import List, Optional, Sequence

import numpy as np

from . import filters as F
from . import ops as O
from .executor import run_sequence
from .generator import FIELD_SCHEMA, StatefulGenerator
from .oracles import Violation, same_answer
from .reference import ReferenceModel


def probes(seed: int, dim: int, id_pool: int, n_vec: int = 4, n_filt: int = 4) -> List[O.Op]:
    g = StatefulGenerator(seed + 7919, dim=dim, id_pool=id_pool)
    ids = list(range(id_pool))
    fl = [None] + [g.filt(ids) for _ in range(n_filt)]
    out: List[O.Op] = [O.Retrieve(ids)]
    for f in fl:
        out += [O.Count(f), O.Scroll(f)]
    for _ in range(n_vec):
        v = g.vec()
        for f in fl[:3]:
            out.append(O.Search(v, f, k=10, exact=True))
    return out


def observed_state_ops(retrieved) -> Optional[List[O.Op]]:
    """MR4 history: bulk-load the system's own observed final state.

    `retrieved` is the observation of the Retrieve-all probe: {id: (vector, payload)}.
    Returns None if the probe produced no observation (the relation is then skipped).
    """
    if retrieved is None:
        return None
    if not retrieved:
        return []
    return [O.Upsert([(i, tuple(float(x) for x in v), dict(p))
                      for i, (v, p) in sorted(retrieved.items())])]


def final_state_ops(ops: Sequence[O.Op], dim: int, distance: str) -> List[O.Op]:
    """Final state according to the *reference model* (not used by MR4 any more;
    kept for diagnostics, e.g. comparing a finding against the documented semantics)."""
    ref = ReferenceModel(dim, distance)
    for op in ops:
        if op.is_write and ref.precondition(op):
            ref.apply(op)
    if not ref.points:
        return []
    return [O.Upsert([(i, tuple(float(x) for x in v), p) for i, (v, p) in sorted(ref.points.items())])]


def writes_only(ops):
    return [o for o in ops if o.is_write]


def duplicate_writes(ops):
    out = []
    for o in writes_only(ops):
        out += [o, o]
    return out


def swap_commuting(ops, rng: random.Random, n_swaps: int = 10):
    w = writes_only(ops)
    for _ in range(n_swaps * 3):
        if len(w) < 2:
            break
        i = rng.randrange(len(w) - 1)
        a, b = w[i], w[i + 1]
        ia, ib = a.ids() if hasattr(a, "ids") else None, b.ids() if hasattr(b, "ids") else None
        if ia is None or ib is None or (ia & ib):
            continue
        w[i], w[i + 1] = b, a
    return w


def with_all_indexes(ops):
    return [O.CreateIndex(k, s) for k, s in sorted(FIELD_SCHEMA.items())] + writes_only(ops)


def _snapshot(system, history, probe_ops, dim, distance):
    r = run_sequence(system, list(history) + list(probe_ops), dim, distance,
                     stop_at_first=False, keep_observations=True)
    n = len(history)
    return [r.observations.get(n + j) for j in range(len(probe_ops))], r


def check_relations(system, ops: Sequence[O.Op], dim: int, distance: str, seed: int, id_pool: int,
                    relations=("MR1_idempotence", "MR2_order", "MR4_fresh_rebuild", "MR5_index_transparency")) -> List[Violation]:
    rng = random.Random(seed)
    pr = probes(seed, dim, id_pool)
    base, _ = _snapshot(system, writes_only(ops), pr, dim, distance)
    hib = distance != "Euclid"
    variants = {
        "MR1_idempotence": lambda: duplicate_writes(ops),
        "MR2_order": lambda: swap_commuting(ops, rng),
        "MR4_fresh_rebuild": lambda: observed_state_ops(base[0]),
        "MR5_index_transparency": lambda: with_all_indexes(ops),
    }
    out = []
    for name in relations:
        hist = variants[name]()
        if hist is None:
            continue
        snap, _ = _snapshot(system, hist, pr, dim, distance)
        for j, p in enumerate(pr):
            a, b = base[j], snap[j]
            if a is None or b is None:
                continue
            if not same_answer(p, a, b, hib):
                out.append(Violation(name, j, f"probe {j} ({p.kind}) differs between the two histories",
                                     {"probe": O.to_json(p)}))
                break
    return out
