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


def _schema_mode(system) -> str:
    if not getattr(system, "supports_arrays", True):
        return "scalar"
    if not getattr(system, "supports_null", True):
        return "columnar"
    return "full"


def probes(seed: int, dim: int, id_pool: int, n_vec: int = 4, n_filt: int = 4,
           schema_mode: str = "full", exact_search: bool = True) -> List[O.Op]:
    g = StatefulGenerator(seed + 7919, dim=dim, id_pool=id_pool, schema_mode=schema_mode)
    ids = list(range(id_pool))
    fl = [None] + [g.filt(ids) for _ in range(n_filt)]
    out: List[O.Op] = [O.Retrieve(ids)]
    for f in fl:
        out += [O.Count(f), O.Scroll(f)]
    if exact_search:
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


def check_algebraic_laws(system, ops: Sequence[O.Op], dim: int, distance: str, seed: int, id_pool: int) -> List[Violation]:
    """MR6: Model-free algebraic filter invariants checked on the final state.

    Tests three families of two-valued Boolean and order laws that any
    filter engine + scalar/payload index must preserve:
      1. Contradiction absorption: P AND (NOT P) == empty set (count == 0).
         Checked over atomic predicates on indexed and unindexed fields.
      2. TLP-V query partitioning: count(F) == count(F AND P) + count(F AND NOT P)
         and scroll(F) == scroll(F AND P) disjoint-union scroll(F AND NOT P).
      3. Range monotonicity: match(k > b) subseteq match(k >= b) and count(k > b) <= count(k >= b).
    """
    rng = random.Random(seed + 104729)
    sm = _schema_mode(system)
    g = StatefulGenerator(seed + 104729, dim=dim, id_pool=id_pool, schema_mode=sm)
    ids = list(range(id_pool))
    # Build atomic predicates covering bool, keyword, integer, float
    atoms = [
        F.Match("flag", rng.choice([True, False])),
        F.Match("dept", rng.choice(["hr", "eng", "ops", "law"])),
        F.Match("level", rng.randint(0, 5)),
        F.Range("price", gte=rng.choice([2.0, 4.0, 6.0])),
    ]
    base_filters = [None, g.filt(ids)]
    probe_ops: List[O.Op] = []
    # Contradiction probes (indices 0..2*len(atoms)-1)
    for a in atoms:
        probe_ops.append(O.Count(F.contradiction(a)))
        probe_ops.append(O.Count(F.disjunctive_contradiction(a)))
    c_end = len(probe_ops)
    # TLP-V partition probes: triples of (base, base&P, base&~P) for Count and Scroll
    part_triples = []
    if sm != "scalar":
        for bf in base_filters:
            p = rng.choice(atoms)
            p_pos, p_neg = F.partition_pair(bf, p)
            i0 = len(probe_ops)
            probe_ops.extend([O.Count(bf), O.Count(p_pos), O.Count(p_neg),
                              O.Scroll(bf), O.Scroll(p_pos), O.Scroll(p_neg)])
            part_triples.append((i0, bf, p))
    else:
        # Scalar engines (ChromaDB) support base=None partitioning with atomic P / NOT P
        p = rng.choice(atoms)
        p_pos, p_neg = F.partition_pair(None, p)
        i0 = len(probe_ops)
        probe_ops.extend([O.Count(None), O.Count(p_pos), O.Count(p_neg),
                          O.Scroll(None), O.Scroll(p_pos), O.Scroll(p_neg)])
        part_triples.append((i0, None, p))
    # Range monotonicity probes
    mono_pairs = []
    for key, bound in [("price", rng.choice([2.5, 5.0, 7.5])), ("level", rng.randint(1, 4))]:
        r_gt, r_gte = F.range_monotonic_pair(key, bound)
        j0 = len(probe_ops)
        probe_ops.extend([O.Scroll(r_gt), O.Scroll(r_gte)])
        mono_pairs.append((j0, key, bound))

    snap, _ = _snapshot(system, writes_only(ops), probe_ops, dim, distance)
    out: List[Violation] = []
    # Check 1: contradictions must yield 0
    for idx in range(c_end):
        val = snap[idx]
        if val is not None and val != 0:
            out.append(Violation(
                "MR6_algebraic_laws", idx,
                f"contradiction filter returned count={val} (expected 0)",
                {"law": "contradiction", "probe": O.to_json(probe_ops[idx]), "observed": val},
            ))
            return out
    # Check 2: TLP-V partitioning (skip if adapter uses 3-valued SQL NULL logic where
    # missing/null keys are excluded from BOTH P and NOT P; declared via adapter.semantics)
    three_valued = bool(getattr(system, "semantics", {}).get("three_valued_null", False))
    if not three_valued:
        for i0, bf, p in part_triples:
            c_all, c_pos, c_neg = snap[i0], snap[i0 + 1], snap[i0 + 2]
            if None not in (c_all, c_pos, c_neg) and c_all != c_pos + c_neg:
                out.append(Violation(
                    "MR6_algebraic_laws", i0,
                    f"TLP-V count partition mismatch: {c_all} != {c_pos} + {c_neg}",
                    {"law": "tlp_count", "c_all": c_all, "c_pos": c_pos, "c_neg": c_neg},
                ))
                return out
            s_all, s_pos, s_neg = snap[i0 + 3], snap[i0 + 4], snap[i0 + 5]
            if None not in (s_all, s_pos, s_neg):
                overlap = set(s_pos) & set(s_neg)
                union = set(s_pos) | set(s_neg)
                if overlap or union != set(s_all):
                    out.append(Violation(
                        "MR6_algebraic_laws", i0 + 3,
                        f"TLP-V scroll partition mismatch: overlap={sorted(overlap)}, diff={sorted(union ^ set(s_all))}",
                        {"law": "tlp_scroll", "overlap": sorted(overlap), "sym_diff": sorted(union ^ set(s_all))},
                    ))
                    return out
    # Check 3: range monotonicity (holds under both 2-valued and 3-valued logic!)
    for j0, key, bound in mono_pairs:
        s_gt, s_gte = snap[j0], snap[j0 + 1]
        if s_gt is not None and s_gte is not None:
            extra = sorted(set(s_gt) - set(s_gte))
            if extra:
                out.append(Violation(
                    "MR6_algebraic_laws", j0,
                    f"range monotonicity violated on {key}>{bound} vs >={bound}: extra ids {extra}",
                    {"law": "range_monotonicity", "key": key, "bound": bound, "extra": extra},
                ))
                return out
    return out


