"""Four-step demonstration of VecContract.

    python scripts/demo.py                       # all steps; Qdrant at $QDRANT_URL or http://localhost:6333
    python scripts/demo.py --offline             # steps 1-2 only (no database server needed)

Step 1  unit tests
Step 2  a seeded fault (deleted points reappear after a rebuild) is detected and
        shrunk to a short, stand-alone bug report
Step 3  the real Qdrant server is tested under forced background reorganisation
Step 4  the documentation gap: set_payload with a null value removes the key
Step 5  bug D3 in the latest release: a must_not condition is ignored once the field is indexed

For the visual version of this demonstration run:  python scripts/dashboard.py
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import warnings

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results", "demo")
PY = sys.executable
ENV = dict(os.environ, PYTHONWARNINGS="ignore")
SUMMARY = []


def banner(n, title):
    print(f"\n{'=' * 72}\nStep {n}: {title}\n{'=' * 72}", flush=True)


def run(args, **kw):
    print("$ " + " ".join(os.path.relpath(a, ROOT) if os.path.isabs(a) and a != PY else
                          ("python" if a == PY else a) for a in args), flush=True)
    return subprocess.run(args, cwd=ROOT, env=ENV, **kw)


def campaign(name, extra):
    d = os.path.join(OUT, name)
    shutil.rmtree(d, ignore_errors=True)
    t = time.time()
    p = run([PY, "-m", "veccontract", *extra, "--out", d], capture_output=True, text=True)
    if p.returncode != 0:
        print(p.stdout[-2000:], p.stderr[-2000:])
        sys.exit("campaign failed")
    s = json.load(open(os.path.join(d, "summary.json")))
    findings = [json.loads(l) for l in open(os.path.join(d, "findings.jsonl"))]
    print(f"  {s['sequences']} sequences, {s['ops_executed']} operations, "
          f"{len(findings)} violation(s), {time.time() - t:.0f} s")
    return d, s, findings


def describe(op):
    k = op["kind"]
    if k == "upsert":
        return f"upsert       points {[p['id'] for p in op['points']]}"
    if k in ("delete", "set_payload", "overwrite_payload", "delete_payload"):
        return f"{k:<12} points {op.get('pids')}"
    if k == "rebuild":
        return f"rebuild      HNSW index (m={op.get('m')})"
    if k in ("delete_filter", "set_payload_filter", "scroll", "count", "search"):
        return f"{k:<12} with a filter" if op.get("flt") else k
    return k


def wait_for_server(url, seconds=20):
    t = time.time()
    while time.time() - t < seconds:
        try:
            return json.load(urllib.request.urlopen(url + "/", timeout=3))["version"]
        except Exception:
            time.sleep(1.5)
    return None


def show_null_behaviour(url):
    """Show the documentation gap directly, in three writes and one filter."""
    warnings.simplefilter("ignore")
    from qdrant_client import QdrantClient, models as m
    c, name = QdrantClient(url=url), "vc_demo_null_semantics"
    if c.collection_exists(name):
        c.delete_collection(name)
    c.create_collection(name, vectors_config=m.VectorParams(size=2, distance=m.Distance.DOT))
    c.upsert(name, points=[m.PointStruct(id=1, vector=[1, 0], payload={"dept": "hr", "note": None}),
                           m.PointStruct(id=2, vector=[0, 1], payload={"dept": "hr", "note": "x"})], wait=True)
    c.set_payload(name, payload={"note": None}, points=[2], wait=True)
    p = {r.id: r.payload for r in c.retrieve(name, ids=[1, 2], with_payload=True)}
    hits = sorted(r.id for r in c.scroll(name, scroll_filter=m.Filter(
        must=[m.IsNullCondition(is_null=m.PayloadField(key="note"))]), limit=10)[0])
    c.delete_collection(name)
    print("  Same value written two ways, then read back:")
    print(f"    point 1: upsert      note = null  ->  stored {p[1]}")
    print(f"    point 2: set_payload note = null  ->  stored {p[2]}" +
          ("     <-- key removed" if "note" not in p[2] else ""))
    print(f"    filter is_null('note') matches: {hits}   (documented as: field exists and is NULL)")
    return "note" not in p[2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=os.environ.get("QDRANT_URL", "http://localhost:6333"))
    ap.add_argument("--offline", action="store_true", help="skip the steps that need a Qdrant server")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    banner(1, "unit tests")
    p = run([PY, "-m", "pytest", "-q", "-p", "no:warnings", "tests"], capture_output=True, text=True)
    last = [l for l in p.stdout.strip().splitlines() if "passed" in l or "failed" in l][-1:]
    print("  " + (last[0] if last else p.stdout[-500:]))
    if p.returncode != 0:
        print(p.stdout[-3000:])
        sys.exit("tests failed")
    SUMMARY.append(("1", "unit tests", last[0].split(" in ")[0] if last else "passed"))

    banner(2, "a seeded fault is detected and shrunk to a bug report")
    print("Planted fault F01: points deleted since the last index rebuild reappear after the rebuild.")
    d, s, f = campaign("step2_seeded_fault", ["--target", "fake", "--faults", "F01_resurrect_after_rebuild",
                                               "--sequences", "20"])
    if not f:
        sys.exit("expected the seeded fault to be detected")
    x = f[0]
    print(f"  detected by {x['violation']['oracle']}: {x['violation']['message']}")
    print(f"  failing sequence shrunk from {x['original_len']} to {x['minimised_len']} operations:")
    for i, op in enumerate(x["minimised"], 1):
        print(f"    {i}. {describe(op)}")
    repro = os.path.join(d, f"repro_000_{x['violation']['oracle']}.py")
    print(f"  stand-alone bug report: {os.path.relpath(repro, ROOT)}")
    SUMMARY.append(("2", "planted fault F01", f"detected; {x['original_len']} -> {x['minimised_len']} operations"))

    if a.offline:
        print("\n--offline: skipping steps 3 and 4 (they need a Qdrant server).")
        return finish()
    print(f"\nConnecting to Qdrant at {a.url} ...", flush=True)
    version = wait_for_server(a.url)
    if not version:
        print(f"No Qdrant server at {a.url}. Start one with:  docker compose up -d   (or run with --offline)")
        return finish()

    banner(3, f"the real Qdrant server ({version}) under forced background reorganisation")
    print("Low optimiser thresholds make Qdrant vacuum, merge and re-index during the test.")
    print("Every exact contract is checked after every query; 0 violations = the server kept its promises.")
    d, s, f = campaign("step3_server", ["--target", a.url, "--sequences", "10", "--ops", "60"])
    SUMMARY.append(("3", f"Qdrant {version}, background work", f"{s['ops_executed']} operations, {len(f)} violations"))

    banner(4, "the documentation gap: set_payload with a null value")
    print("If the model follows the documentation literally (null is stored as a value), the server disagrees:")
    d, s, f = campaign("step4_null_semantics", ["--target", a.url, "--sequences", "8", "--ops", "60",
                                                 "--null-semantics", "store"])
    if f:
        j = min(range(len(f)), key=lambda i: f[i].get("minimised_len", 10**9))
        print(f"  every violation shrinks to a set_payload with a null value "
              f"(shortest: {f[j]['minimised_len']} operations, {os.path.relpath(os.path.join(d, f'repro_{j:03d}_' + f[j]['violation']['oracle'] + '.py'), ROOT)})")
    removed = show_null_behaviour(a.url)
    SUMMARY.append(("4", "documentation gap (null value)",
                    f"{len(f)} violations, one cause; key removed = {removed}"))

    banner(5, f"bug D3 in Qdrant {version}: an impossible filter returns data")
    bug = show_must_not(a.url)
    SUMMARY.append(("5", "D3: must_not ignored with an index", "BUG present" if bug else "correct (fixed release)"))
    return finish()


def show_must_not(url):
    """must: tag=a AND must_not: tag=a can never match; with a payload index Qdrant 1.15.0-1.19.2 returns points."""
    warnings.simplefilter("ignore")
    from qdrant_client import QdrantClient, models as m
    c, n = QdrantClient(url=url), "vc_demo_must_not"
    M = lambda k, x: m.FieldCondition(key=k, match=m.MatchValue(value=x))
    flt = m.Filter(must=[M("tag", "a")], must_not=[M("tag", "a")])
    if c.collection_exists(n):
        c.delete_collection(n)
    c.create_collection(n, vectors_config=m.VectorParams(size=2, distance=m.Distance.DOT))
    c.upsert(n, points=[m.PointStruct(id=i, vector=[1.0, float(i)], payload={"tag": t})
                        for i, t in [(1, "a"), (2, "a"), (3, "b")]], wait=True)
    print('  points: 1 (tag a), 2 (tag a), 3 (tag b);  filter: must tag == "a"  AND  must_not tag == "a"')
    got = []
    for indexed in (False, True):
        if indexed:
            c.create_payload_index(n, "tag", m.PayloadSchemaType.KEYWORD, wait=True)
        ids = sorted(int(p.id) for p in c.scroll(n, scroll_filter=flt)[0])
        got.append(ids)
        print(f"    {'with a payload index   ' if indexed else 'without a payload index'} -> {ids}"
              + ("" if not ids else "     <-- must be empty"))
    c.delete_collection(n)
    return bool(got[1])


def finish():
    print(f"\n{'=' * 72}\nSummary\n{'=' * 72}")
    for n, what, result in SUMMARY:
        print(f"  {n}  {what:<36} {result}")
    print(f"\nAll outputs: {os.path.relpath(OUT, ROOT)}")


if __name__ == "__main__":
    main()
