"""Test-case minimisation.

Phase 1: ddmin (Zeller & Hildebrandt, TSE 2002) over the operation list.
Phase 2: remove individual points from multi-point upserts.
Phase 3: one-at-a-time removal until a fixpoint (1-minimality).

The predicate re-runs the candidate on a fresh collection and asks whether
a violation of the *same oracle* still occurs. Operations whose
precondition no longer holds are skipped by the executor, so every
candidate stays a valid program.
"""
from __future__ import annotations

from typing import Callable, List, Sequence

from . import ops as O
from . import filters as F
from .executor import run_sequence
from .reference import ReferenceModel


def make_predicate(system, dim, distance, oracle: str, attempts: int = 1) -> Callable[[Sequence[O.Op]], bool]:
    """True if a violation of `oracle` occurs in any of `attempts` replays. More than one
    attempt helps when a failure depends on the timing of background work on a server."""
    def pred(ops):
        for _ in range(attempts):
            r = run_sequence(system, ops, dim, distance, stop_at_first=False)
            if any(v.oracle == oracle for v in r.violations):
                return True
        return False
    return pred


def any_of(pred, attempts: int):
    """Wrap a predicate so that it holds if it holds in any of `attempts` tries."""
    if attempts <= 1:
        return pred
    return lambda ops: any(pred(ops) for _ in range(attempts))


