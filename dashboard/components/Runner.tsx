"use client";
import { useRef, useState } from "react";
import { REPROS } from "@/lib/reproducers";

function colorize(line: string) {
  if (/Warning:|^\s{2,}\S|^\$|^\[exit/.test(line)) return "dim";
  if (/crash|segfault|SIGSEGV|0xC0000005|BUG|FAIL|duplicate|dropped|reproduced|NaN|-1073741819|rc=?-?\d{3,}/i.test(line)) return "bad";
  if (/\bok\b|pass|clean|not reproduced|no crash/i.test(line)) return "ok";
  if (/^\$|^\[exit/.test(line)) return "dim";
  return "";
}

export function Runner() {
  const [sel, setSel] = useState(REPROS[0].id);
  const [runs, setRuns] = useState(REPROS[0].defaultRuns ?? 10);
  const [url, setUrl] = useState("http://localhost:6333");
  const [out, setOut] = useState("");
  const [busy, setBusy] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const r = REPROS.find((x) => x.id === sel)!;

  async function run() {
    setOut("");
    setBusy(true);
    const ac = new AbortController();
    abort.current = ac;
    try {
      const res = await fetch("/api/reproduce", { method: "POST", body: JSON.stringify({ id: sel, runs, url }), signal: ac.signal });
      if (!res.ok || !res.body) {
        setOut(`[${res.status}] ${await res.text()}`);
        return;
      }
      const rd = res.body.getReader();
      const dec = new TextDecoder();
      for (;;) {
        const { value, done } = await rd.read();
        if (done) break;
        setOut((o) => o + dec.decode(value, { stream: true }));
        requestAnimationFrame(() => box.current && (box.current.scrollTop = box.current.scrollHeight));
      }
    } catch (e) {
      if ((e as Error).name !== "AbortError") setOut((o) => o + `\n[${(e as Error).message}]`);
      else setOut((o) => o + "\n[stopped]");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="runner">
      <div className="rlist">
        {REPROS.map((x) => (
          <button
            key={x.id}
            className={`ritem ${x.id === sel ? "on" : ""}`}
            disabled={busy}
            onClick={() => {
              setSel(x.id);
              if (x.defaultRuns) setRuns(x.defaultRuns);
              setOut("");
            }}
          >
            <span className="t">
              <span className="mono" style={{ color: "var(--ink-3)", fontWeight: 400 }}>{x.finding}</span> · {x.title}
            </span>
            <span className="f">{x.file}</span>
          </button>
        ))}
      </div>
      <div>
        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 10, flexWrap: "wrap" }}>
          <button className="btn" onClick={run} disabled={busy}>
            {busy ? "Running…" : "Run"}
          </button>
          {busy && (
            <button className="btn ghost" onClick={() => abort.current?.abort()}>
              Stop
            </button>
          )}
          {r.args === "runs" && (
            <label className="runs-in">
              runs <input type="number" min={1} max={50} value={runs} onChange={(e) => setRuns(Number(e.target.value))} disabled={busy} />
            </label>
          )}
          {r.args === "url" && (
            <label className="runs-in">
              Qdrant <input style={{ width: 210 }} value={url} onChange={(e) => setUrl(e.target.value)} disabled={busy} />
            </label>
          )}
          <span className="small muted">{r.engine}</span>
        </div>
        <p className="small" style={{ marginTop: 0 }}>
          <b>Expected.</b> {r.expect}
        </p>
        <div className="console" ref={box}>
          <div className="bar">
            <span>{r.file}</span>
            <span>{busy ? "● running" : out ? "finished" : "idle"}</span>
          </div>
          <pre>
            {out
              ? out.split("\n").map((l, i) => (
                  <div key={i} className={colorize(l)}>
                    {l || " "}
                  </div>
                ))
              : <span className="dim">Press Run to start the script on this machine.</span>}
          </pre>
        </div>
      </div>
    </div>
  );
}