def check_persistence(system, ops: Sequence[O.Op], dim: int, distance: str, seed: int, id_pool: int) -> List[Violation]:
    """MR7: Reopening a persistent database/collection must preserve all exact probe answers."""
    if not hasattr(system, "reopen") or not getattr(system, "supports_persistence", False):
        return []
    pr = probes(seed, dim, id_pool, schema_mode=_schema_mode(system),
                exact_search=getattr(system, "supports_exact_search", True))
    hib = distance != "Euclid"
    history = writes_only(ops)
    # Execute history on fresh collection, snapshot probes, reopen storage, re-run probes.
    ref = ReferenceModel(dim, distance)
    system.reset(dim, distance)
    for op in history:
        if not ref.precondition(op):
            continue
        try:
            system.apply(op)
            ref.apply(op)
        except Exception:
            return []
    before = []
    for p in pr:
        try:
            before.append(system.query(p))
        except Exception:
            before.append(None)
    try:
        system.reopen()
    except Exception as e:
        return [Violation("MR7_persistence_invariance", 0, f"reopen failed: {type(e).__name__}: {e}")]
    after = []
    for p in pr:
        try:
            after.append(system.query(p))
        except Exception:
            after.append(None)
    for j, p in enumerate(pr):
        a, b = before[j], after[j]
        if a is None or b is None:
            continue
        if not same_answer(p, a, b, hib):
            return [Violation("MR7_persistence_invariance", j,
                              f"probe {j} ({p.kind}) changed after persistent reopen",
                              {"probe": O.to_json(p)})]
    return []


def check_relations(system, ops: Sequence[O.Op], dim: int, distance: str, seed: int, id_pool: int,
                    relations=("MR1_idempotence", "MR2_order", "MR4_fresh_rebuild", "MR5_index_transparency")) -> List[Violation]:
    rng = random.Random(seed)
    pr = probes(seed, dim, id_pool, schema_mode=_schema_mode(system),
                exact_search=getattr(system, "supports_exact_search", True))
    seq_rels = [r for r in relations if r in ("MR1_idempotence", "MR2_order", "MR4_fresh_rebuild", "MR5_index_transparency")]
    out = []
    if seq_rels:
        base, _ = _snapshot(system, writes_only(ops), pr, dim, distance)
        hib = distance != "Euclid"
        variants = {
            "MR1_idempotence": lambda: duplicate_writes(ops),
            "MR2_order": lambda: swap_commuting(ops, rng),
            "MR4_fresh_rebuild": lambda: observed_state_ops(base[0]),
            "MR5_index_transparency": lambda: with_all_indexes(ops),
        }
        for name in seq_rels:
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
    if "MR6_algebraic_laws" in relations and not out:
        out.extend(check_algebraic_laws(system, ops, dim, distance, seed, id_pool))
    if "MR7_persistence_invariance" in relations and not out:
        out.extend(check_persistence(system, ops, dim, distance, seed, id_pool))
    return out