def ddmin(ops: List[O.Op], pred) -> List[O.Op]:
    n = 2
    while len(ops) >= 2:
        chunk = max(1, len(ops) // n)
        subsets = [ops[i:i + chunk] for i in range(0, len(ops), chunk)]
        reduced = False
        for i in range(len(subsets)):
            complement = [o for j, s in enumerate(subsets) if j != i for o in s]
            if complement and pred(complement):
                ops, n, reduced = complement, max(n - 1, 2), True
                break
        if not reduced:
            if n >= len(ops):
                break
            n = min(len(ops), n * 2)
    return ops


def shrink_points(ops: List[O.Op], pred) -> List[O.Op]:
    ops = list(ops)
    for idx in range(len(ops)):
        op = ops[idx]
        if not isinstance(op, O.Upsert) or len(op.points) < 2:
            continue
        pts = list(op.points)
        j = 0
        while j < len(pts) and len(pts) > 1:
            cand = pts[:j] + pts[j + 1:]
            trial = ops[:idx] + [O.Upsert(cand)] + ops[idx + 1:]
            if pred(trial):
                pts = cand
                ops = trial
            else:
                j += 1
    return ops


def one_minimal(ops: List[O.Op], pred) -> List[O.Op]:
    changed = True
    while changed:
        changed = False
        for i in range(len(ops)):
            cand = ops[:i] + ops[i + 1:]
            if cand and pred(cand):
                ops, changed = cand, True
                break
    return ops


def shrink(ops: Sequence[O.Op], pred) -> List[O.Op]:
    ops = list(ops)
    assert pred(ops), "original sequence must fail"
    ops = ddmin(ops, pred)
    ops = shrink_points(ops, pred)
    ops = one_minimal(ops, pred)
    return ops


def _stress_kwargs() -> str:
    from .adapters.qdrant_adapter import STRESS_PROFILE as P
    if not P:
        return ""
    o = ", ".join(f"{k}={v!r}" for k, v in P["optimizers"].items())
    h = ", ".join(f"{k}={v!r}" for k, v in P["hnsw"].items())
    return f", optimizers_config=models.OptimizersConfigDiff({o}), hnsw_config=models.HnswConfigDiff({h})"


def _query_code(op: O.Op, coll: str) -> str:
    """Expression that evaluates a query op and returns a comparable observation."""
    fc = lambda f: F.to_code(F.as_bool(f)) if f is not None else "None"
    if isinstance(op, O.Search):
        return (f"[(int(p.id), round(p.score, 3)) for p in client.query_points({coll}, query={list(op.vector)!r}, "
                f"query_filter={fc(op.flt)}, limit={op.k}, search_params=models.SearchParams(exact={op.exact})).points]")
    if isinstance(op, O.Count):
        return f"client.count({coll}, count_filter={fc(op.flt)}, exact=True).count"
    if isinstance(op, O.Scroll):
        return f"scroll_all({coll}, {fc(op.flt)})"
    if isinstance(op, O.Retrieve):
        return f"{{int(p.id): p.payload for p in client.retrieve({coll}, ids={list(op.pids)!r}, with_payload=True)}}"
    raise TypeError(op)


def _expected(ops: Sequence[O.Op], dim: int, distance: str):
    """The reference model's answer to the last query of `ops`, in the shape _query_code returns."""
    ref = ReferenceModel(dim, distance)
    for op in ops[:-1]:
        if op.is_write and ref.precondition(op):
            ref.apply(op)
    q = ops[-1]
    a = ref.answer(q)
    if isinstance(q, O.Search):
        return {"kind": "search", "scores": [round(float(sc), 3) for _, sc in a],
                "allowed": sorted(ref.matching(q.flt)), "exact": q.exact}
    if isinstance(q, O.Count):
        return {"kind": "count", "value": int(a)}
    if isinstance(q, O.Scroll):
        return {"kind": "scroll", "value": {int(i): p for i, p in sorted(a.items())}}
    return {"kind": "retrieve", "value": {int(i): vp[1] for i, vp in sorted(a.items())}}


_MANAGED = """
# This sequence crashes the server, so the script runs its own Qdrant process.
import os, signal, subprocess, tempfile, time, json, urllib.request
BINARY, PORT, STORAGE = os.path.abspath(target), 6399, tempfile.mkdtemp(prefix="vc_repro_")
ENV = dict(os.environ, QDRANT__STORAGE__STORAGE_PATH=STORAGE + "/data", QDRANT__STORAGE__SNAPSHOTS_PATH=STORAGE + "/snap",
           QDRANT__SERVICE__HTTP_PORT=str(PORT), QDRANT__SERVICE__GRPC_PORT=str(PORT + 1), QDRANT__TELEMETRY_DISABLED="true")
proc = None


def start_server():
    global proc
    proc = subprocess.Popen([BINARY], env=ENV, cwd=STORAGE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(300):
        try:
            cols = json.load(urllib.request.urlopen(f"http://localhost:{PORT}/collections", timeout=2))["result"]["collections"]
            for col in cols:
                urllib.request.urlopen(f"http://localhost:{PORT}/collections/{col['name']}", timeout=2).read()
            return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError("server did not start")


def crash_restart():
    if os.name == "nt":
        proc.kill()
    else:
        proc.send_signal(signal.SIGKILL)
    proc.wait()
    start_server()


start_server()
target = f"http://localhost:{PORT}"
"""


_CHECK = """
def scroll_all(c, flt):
    out, off = {}, None
    while True:
        pts, off = client.scroll(c, scroll_filter=flt, limit=64, offset=off, with_payload=True)
        out.update({int(p.id): p.payload for p in pts})
        if off is None:
            return out


def verdict(got):
    k = EXPECTED["kind"]
    if k == "count":
        return got == EXPECTED["value"], f"count {got}, documented semantics give {EXPECTED['value']}"
    if k == "search":
        bad = [i for i, _ in got if i not in set(EXPECTED["allowed"])]
        if bad:
            return False, f"returned ids {bad}, which are deleted or do not satisfy the filter"
        if EXPECTED["exact"]:
            mine = [s for _, s in got]
            ok = len(mine) == len(EXPECTED["scores"]) and all(abs(a - b) <= 1e-3 + 1e-4 * abs(b)
                                                              for a, b in zip(mine, EXPECTED["scores"]))
            return ok, f"exact top-k scores {mine}, brute force gives {EXPECTED['scores']}"
        return True, "ok"
    exp = {int(i): p for i, p in EXPECTED["value"].items()}
    norm = lambda d: {i: dict(sorted((p or {}).items())) for i, p in d.items()}
    if norm(got) == norm(exp):
        return True, "ok"
    extra, missing = sorted(set(got) - set(exp)), sorted(set(exp) - set(got))
    stale = sorted(i for i in set(got) & set(exp) if norm(got)[i] != norm(exp)[i])
    return False, f"unexpected ids {extra}, missing ids {missing}, wrong payload for ids {stale}"


if __name__ == "__main__":
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    bad = 0
    for r in range(n):
        ok, msg = verdict(run())
        bad += not ok
        print(f"run {r + 1}/{n}: {'OK' if ok else 'VIOLATION'} - {msg}")
    print(f"violated in {bad} of {n} runs")
    sys.exit(1 if bad else 0)
"""


def repro_script(ops: Sequence[O.Op], dim: int, distance: str, url: str = "http://localhost:6333",
                 header: str = "") -> str:
    """A stand-alone, self-checking qdrant-client script.

    It replays the sequence on a fresh collection created with the campaign's stress profile,
    compares the answer to the last query with the documented semantics (computed here by the
    reference model and embedded as EXPECTED), and repeats the run because failures that depend
    on background optimisation do not reproduce every time.
    Usage: python repro.py <server URL> [runs]"""
    ops = list(ops)
    self_check = bool(ops) and not ops[-1].is_write
    managed = any(isinstance(o, O.Restart) for o in ops)
    lines = [
        '"""Minimal reproducer generated by Revenant.',
        header.strip(),
        "",
        ("Usage: python <this file> <path to the qdrant binary> [runs]   (the script starts and crashes its own server)"
         if managed else "Usage: python <this file> <server URL> [runs]"),
        '"""',
        "import sys",
        "",
        "from qdrant_client import QdrantClient, models",
        "",
        f"target = sys.argv[1] if len(sys.argv) > 1 else {url!r}",
    ] + ([_MANAGED] if managed else []) + [
        "client = QdrantClient(url=target, timeout=60) if target.startswith('http') else QdrantClient(location=target)",
        "if target.startswith('http'):",
        "    print('server version:', client.info().version)",
        "c = 'vc_repro'",
    ]
    if self_check:
        lines.append(f"EXPECTED = {_expected(ops, dim, distance)!r}")
    lines += [
        "",
        "",
        "def run():",
        "    if client.collection_exists(c):",
        "        client.delete_collection(c)",
        f"    client.create_collection(c, vectors_config=models.VectorParams(size={dim}, "
        f"distance=models.Distance.{distance.upper()}){_stress_kwargs()})",
    ]
    for op in (ops[:-1] if self_check else ops):
        code = O.to_code(op, "repro").replace("'repro'", "c", 1)
        if not op.is_write:
            code = code[len("print("):-1]     # intermediate queries are part of the timing; no output
        lines.append("    " + code)
    if self_check:
        lines.append(f"    return {_query_code(ops[-1], 'c')}")
        lines.append(_CHECK)
    else:
        lines += ["", "", "if __name__ == '__main__':", "    run()",
                  "    print('history replayed; compare the probe queries as described in metamorphic.py')"]
    return "\n".join(lines) + "\n"
