"""Four-step demonstration of VecContract.

    python scripts/demo.py                       # all steps; Qdrant at $QDRANT_URL or http://localhost:6333
    python scripts/demo.py --offline             # steps 1-2 only (no database server needed)

Step 1  unit tests
Step 2  a seeded fault (deleted points reappear after a rebuild) is detected and
        shrunk to a short, stand-alone bug report
Step 3  the real Qdrant server is tested under forced background reorganisation
Step 4  the documentation gap: set_payload with a null value removes the key
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "results", "demo")
PY = sys.executable


def banner(n, title):
    print(f"\n{'=' * 72}\nStep {n}: {title}\n{'=' * 72}", flush=True)


def run(args, **kw):
    print("$ " + " ".join(args), flush=True)
    return subprocess.run(args, cwd=ROOT, **kw)


def campaign(name, extra):
    d = os.path.join(OUT, name)
    shutil.rmtree(d, ignore_errors=True)
    t = time.time()
    p = run([PY, "-m", "veccontract", *extra, "--out", d], capture_output=True, text=True,
            env=dict(os.environ, PYTHONWARNINGS="ignore"))
    if p.returncode != 0:
        print(p.stdout[-2000:], p.stderr[-2000:])
        sys.exit("campaign failed")
    s = json.load(open(os.path.join(d, "summary.json")))
    findings = [json.loads(l) for l in open(os.path.join(d, "findings.jsonl"))]
    print(f"  {s['sequences']} sequences, {s['ops_executed']} operations, "
          f"{len(findings)} violation(s), {time.time() - t:.0f} s")
    return d, s, findings


def server_up(url):
    try:
        return json.load(urllib.request.urlopen(url + "/", timeout=3))["version"]
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=os.environ.get("QDRANT_URL", "http://localhost:6333"))
    ap.add_argument("--offline", action="store_true", help="skip the steps that need a Qdrant server")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    banner(1, "unit tests")
    if run([PY, "-m", "pytest", "-q", "tests"]).returncode != 0:
        sys.exit("tests failed")

    banner(2, "a seeded fault is detected and shrunk to a bug report")
    print("Fault F01: points deleted since the last index rebuild reappear after the rebuild.")
    d, s, f = campaign("step2_seeded_fault", ["--target", "fake", "--faults", "F01_resurrect_after_rebuild",
                                               "--sequences", "20"])
    if not f:
        sys.exit("expected the seeded fault to be detected")
    x = f[0]
    print(f"  first violation: {x['violation']['oracle']}: {x['violation']['message']}")
    print(f"  failing sequence shrunk from {x['original_len']} to {x['minimised_len']} operations:")
    for op in x["minimised"]:
        print("    -", op["kind"], {k: v for k, v in op.items() if k in ("pids", "m")} or "")
    print(f"  stand-alone reproducer: {os.path.relpath(sorted(glob.glob(os.path.join(d, 'repro_*.py')))[0], ROOT)}")

    if a.offline:
        print("\n--offline: skipping steps 3 and 4 (they need a Qdrant server).")
        return
    version = server_up(a.url)
    if not version:
        sys.exit(f"\nNo Qdrant server at {a.url}. Start one with:  docker compose up -d   (or run with --offline)")

    banner(3, f"the real Qdrant server ({version}) under forced background reorganisation")
    print("Every exact contract is checked after every query; 0 violations means the server kept its promises.")
    campaign("step3_server", ["--target", a.url, "--sequences", "10", "--ops", "60"])

    banner(4, "the documentation gap: set_payload with a null value")
    print("Model the literal reading of the documentation (a null value is stored) and see the server disagree.")
    d, s, f = campaign("step4_null_semantics", ["--target", a.url, "--sequences", "20", "--ops", "60",
                                                 "--null-semantics", "store"])
    print(f"  the server removes the key: observed_deletes = {s['null_semantics']['observed_deletes']}")
    if f:
        j = min(range(len(f)), key=lambda i: f[i].get("minimised_len", 10**9))
        repro = os.path.join(d, f"repro_{j:03d}_{f[j]['violation']['oracle']}.py")
        print(f"  replaying the shortest reproducer ({f[j]['minimised_len']} operations, "
              f"{os.path.relpath(repro, ROOT)}):")
        run([PY, repro, a.url], env=dict(os.environ, PYTHONWARNINGS="ignore"))
    print("\nDone. All outputs are in results/demo/.")


if __name__ == "__main__":
    main()
