"use client";
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import { useData } from "@/lib/data";
import { useStatus } from "@/lib/status";
import { useStream, type Ev } from "@/lib/stream";
import Typewriter from "./Typewriter";
import { Offline, Reveal, Section, Spinner } from "./ui";

type Line = { id: number; text: string; tone?: "red" | "green" | "blue" | "muted"; ind?: boolean };
type Phase = "idle" | "running" | "bug" | "clean" | "error";

export default function LiveD1() {
  const data = useData();
  const st = useStatus();
  const { running, start } = useStream();
  const [target, setTarget] = useState<"old" | "new">("old");
  const [phase, setPhase] = useState<Phase>("idle");
  const [log, setLog] = useState<Line[]>([]);
  const [model, setModel] = useState<Set<number>>(new Set());
  const [deleted, setDeleted] = useState<Set<number>>(new Set());
  const [back, setBack] = useState<Set<number>>(new Set());
  const [missing, setMissing] = useState<Set<number>>(new Set());
  const [qCount, setQCount] = useState<number | null>(null);
  const [truth, setTruth] = useState<number | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [ver, setVer] = useState<string>("");
  const [persist, setPersist] = useState<number | null>(null);
  const [errText, setErrText] = useState("");
  const lid = useRef(0);
  const logRef = useRef<HTMLDivElement>(null);

  const add = (text: string, tone?: Line["tone"]) =>
    setLog((l) => [...l.slice(-40), { id: ++lid.current, text: text.replace(/^\s+/, ""), tone, ind: /^\s/.test(text) }]);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight, behavior: "smooth" });
  }, [log]);

  const run = (t: "old" | "new") => {
    setTarget(t);
    setPhase("running");
    setLog([]);
    setModel(new Set());
    setDeleted(new Set());
    setBack(new Set());
    setMissing(new Set());
    setQCount(null);
    setTruth(null);
    setAttempt(0);
    setPersist(null);
    setErrText("");
    let att = 0;
    let found = false;
    start(
      `/api/run/resurrect?target=${t}`,
      (e: Ev) => {
        switch (e.kind) {
          case "info":
            add(`replaying the minimised 6-step sequence, up to 8 attempts (D1 is a race with background work)`, "muted");
            return 1300;
          case "attempt":
            att = e.n;
            setAttempt(e.n);
            setVer(e.version);
            setModel(new Set());
            setDeleted(new Set());
            setBack(new Set());
            setMissing(new Set());
            setQCount(null);
            setTruth(null);
            add(`attempt ${e.n} on Qdrant ${e.version}`, "blue");
            return att === 1 ? 700 : 160;
          case "op":
            setModel(new Set(e.model));
            setDeleted(new Set(e.deleted));
            setTruth(e.model.length);
            add(`  ${e.i + 1}. ${e.text}`);
            return att === 1 ? (e.i === 0 ? 1500 : 950) : 110;
          case "check": {
            setBack(new Set(e.resurrected));
            setMissing(new Set(e.missing));
            setQCount(e.count);
            setTruth(e.expected);
            if (e.resurrected.length || e.missing.length) {
              found = true;
              if (e.resurrected.length)
                add(`  scroll returned deleted point${e.resurrected.length > 1 ? "s" : ""} ${e.resurrected.join(", ")}. Qdrant counts ${e.count}, truth ${e.expected}`, "red");
              if (e.missing.length) add(`  live point${e.missing.length > 1 ? "s" : ""} ${e.missing.join(", ")} missing from scroll`, "red");
              add("  waiting for the optimiser to finish (status green) ...", "muted");
              return 1600;
            }
            add(`  clean: Qdrant ${e.count} = truth ${e.expected}`, "green");
            return att === 1 ? 900 : 260;
          }
          case "persist":
            setPersist(e.count);
            setBack(new Set(e.resurrected));
            add(`  after the optimiser finished: still ${e.count} points, ${e.resurrected.length ? "point " + e.resurrected.join(", ") + " is still back" : "back to normal"}`, "red");
            setPhase("bug");
            return 0;
          case "clean":
            add(`${e.attempts} of ${e.attempts} attempts clean on Qdrant ${e.version}`, "green");
            setPhase("clean");
            return 0;
          case "error":
            setErrText(e.text);
            add(e.text, "red");
            setPhase("error");
            return 0;
        }
        return 0;
      },
      () => setPhase((p) => (p === "running" ? (found ? "bug" : "idle") : p))
    );
  };

  const offOld = st.loaded && !st.old.version;
  const offNew = st.loaded && !st.new.version;
  const mismatch = qCount !== null && truth !== null && qCount !== truth;
  const P = data?.persistence;

  return (
    <Section
      id="live-d1"
      num="03"
      eyebrow="Live demo · D1"
      title="Make Qdrant bring back a deleted point, live"
      lede="This replays the 6-step sequence VecContract found against real Qdrant servers running on this machine. Each cell is a point id from 0 to 399. Because D1 is a race with background work, the dashboard retries up to 8 times."
    >
      <Reveal>
        <div className="row" style={{ gap: 14, marginBottom: 20 }}>
          <button className="btn red" disabled={running || offOld} onClick={() => run("old")}>
            {running && target === "old" ? <Spinner /> : null}
            Run on Qdrant 1.19.0 <span className="sub">affected</span>
          </button>
          <button className="btn green" disabled={running || offNew} onClick={() => run("new")}>
            {running && target === "new" ? <Spinner /> : null}
            Run on 1.19.2 <span className="sub">fixed</span>
          </button>
          {attempt > 0 && (
            <span className="chip">
              <span className={"dot " + (running ? "blue" : phase === "bug" ? "red" : "on")} />
              attempt {attempt} of 8 · Qdrant {ver}
            </span>
          )}
        </div>
        {(offOld || offNew) && <Offline what={offOld && offNew ? "Both Qdrant servers are" : offOld ? "Qdrant 1.19.0 (port 6335)" : "Qdrant 1.19.2 (port 6333)"} />}
        {!st.reachable && st.loaded && <Offline what="The dashboard server" text="Run run_dashboard.bat (python scripts/dashboard.py) and open http://localhost:8765." />}

        <div className="d1-grid">
          <div className="panel corner panel-pad d1-log-panel">
            <div className="panel-title">
              <span>Step log</span>
              <span>{running ? "streaming" : phase === "idle" ? "ready" : "finished"}</span>
            </div>
            <div className="log" ref={logRef}>
              {log.length === 0 && <div className="log-empty">Press a button to replay the sequence on a live server.</div>}
              {log.map((l, i) => (
                <div key={l.id} className={"log-line " + (l.tone ?? "") + (l.ind ? " ind" : "")}>
                  {i === log.length - 1 && running ? <Typewriter text={l.text} /> : l.text}
                </div>
              ))}
            </div>
          </div>

          <div className="panel corner panel-pad grid-panel">
            <div className="panel-title">
              <span>Point ids 0 to 399</span>
              <span className="legend" style={{ gap: 14, fontSize: 13 }}>
                <span>
                  <i style={{ background: "var(--blue)" }} />
                  live
                </span>
                <span>
                  <i style={{ border: "1.5px dashed var(--muted)" }} />
                  deleted
                </span>
                <span>
                  <i style={{ background: "var(--red)" }} />
                  resurrected
                </span>
              </span>
            </div>
            <div className="idgrid">
              {Array.from({ length: 400 }, (_, i) => {
                const s = back.has(i) ? "back" : missing.has(i) ? "miss" : model.has(i) ? "live" : deleted.has(i) ? "del" : "";
                return (
                  <div key={i} className={"cell " + s} title={`id ${i}${s === "back" ? ": deleted, but Qdrant returns it" : s === "live" ? ": live" : s === "del" ? ": deleted" : ""}`} style={{ transitionDelay: s === "live" ? `${(i % 20) * 6 + Math.floor(i / 20) * 4}ms` : "0ms" }}>
                    {s === "back" || s === "del" || s === "miss" ? i : ""}
                  </div>
                );
              })}
            </div>
            <p className="grid-note">
              One cell per point id. Blue cells are live in the truth model, dashed cells were deleted. A red cell is a point
              Qdrant still returns although the truth model says it was deleted.
            </p>
          </div>

          <div className="stack">
            <div className={"panel corner panel-pad counter" + (mismatch ? " bad" : "")}>
              <div className="panel-title">Qdrant reports</div>
              <div className="big" style={{ color: mismatch ? "var(--red)" : "var(--text)" }}>
                <AnimatePresence mode="popLayout">
                  <motion.span key={String(qCount)} initial={{ opacity: 0, y: -12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 12 }}>
                    {qCount ?? <span className="muted">?</span>}
                  </motion.span>
                </AnimatePresence>
              </div>
              <div className="small muted">points, count(exact=True)</div>
            </div>
            <div className="panel corner panel-pad counter">
              <div className="panel-title">Truth model</div>
              <div className="big">
                <AnimatePresence mode="popLayout">
                  <motion.span key={String(truth)} initial={{ opacity: 0, y: -12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 12 }}>
                    {truth ?? <span className="muted">?</span>}
                  </motion.span>
                </AnimatePresence>
              </div>
              <div className="small muted">live points after the same operations</div>
            </div>
            {P && (
              <div className="panel corner panel-pad">
                <div className="panel-title">Does it heal? · recorded</div>
                {(
                  [
                    ["at failure", P.at_failure],
                    ["after idle", P.after_idle],
                    ["after restart", P.after_restart_same_version],
                    [`after upgrade`, P.after_upgrade],
                  ] as const
                ).map(([k, v]) => (
                  <div key={k} className="heal-row">
                    <span>{k}</span>
                    <span className="mono">
                      <b style={{ color: v.points !== v.expected_points ? "var(--red)" : "var(--green)" }}>{v.points}</b>
                      <span className="muted"> vs {v.expected_points}</span>
                    </span>
                  </div>
                ))}
                <div className="mono muted" style={{ fontSize: 12, marginTop: 8 }}>
                  upgrade: {P.server} to {P.upgrade_to}, same data
                </div>
              </div>
            )}
          </div>
        </div>

        <AnimatePresence>
          {(phase === "bug" || phase === "clean") && (
            <motion.div
              key={phase + target}
              className={"banner " + (phase === "bug" ? "bad" : target === "new" ? "good" : "neutral")}
              initial={{ opacity: 0, y: 20, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0 }}
              transition={{ type: "spring", stiffness: 200, damping: 22 }}
            >
              {phase === "bug" ? (
                <>
                  <div className="banner-tag">BUG REPRODUCED · D1</div>
                  <div className="banner-main">
                    Deleted point {[...back].join(", ") || "163"} is back. Qdrant {ver} reports <b>{persist ?? qCount}</b> points, the truth is <b>{truth}</b>.
                  </div>
                  <div className="banner-sub">The point stayed after the optimiser finished. No error was raised at any step. Found on attempt {attempt}.</div>
                </>
              ) : target === "new" ? (
                <>
                  <div className="banner-tag">FIXED · Qdrant {ver}</div>
                  <div className="banner-main">8 of 8 attempts clean. Every deleted point stayed deleted.</div>
                  <div className="banner-sub">The fix shipped in Qdrant 1.19.1 (PR #10364): proxy deletions are applied before the proxy is unwrapped.</div>
                </>
              ) : (
                <>
                  <div className="banner-tag">RACE NOT HIT THIS TIME</div>
                  <div className="banner-main">8 attempts were clean on Qdrant {ver}. The bug depends on timing; press Run again.</div>
                </>
              )}
            </motion.div>
          )}
          {phase === "error" && errText && (
            <motion.div key="err" className="banner neutral" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              <div className="banner-tag">COULD NOT RUN</div>
              <div className="banner-main" style={{ fontSize: 18 }}>{errText}</div>
            </motion.div>
          )}
        </AnimatePresence>
      </Reveal>
    </Section>
  );
}
