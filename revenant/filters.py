"""Filter algebra for Qdrant-style payload filters.

Three responsibilities:
  1. An immutable AST (Match, MatchAny, Range, IsEmpty, IsNull, HasId, Bool).
  2. A reference evaluator implementing the *documented* semantics
     (Qdrant docs, "Filtering"): must = AND, should = OR (at least one),
     must_not = (NOT A) AND (NOT B) ..., clauses nest arbitrarily.
  3. Semantics-preserving rewrites used by the equivalent-filter
     metamorphic relation (MR-EquivFilter).

Conventions that keep the oracle free of ambiguity:
  * Each payload key has one fixed type (see generator.FIELD_TYPES), so we
    never ask the engine to compare a keyword with an integer.
  * Matching is type-strict: True does not match 1 (Python's True == 1 is
    deliberately avoided).
  * Array-valued fields match a condition if ANY element matches
    (Qdrant docs: conditions on arrays are satisfied by any element).
  * IsEmpty(k) matches if k is missing, null, or [] (Qdrant docs, "Is Empty").
  * IsNull(k) matches if k exists and is null.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Optional, Tuple, Union


# --------------------------------------------------------------------- AST
@dataclass(frozen=True)
class Match:
    key: str
    value: Any


@dataclass(frozen=True)
class MatchAny:
    key: str
    values: Tuple[Any, ...]


@dataclass(frozen=True)
class Range:
    key: str
    gt: Optional[float] = None
    gte: Optional[float] = None
    lt: Optional[float] = None
    lte: Optional[float] = None


@dataclass(frozen=True)
class IsEmpty:
    key: str


@dataclass(frozen=True)
class IsNull:
    key: str


@dataclass(frozen=True)
class HasId:
    ids: Tuple[int, ...]


@dataclass(frozen=True)
class Bool:
    must: Tuple["Cond", ...] = ()
    should: Tuple["Cond", ...] = ()
    must_not: Tuple["Cond", ...] = ()


Cond = Union[Match, MatchAny, Range, IsEmpty, IsNull, HasId, Bool]


# --------------------------------------------------------------- evaluator
def _same_type(x: Any, v: Any) -> bool:
    if isinstance(v, bool) or isinstance(x, bool):
        return isinstance(v, bool) and isinstance(x, bool)
    if isinstance(v, int) and isinstance(x, int):
        return True
    return type(x) is type(v)


def _elements(payload: dict, key: str):
    """Values of `key` as a list; [] if missing. None stays as [None]."""
    if key not in payload:
        return []
    v = payload[key]
    if isinstance(v, list):
        return v
    return [v]


def _is_number(x: Any) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def evaluate(cond: Cond, pid: int, payload: dict) -> bool:
    if isinstance(cond, Match):
        return any(x is not None and _same_type(x, cond.value) and x == cond.value
                   for x in _elements(payload, cond.key))
    if isinstance(cond, MatchAny):
        return any(x is not None and any(_same_type(x, v) and x == v for v in cond.values)
                   for x in _elements(payload, cond.key))
    if isinstance(cond, Range):
        def ok(x):
            if not _is_number(x):
                return False
            if cond.gt is not None and not x > cond.gt:
                return False
            if cond.gte is not None and not x >= cond.gte:
                return False
            if cond.lt is not None and not x < cond.lt:
                return False
            if cond.lte is not None and not x <= cond.lte:
                return False
            return True
        return any(ok(x) for x in _elements(payload, cond.key))
    if isinstance(cond, IsEmpty):
        if cond.key not in payload:
            return True
        v = payload[cond.key]
        return v is None or v == []
    if isinstance(cond, IsNull):
        return cond.key in payload and payload[cond.key] is None
    if isinstance(cond, HasId):
        return pid in cond.ids
    if isinstance(cond, Bool):
        if cond.must and not all(evaluate(c, pid, payload) for c in cond.must):
            return False
        if cond.should and not any(evaluate(c, pid, payload) for c in cond.should):
            return False
        if cond.must_not and any(evaluate(c, pid, payload) for c in cond.must_not):
            return False
        return True
    raise TypeError(f"unknown condition {cond!r}")


def as_bool(cond: Cond) -> Bool:
    """Top-level filters are always Bool."""
    return cond if isinstance(cond, Bool) else Bool(must=(cond,))


# ---------------------------------------------------------- to Qdrant models
def to_qdrant(cond: Cond):
    from qdrant_client import models as m
    if isinstance(cond, Bool):
        return m.Filter(
            must=[to_qdrant(c) for c in cond.must] or None,
            should=[to_qdrant(c) for c in cond.should] or None,
            must_not=[to_qdrant(c) for c in cond.must_not] or None,
        )
    if isinstance(cond, Match):
        return m.FieldCondition(key=cond.key, match=m.MatchValue(value=cond.value))
    if isinstance(cond, MatchAny):
        return m.FieldCondition(key=cond.key, match=m.MatchAny(any=list(cond.values)))
    if isinstance(cond, Range):
        return m.FieldCondition(key=cond.key, range=m.Range(gt=cond.gt, gte=cond.gte, lt=cond.lt, lte=cond.lte))
    if isinstance(cond, IsEmpty):
        return m.IsEmptyCondition(is_empty=m.PayloadField(key=cond.key))
    if isinstance(cond, IsNull):
        return m.IsNullCondition(is_null=m.PayloadField(key=cond.key))
    if isinstance(cond, HasId):
        return m.HasIdCondition(has_id=list(cond.ids))
    raise TypeError(cond)


def to_code(cond: Cond) -> str:
    """Python source using qdrant_client.models (for repro scripts)."""
    if isinstance(cond, Bool):
        parts = []
        for name in ("must", "should", "must_not"):
            cs = getattr(cond, name)
            if cs:
                parts.append(f"{name}=[{', '.join(to_code(c) for c in cs)}]")
        return f"models.Filter({', '.join(parts)})"
    if isinstance(cond, Match):
        return f"models.FieldCondition(key={cond.key!r}, match=models.MatchValue(value={cond.value!r}))"
    if isinstance(cond, MatchAny):
        return f"models.FieldCondition(key={cond.key!r}, match=models.MatchAny(any={list(cond.values)!r}))"
    if isinstance(cond, Range):
        kw = ", ".join(f"{k}={getattr(cond, k)!r}" for k in ("gt", "gte", "lt", "lte") if getattr(cond, k) is not None)
        return f"models.FieldCondition(key={cond.key!r}, range=models.Range({kw}))"
    if isinstance(cond, IsEmpty):
        return f"models.IsEmptyCondition(is_empty=models.PayloadField(key={cond.key!r}))"
    if isinstance(cond, IsNull):
        return f"models.IsNullCondition(is_null=models.PayloadField(key={cond.key!r}))"
    if isinstance(cond, HasId):
        return f"models.HasIdCondition(has_id={list(cond.ids)!r})"
    raise TypeError(cond)


def to_json(cond: Cond) -> dict:
    if isinstance(cond, Bool):
        return {"bool": {k: [to_json(c) for c in getattr(cond, k)] for k in ("must", "should", "must_not") if getattr(cond, k)}}
    d = {"type": type(cond).__name__}
    d.update({k: (list(v) if isinstance(v, tuple) else v) for k, v in cond.__dict__.items()})
    return d


# ------------------------------------------------- equivalence rewrites (MR)
def _neg(c: Cond) -> Bool:
    return Bool(must_not=(c,))


def rewrites(cond: Cond, rng: random.Random, all_ids: Tuple[int, ...] = ()) -> list:
    """Return a list of (rule_name, equivalent_filter) pairs.

    Every rule is valid under two-valued boolean logic, which is what the
    documented semantics define (a condition on a missing field is simply
    false; must_not of it is true). Rules:
      wrap        F == must[F]
      single_or   F == should[F]
      dbl_neg     F == must_not[must_not[F]]
      demorgan    should[A,B] == must_not[must[must_not[A], must_not[B]]]
      any_to_or   MatchAny(k,[a,b]) == should[Match(k,a), Match(k,b)]
      range_split Range(lo,hi) == must[Range(lo), Range(hi)] (scalar numeric keys)
      shuffle     clause order inside must/should/must_not is irrelevant
      id_part     F == should[must[F, HasId(S)], must[F, must_not[HasId(S)]]]
    """
    out = [("wrap", Bool(must=(cond,))),
           ("single_or", Bool(should=(cond,))),
           ("dbl_neg", Bool(must_not=(Bool(must_not=(cond,)),)))]
    b = as_bool(cond)
    if b.should and not b.must and not b.must_not and len(b.should) >= 2:
        # NOT(NOT A AND NOT B ...) == A OR B ...
        out.append(("demorgan", Bool(must_not=(Bool(must=tuple(_neg(c) for c in b.should)),))))
    out.append(("shuffle", _shuffle(b, rng)))
    expanded = _expand_any_and_range(b)
    if expanded != b:
        out.append(("any_to_or+range_split", expanded))
    if all_ids:
        k = max(1, len(all_ids) // 2)
        s = tuple(sorted(rng.sample(list(all_ids), k)))
        out.append(("id_part", Bool(should=(Bool(must=(b, HasId(s))), Bool(must=(b, _neg(HasId(s))))))))
    return out


def _shuffle(b: Bool, rng: random.Random) -> Bool:
    def sh(t):
        t = [(_shuffle(c, rng) if isinstance(c, Bool) else c) for c in t]
        rng.shuffle(t)
        return tuple(t)
    return Bool(must=sh(b.must), should=sh(b.should), must_not=sh(b.must_not))


def _expand_any_and_range(c: Cond) -> Cond:
    if isinstance(c, MatchAny) and len(c.values) >= 2:
        return Bool(should=tuple(Match(c.key, v) for v in c.values))
    if isinstance(c, Range):
        lo = {k: getattr(c, k) for k in ("gt", "gte") if getattr(c, k) is not None}
        hi = {k: getattr(c, k) for k in ("lt", "lte") if getattr(c, k) is not None}
        if lo and hi:
            return Bool(must=(Range(c.key, **lo), Range(c.key, **hi)))
        return c
    if isinstance(c, Bool):
        return Bool(must=tuple(_expand_any_and_range(x) for x in c.must),
                    should=tuple(_expand_any_and_range(x) for x in c.should),
                    must_not=tuple(_expand_any_and_range(x) for x in c.must_not))
    return c


def from_json(d: Optional[dict]) -> Optional[Cond]:
    """Inverse of to_json."""
    if d is None:
        return None
    if "bool" in d:
        b = d["bool"]
        return Bool(**{k: tuple(from_json(c) for c in b.get(k, ())) for k in ("must", "should", "must_not")})
    t = d["type"]
    args = {k: (tuple(v) if isinstance(v, list) else v) for k, v in d.items() if k != "type"}
    return {"Match": Match, "MatchAny": MatchAny, "Range": Range, "IsEmpty": IsEmpty,
            "IsNull": IsNull, "HasId": HasId}[t](**args)


# ----------------------------------------- algebraic laws (MR6 / TLP-V)
def contradiction(cond: Cond) -> Bool:
    """P AND NOT P -- unsatisfiable under two-valued Boolean semantics.
    Directly generalises Qdrant D3 (post-filtering skipped on indexed fields)."""
    return Bool(must=(cond,), must_not=(cond,))


def disjunctive_contradiction(cond: Cond) -> Bool:
    """(should[P]) AND (must_not[P]) -- also unsatisfiable."""
    return Bool(should=(cond,), must_not=(cond,))


def partition_pair(base: Optional[Cond], pred: Cond) -> Tuple[Bool, Bool]:
    """TLP-V query partitioning: base == (base AND pred) disjoint-union (base AND NOT pred)."""
    if base is None:
        return Bool(must=(pred,)), Bool(must_not=(pred,))
    return Bool(must=(base, pred)), Bool(must=(base,), must_not=(pred,))


def range_monotonic_pair(key: str, bound: float) -> Tuple[Range, Range]:
    """Strict lower range must be a subset of closed range: (x > b) <= (x >= b)."""
    return Range(key, gt=bound), Range(key, gte=bound)


def range_upper_monotonic_pair(key: str, bound: float) -> Tuple[Range, Range]:
    """Strict upper range must be a subset of closed range: (x < b) <= (x <= b)."""
    return Range(key, lt=bound), Range(key, lte=bound)
