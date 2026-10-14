"""VecContract live demo dashboard.

    python scripts/dashboard.py            # opens http://localhost:8765 in the browser

Needs only the Python packages of the project. Live demos need the two Qdrant
containers from docker-compose.yml (latest release on :6333, an older, affected
release on :6335); without them the dashboard still shows every result chart
and the seeded-fault demo.

Every live demo streams its steps to the browser as Server-Sent Events.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import threading
import time
import urllib.request
import uuid
import warnings
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
warnings.simplefilter("ignore")

from veccontract import ops as O                                  # noqa: E402
from veccontract import reference as R                            # noqa: E402
from veccontract.adapters.faulty import FAULTS, FaultySystem      # noqa: E402
from veccontract.executor import run_sequence                     # noqa: E402
from veccontract.generator import StatefulGenerator               # noqa: E402
from veccontract.metamorphic import check_relations               # noqa: E402
from veccontract.reference import ReferenceModel                  # noqa: E402
from veccontract.shrink import make_predicate, shrink             # noqa: E402

HERE = os.path.join(ROOT, "scripts", "dashboard")
WEB = os.path.join(ROOT, "web", "out")          # built Next.js dashboard (npm run build in web/)
MIME = {".html": "text/html; charset=utf-8", ".js": "application/javascript", ".css": "text/css",
        ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg", ".woff2": "font/woff2", ".woff": "font/woff", ".ico": "image/x-icon",
        ".txt": "text/plain; charset=utf-8", ".map": "application/json", ".webp": "image/webp"}
TARGETS = {"new": os.environ.get("QDRANT_URL", "http://localhost:6333"),
           "old": os.environ.get("QDRANT_OLD_URL", "http://localhost:6335")}
LOCK = threading.Lock()          # one live demo at a time: they are timing-sensitive


def version(url):
    try:
        return json.load(urllib.request.urlopen(url + "/", timeout=1.5))["version"]
    except Exception:
        return None


def describe(op) -> str:
    k = op.kind
    if k == "upsert":
        ids = [p[0] for p in op.points]
        return f"insert {len(ids)} point{'s' if len(ids) > 1 else ''}" + (f" (id {ids[0]})" if len(ids) == 1 else "")
    if k == "delete":
        return f"delete point{'s' if len(op.pids) > 1 else ''} {', '.join(map(str, op.pids))}"
    if k == "delete_filter":
        return "delete every point matching a filter"
    if k == "rebuild":
        return f"change index setting (HNSW m={op.m})"
    if k == "create_index":
        return f"create payload index on '{op.key}'"
    if k in ("set_payload", "overwrite_payload", "delete_payload"):
        return f"{k.replace('_', ' ')} on {', '.join(map(str, op.pids))}"
    if k == "set_payload_filter":
        return "set payload on points matching a filter"
    if k == "update_vector":
        return f"update vector of point {op.pid}"
    if k == "search":
        return f"{'exact' if op.exact else 'approximate'} search, top {op.k}" + (" with filter" if op.flt else "")
    if k in ("count", "scroll"):
        return k + (" with filter" if op.flt else " all points")
    if k == "retrieve":
        return f"retrieve {len(op.pids)} points by id"
    return k


# --------------------------------------------------------------------------- demos
def demo_faults(emit, q):
    """Seeded fault: detect F01 on the simulator and shrink the failing run."""
    fault = q.get("fault", ["F01_resurrect_after_rebuild"])[0]
    emit("info", text=f"Planting fault {fault.split('_')[0]}: {FAULTS[fault]}")
    sysm = FaultySystem([fault])
    for s in range(200):
        ops = StatefulGenerator(s, n_ops=40).generate()
        r = run_sequence(sysm, ops, 8, "Dot")
        emit("sequence", seed=s, ops=len(ops), executed=r.executed, violation=bool(r.violations))
        time.sleep(0.12)
        if r.violations:
            v = r.violations[0]
            emit("violation", oracle=v.oracle, message=v.message, step=v.step)
            prefix = ops[: v.step + 1]
            base = make_predicate(sysm, 8, "Dot", v.oracle)
            sizes = []

            def pred(c):
                ok = base(c)
                if ok and (not sizes or len(c) < sizes[-1]):
                    sizes.append(len(c))
                    emit("shrink", length=len(c))
                    time.sleep(0.08)
                return ok
            small = shrink(prefix, pred)
            emit("minimal", ops=[describe(o) for o in small], original=len(prefix))
            return
    emit("info", text="not detected in 200 sequences")


def _scroll_ids(client, coll):
    ids, off = set(), None
    while True:
        pts, off = client.scroll(coll, limit=256, offset=off)
        ids |= {int(p.id) for p in pts}
        if off is None:
            return ids


def demo_resurrect(emit, q):
    """D1: replay the minimised sequence until the race is hit; show the resurrected points."""
    from veccontract.adapters.qdrant_adapter import QdrantAdapter
    target = q.get("target", ["old"])[0]
    url = TARGETS[target]
    ver = version(url)
    if not ver:
        emit("error", text=f"No Qdrant at {url}. Start it with: docker compose up -d")
        return
    data = json.load(open(os.path.join(HERE, "data.json")))
    ops = [O.from_json(o) for o in data["d1_sequence"]["ops"]]
    ad = QdrantAdapter(url)
    attempts = int(q.get("attempts", ["8"])[0])
    emit("info", text=f"Qdrant {ver}: replaying the {len(ops)}-step sequence VecContract found (up to {attempts} times, "
                      f"because the bug is a race with background work)")
    for a in range(1, attempts + 1):
        ref = ReferenceModel(8, "Dot")
        ad.reset(8, "Dot")
        emit("attempt", n=a, version=ver)
        for i, op in enumerate(ops):
            if op.is_write:
                if not ref.precondition(op):
                    continue
                ad.apply(op)
                ref.apply(op)
            else:
                ad.query(op)
            emit("op", i=i, text=describe(op), model=sorted(ref.points), deleted=sorted(_deleted(ops[: i + 1])))
        live = set(ref.points)
        seen = _scroll_ids(ad.client, ad.coll)
        res, miss = sorted(seen - live), sorted(live - seen)
        cnt = ad.client.count(ad.coll, exact=True).count
        emit("check", n=a, system=sorted(seen), model=sorted(live), resurrected=res, missing=miss, count=cnt,
             expected=len(live))
        if res or miss:
            for _ in range(60):
                if str(ad.client.get_collection(ad.coll).status).split(".")[-1].lower() == "green":
                    break
                time.sleep(0.5)
            time.sleep(1.5)
            again = _scroll_ids(ad.client, ad.coll)
            emit("persist", resurrected=sorted(again - live), count=ad.client.count(ad.coll, exact=True).count)
            ad.close()
            return
    ad.close()
    emit("clean", attempts=attempts, version=ver)


def _deleted(ops):
    ins, out = set(), set()
    ref = ReferenceModel(8, "Dot")
    for op in ops:
        if op.is_write and ref.precondition(op):
            if op.kind == "upsert":
                ins |= op.ids()
            ref.apply(op)
    return ins - set(ref.points)


def demo_mustnot(emit, q):
    """D3: an impossible filter returns points once the field is indexed (deterministic)."""
    from qdrant_client import QdrantClient, models as m
    target = q.get("target", ["new"])[0]
    url = TARGETS[target]
    ver = version(url)
    if not ver:
        emit("error", text=f"No Qdrant at {url}. Start it with: docker compose up -d")
        return
    c = QdrantClient(url=url)
    n = "vc_demo_" + uuid.uuid4().hex[:6]
    M = lambda k, x: m.FieldCondition(key=k, match=m.MatchValue(value=x))
    flt = m.Filter(must=[M("tag", "a")], must_not=[M("tag", "a")])
    c.create_collection(n, vectors_config=m.VectorParams(size=2, distance=m.Distance.DOT))
    pts = [(1, "a"), (2, "a"), (3, "b")]
    c.upsert(n, points=[m.PointStruct(id=i, vector=[1.0, float(i)], payload={"tag": t}) for i, t in pts], wait=True)
    emit("points", version=ver, points=[{"id": i, "tag": t} for i, t in pts])
    time.sleep(0.6)
    for indexed in (False, True):
        if indexed:
            c.create_payload_index(n, "tag", m.PayloadSchemaType.KEYWORD, wait=True)
            emit("info", text="create_payload_index('tag')  - an index is only supposed to make queries faster")
            time.sleep(0.8)
        got = sorted(int(p.id) for p in c.scroll(n, scroll_filter=flt)[0])
        cnt = c.count(n, count_filter=flt, exact=True).count
        emit("result", indexed=indexed, ids=got, count=cnt, ok=not got and cnt == 0)
        time.sleep(0.8)
    c.delete_collection(n)


def demo_campaign(emit, q):
    """A short live campaign on the latest release: how much is checked, how much background work happens."""
    from veccontract.adapters.qdrant_adapter import QdrantAdapter
    url = TARGETS["new"]
    ver = version(url)
    if not ver:
        emit("error", text=f"No Qdrant at {url}. Start it with: docker compose up -d")
        return
    R.configure(set_payload_null_deletes=True)

    class Probe(QdrantAdapter):
        def query(self, op):
            st = str(self.client.get_collection(self.coll).status).split(".")[-1].lower()
            self.stats[st] = self.stats.get(st, 0) + 1
            return super().query(op)
    n = int(q.get("n", ["6"])[0])
    seed0 = random.randint(1000, 9000)
    tot = {"ops": 0, "queries": 0, "yellow": 0, "violations": 0, "mr": 0}
    t0 = time.time()
    for s in range(seed0, seed0 + n):
        ad = Probe(url)
        ad.stats = {}
        seq = StatefulGenerator(s, n_ops=60, id_pool=400, init_points=(150, 250)).generate()
        r = run_sequence(ad, seq, 8, "Dot", stop_at_first=False)
        mv = check_relations(ad, seq, 8, "Dot", seed=s, id_pool=400) if not r.violations else []
        ad.close()
        tot["ops"] += r.executed
        tot["queries"] += sum(ad.stats.values())
        tot["yellow"] += ad.stats.get("yellow", 0)
        tot["violations"] += len(r.violations) + len(mv)
        tot["mr"] += 4
        emit("campaign", seq=s - seed0 + 1, total=n, version=ver, seconds=round(time.time() - t0, 1),
             kinds={k: v for k, v in r.kinds.items()}, **tot)


DEMOS = {"faults": demo_faults, "resurrect": demo_resurrect, "mustnot": demo_mustnot, "campaign": demo_campaign}


# --------------------------------------------------------------------------- server
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/classic", "/classic/") or (u.path in ("/", "/index.html") and not os.path.isdir(WEB)):
            return self._send(200, open(os.path.join(HERE, "index.html"), "rb").read(), "text/html; charset=utf-8")
        if os.path.isdir(WEB) and not u.path.startswith("/api/") and u.path != "/data.json":
            rel = u.path.lstrip("/") or "index.html"
            for cand in (rel, rel + ".html", os.path.join(rel, "index.html")):
                f = os.path.normpath(os.path.join(WEB, cand))
                if f.startswith(WEB) and os.path.isfile(f):
                    return self._send(200, open(f, "rb").read(), MIME.get(os.path.splitext(f)[1], "application/octet-stream"))
        if u.path == "/data.json":
            return self._send(200, open(os.path.join(HERE, "data.json"), "rb").read(), "application/json")
        if u.path == "/api/status":
            return self._send(200, json.dumps({k: {"url": v, "version": version(v)} for k, v in TARGETS.items()}).encode(),
                              "application/json")
        if u.path.startswith("/api/run/"):
            name = u.path.rsplit("/", 1)[-1]
            if name not in DEMOS:
                return self._send(404, b"unknown demo", "text/plain")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

            def emit(kind, **kw):
                kw["kind"] = kind
                self.wfile.write(f"data: {json.dumps(kw)}\n\n".encode())
                self.wfile.flush()
            if not LOCK.acquire(blocking=False):
                emit("error", text="another demo is running; wait for it to finish")
                emit("done")
                return
            try:
                DEMOS[name](emit, parse_qs(u.query))
            except (BrokenPipeError, ConnectionResetError):
                return
            except Exception as e:  # noqa: BLE001 - show the problem on screen
                try:
                    emit("error", text=f"{type(e).__name__}: {e}"[:400])
                except Exception:
                    pass
            finally:
                LOCK.release()
            try:
                emit("done")
            except Exception:
                pass
            return
        self._send(404, b"not found", "text/plain")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    url = f"http://localhost:{a.port}"
    print(f"VecContract dashboard: {url}   (Ctrl+C to stop)")
    for k, v in TARGETS.items():
        print(f"  Qdrant {k:>3}: {v}  ->  {version(v) or 'not running (docker compose up -d)'}")
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
