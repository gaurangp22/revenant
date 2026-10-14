"use client";
import { AnimatePresence, motion } from "framer-motion";
import { useMemo, useRef, useState } from "react";
import { useData } from "@/lib/data";
import { useStatus } from "@/lib/status";
import { useStream, type Ev } from "@/lib/stream";
import { Offline, Reveal, Section, Spinner } from "./ui";

const pretty = (l: string) => {
  const [id, ...rest] = l.split("_");
  return `${id} · ${rest.join(" ")}`;
};

type Seq = { seed: number; ops: number; executed: number; violation: boolean };

export default function FaultHunt() {
  const data = useData();
  const st = useStatus();
  const { running, start } = useStream();
  const [fault, setFault] = useState("F03_must_not_nested_should");
  const [desc, setDesc] = useState("");
  const [seqs, setSeqs] = useState<Seq[]>([]);
  const [viol, setViol] = useState<{ oracle: string; message: string; step: number } | null>(null);
  const [blocks, setBlocks] = useState<number[]>([]);
  const [orig, setOrig] = useState(0);
  const [lens, setLens] = useState<number[]>([]);
  const [minimal, setMinimal] = useState<string[] | null>(null);
  const [note, setNote] = useState("");
  const [phase, setPhase] = useState<"idle" | "hunt" | "shrink" | "done">("idle");
  const rng = useRef(1);

  const faults = data?.faults.long ?? [];

  const run = () => {
    setSeqs([]);
    setViol(null);
    setBlocks([]);
    setOrig(0);
    setLens([]);
    setMinimal(null);
    setDesc("");
    setNote("");
    setPhase("hunt");
    rng.current = 7;
    let cur: number[] = [];
    start(`/api/run/faults?fault=${encodeURIComponent(fault)}`, (e: Ev) => {
      switch (e.kind) {
        case "info":
          if (e.text.startsWith("Planting")) setDesc(e.text.replace(/^Planting fault \w+: /, ""));
          else setNote(e.text);
          return 500;
        case "sequence":
          setSeqs((s) => [...s, e as unknown as Seq]);
          return e.violation ? 500 : 30;
        case "violation": {
          setViol({ oracle: e.oracle, message: e.message, step: e.step });
          const n = e.step + 1;
          cur = Array.from({ length: n }, (_, i) => i);
          setOrig(n);
          setBlocks(cur);
          setLens([n]);
          setPhase("shrink");
          return 1800;
        }
        case "shrink": {
          const L = e.length as number;
          if (L >= cur.length) return 200;
          // ddmin removes chunks; keep the failing (last) operation
          let removeN = cur.length - L;
          const next = [...cur];
          while (removeN > 0) {
            rng.current = (rng.current * 16807) % 2147483647;
            const maxStart = next.length - 1 - removeN;
            const startAt = maxStart > 0 ? rng.current % (maxStart + 1) : 0;
            const chunk = Math.min(removeN, Math.max(1, Math.ceil(removeN / 2)));
            next.splice(startAt, chunk);
            removeN -= chunk;
          }
          cur = next;
          setBlocks(next);
          setLens((l) => [...l, L]);
          return 1100;
        }
        case "minimal":
          setMinimal(e.ops);
          setPhase("done");
          return 0;
        case "error":
          setNote(e.text);
          setPhase("idle");
          return 0;
      }
      return 0;
    }, () => setPhase((p) => (p === "hunt" ? "idle" : p)));
  };

  const totalOps = useMemo(() => seqs.reduce((a, s) => a + s.executed, 0), [seqs]);

  return (
    <Section
      id="hunt"
      num="05"
      eyebrow="Live demo · planted fault hunt"
      title="Plant a bug, watch it get caught and shrunk"
      lede="To measure detection power, VecContract runs against a simulator with 14 planted faults, each modelled on a real class of database bug. Pick one: the generator runs 40-operation sequences until an oracle fires, then delta debugging (ddmin) removes operations while the failure still reproduces."
    >
      <Reveal>
        <div className="row" style={{ gap: 14, marginBottom: 20 }}>
          <label className="select">
            <span className="mono small muted">fault</span>
            <select value={fault} onChange={(e) => setFault(e.target.value)} disabled={running}>
              {(faults.length ? faults : [fault]).map((f) => (
                <option key={f} value={f}>
                  {pretty(f)}
                </option>
              ))}
            </select>
          </label>
          <button className="btn" onClick={run} disabled={running || (st.loaded && !st.reachable)}>
            {running ? <Spinner /> : null}
            Hunt for it
          </button>
          <span className="chip">runs on the built-in simulator, no Qdrant needed</span>
        </div>
        {st.loaded && !st.reachable && <Offline what="The dashboard server" text="Run run_dashboard.bat (python scripts/dashboard.py) and open http://localhost:8765." />}

        <div className="hunt-grid">
          <div className="panel corner panel-pad">
            <div className="panel-title">
              <span>Sequences tried</span>
              <span>
                {seqs.length} sequences · {totalOps.toLocaleString("en-US")} ops
              </span>
            </div>
            <div className="planted">
              <span className="badge orange">planted</span>
              <span>{desc || (data ? "Choose a fault and press Hunt for it." : "")}</span>
            </div>
            <div className="ticker">
              {seqs.map((s) => (
                <motion.div key={s.seed} className={"tick" + (s.violation ? " bad" : "")} initial={{ scale: 0, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ duration: 0.2 }} title={`seed ${s.seed}: ${s.executed} ops${s.violation ? ", violation" : ", all contracts hold"}`} />
              ))}
              {running && phase === "hunt" && <div className="tick pending" />}
            </div>
            <AnimatePresence>
              {viol && (
                <motion.div className="viol" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                  <div className="row" style={{ gap: 10 }}>
                    <span className="badge red"><span className="sans-id">{viol.oracle.split("_")[0]}</span> {viol.oracle.split("_").slice(1).join(" ")}</span>
                    <span className="mono small muted">operation {viol.step + 1} of sequence #{seqs.length}</span>
                  </div>
                  <div className="mono" style={{ marginTop: 10, fontSize: 15 }}>{viol.message}</div>
                </motion.div>
              )}
            </AnimatePresence>
            {note && <div className="small muted" style={{ marginTop: 10 }}>{note}</div>}
          </div>

          <div className="panel corner panel-pad">
            <div className="panel-title">
              <span>Shrinking with ddmin</span>
              <span>{orig ? `${blocks.length} of ${orig} operations left` : "waiting for a failure"}</span>
            </div>
            <div className="ddmin">
              {lens.map((l, i) => (
                <motion.span key={i} className={"ddstep" + (i === lens.length - 1 ? " cur" : "")} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }}>
                  {i > 0 && <span className="arrow">→</span>}
                  {l}
                </motion.span>
              ))}
              {!lens.length && <span className="mono small muted">the failing prefix will appear here</span>}
            </div>
            <div className="opbar">
              <AnimatePresence initial={false}>
                {blocks.map((b) => (
                  <motion.div
                    key={b}
                    layout
                    className={"opblock" + (b === orig - 1 ? " bad" : "") + (phase === "done" ? " kept" : "")}
                    initial={{ opacity: 0, scaleY: 0 }}
                    animate={{ opacity: 1, scaleY: 1 }}
                    exit={{ opacity: 0, scaleY: 0.1, backgroundColor: "rgba(230,103,103,0.6)", transition: { duration: 0.45 } }}
                    transition={{ layout: { duration: 0.6, ease: [0.3, 0.7, 0.2, 1] }, duration: 0.3, delay: phase === "shrink" && lens.length === 1 ? b * 0.015 : 0 }}
                    title={`operation ${b + 1}`}
                  >
                    {orig <= 30 || blocks.length < 12 ? b + 1 : ""}
                  </motion.div>
                ))}
              </AnimatePresence>
            </div>
            <AnimatePresence>
              {minimal && (
                <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3 }}>
                  <div className="panel-title" style={{ marginTop: 20, marginBottom: 10 }}>
                    <span>Minimal reproducer · {minimal.length} operations, from {orig}</span>
                    <span className="badge green">self-checking</span>
                  </div>
                  <div className="code minimal">
                    {minimal.map((m, i) => (
                      <div key={i}>
                        <span className="c">{String(i + 1).padStart(2, " ")}  </span>
                        {m}
                        {i === minimal.length - 1 && <span className="r">{"   # "}<span className="sans-id">{viol?.oracle.split("_")[0]}</span> fails here</span>}
                      </div>
                    ))}
                    <div className="c">{"    "}assert answer == truth_model.answer(query)</div>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        </div>
      </Reveal>
    </Section>
  );
}
