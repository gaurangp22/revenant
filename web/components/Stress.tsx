"use client";
import { animate, motion, useMotionValue, useTransform } from "framer-motion";
import { useEffect, useMemo, useRef, useState } from "react";
import { useData, fmt } from "@/lib/data";
import { useStatus } from "@/lib/status";
import { useStream, type Ev } from "@/lib/stream";
import { Offline, Reveal, Section, Spinner, Tip, useTip } from "./ui";

const N_SEQ = 10;

function Num({ v, decimals = 0, suffix = "" }: { v: number; decimals?: number; suffix?: string }) {
  const mv = useMotionValue(0);
  const t = useTransform(mv, (x) => x.toLocaleString("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals }) + suffix);
  useEffect(() => {
    const c = animate(mv, v, { duration: 1.2, ease: "easeOut" });
    return () => c.stop();
  }, [v, mv]);
  return <motion.span>{t}</motion.span>;
}

type Pt = { s: number; ops: number; queries: number };

export default function Stress() {
  const data = useData();
  const st = useStatus();
  const { running, start } = useStream();
  const { tip, show, hide } = useTip();
  const [tot, setTot] = useState({ seq: 0, total: N_SEQ, ops: 0, queries: 0, yellow: 0, violations: 0, mr: 0, seconds: 0 });
  const [pts, setPts] = useState<Pt[]>([]);
  const [kinds, setKinds] = useState<Record<string, number>>({});
  const [ver, setVer] = useState("");
  const [err, setErr] = useState("");
  const [elapsed, setElapsed] = useState(0);
  const [done, setDone] = useState(false);
  const t0 = useRef(0);

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => setElapsed((performance.now() - t0.current) / 1000), 100);
    return () => clearInterval(id);
  }, [running]);

  const run = () => {
    setTot({ seq: 0, total: N_SEQ, ops: 0, queries: 0, yellow: 0, violations: 0, mr: 0, seconds: 0 });
    setPts([{ s: 0, ops: 0, queries: 0 }]);
    setKinds({});
    setErr("");
    setDone(false);
    t0.current = performance.now();
    setElapsed(0);
    start(
      `/api/run/campaign?n=${N_SEQ}`,
      (e: Ev) => {
        if (e.kind === "campaign") {
          setVer(e.version);
          setTot({ seq: e.seq, total: e.total, ops: e.ops, queries: e.queries, yellow: e.yellow, violations: e.violations, mr: e.mr, seconds: e.seconds });
          setPts((p) => [...p, { s: e.seconds, ops: e.ops, queries: e.queries }]);
          setKinds((k) => {
            const n = { ...k };
            for (const [a, b] of Object.entries(e.kinds as Record<string, number>)) n[a] = (n[a] || 0) + b;
            return n;
          });
        } else if (e.kind === "error") setErr(e.text);
        return 0;
      },
      () => setDone(true)
    );
  };

  const share = tot.queries ? (100 * tot.yellow) / tot.queries : 0;
  const frac = tot.seq / tot.total;
  const off = st.loaded && !st.new.version;

  // sparkline
  const W = 560,
    H = 196,
    pad = { l: 44, r: 14, t: 14, b: 26 };
  const maxS = Math.max(30, ...pts.map((p) => p.s));
  const maxO = Math.max(800, ...pts.map((p) => p.queries));
  const x = (s: number) => pad.l + (s / maxS) * (W - pad.l - pad.r);
  const y = (v: number) => H - pad.b - (v / maxO) * (H - pad.t - pad.b);
  const line = (k: "ops" | "queries") => pts.map((p, i) => `${i ? "L" : "M"}${x(p.s).toFixed(1)},${y(p[k]).toFixed(1)}`).join(" ");
  const area = pts.length > 1 ? `${line("ops")} L${x(pts[pts.length - 1].s)},${y(0)} L${x(0)},${y(0)} Z` : "";
  const yTicks = useMemo(() => {
    const step = maxO > 2000 ? 1000 : maxO > 1000 ? 500 : 200;
    const out = [];
    for (let v = 0; v <= maxO; v += step) out.push(v);
    return out;
  }, [maxO]);

  const kindList = Object.entries(kinds).sort((a, b) => b[1] - a[1]).slice(0, 8);
  const kmax = kindList[0]?.[1] ?? 1;
  const R = 62,
    C = 2 * Math.PI * R;
  const O = data?.optimizer;
  const cur = data?.current;
  const curOps = cur ? Object.values(cur).reduce((a, b) => a + b.ops, 0) : 18017;
  const curSeq = cur ? Object.values(cur).reduce((a, b) => a + b.sequences, 0) : 300;

  return (
    <Section
      id="stress"
      num="06"
      eyebrow="Live demo · stress test on the latest release"
      title="Thirty seconds of adversarial load"
      lede={`A short live campaign on Qdrant 1.19.2: ${N_SEQ} fresh random sequences of 60 operations, every answer checked against the truth model, plus four metamorphic relations per sequence. The stress profile keeps the optimiser busy, so most queries hit Qdrant while it is reorganising itself.`}
    >
      <Reveal>
        <div className="row" style={{ gap: 14, marginBottom: 20 }}>
          <button className="btn" onClick={run} disabled={running || off}>
            {running ? <Spinner /> : null}
            Start the 30 s stress test
          </button>
          {ver && <span className="chip"><span className={"dot " + (running ? "blue" : "on")} />Qdrant {ver} · {running ? `${elapsed.toFixed(1)} s` : done ? `finished in ${tot.seconds} s` : ""}</span>}
        </div>
        {off && <Offline what="Qdrant 1.19.2 (port 6333)" />}

        <div className="stress-grid">
          <div className="panel corner panel-pad ring-panel">
            <svg viewBox="0 0 160 160" width="180" height="180">
              <circle cx="80" cy="80" r={R} fill="none" stroke="rgba(148,176,222,0.12)" strokeWidth="10" />
              <motion.circle
                cx="80"
                cy="80"
                r={R}
                fill="none"
                stroke="var(--blue)"
                strokeWidth="10"
                strokeLinecap="round"
                strokeDasharray={C}
                initial={false}
                animate={{ strokeDashoffset: C * (1 - frac) }}
                transition={{ duration: 0.8 }}
                transform="rotate(-90 80 80)"
              />
              <text x="80" y="80" textAnchor="middle" fill="#e8edf6" style={{ font: "600 32px var(--sans)" }}>
                {tot.seq}/{tot.total}
              </text>
              <text x="80" y="104" textAnchor="middle" fill="#8494ad" style={{ font: "400 12px var(--mono)" }}>
                sequences
              </text>
            </svg>
          </div>
          <div className="counters">
            <div className="panel corner panel-pad kpi">
              <div className="kpi-l">operations executed</div>
              <div className="kpi-v"><Num v={tot.ops} /></div>
            </div>
            <div className="panel corner panel-pad kpi">
              <div className="kpi-l">answers checked</div>
              <div className="kpi-v"><Num v={tot.queries} /></div>
            </div>
            <div className="panel corner panel-pad kpi">
              <div className="kpi-l">queries during optimisation</div>
              <div className="kpi-v" style={{ color: "var(--orange)" }}><Num v={share} decimals={0} suffix="%" /></div>
            </div>
            <div className="panel corner panel-pad kpi">
              <div className="kpi-l">metamorphic checks</div>
              <div className="kpi-v"><Num v={tot.mr} /></div>
            </div>
            <div className={"panel corner panel-pad kpi" + (tot.violations ? " bad" : "")}>
              <div className="kpi-l">violations</div>
              <div className="kpi-v" style={{ color: tot.violations ? "var(--red)" : tot.seq ? "var(--green)" : "var(--text)" }}><Num v={tot.violations} /></div>
            </div>
          </div>
        </div>

        <div className="stress-grid2">
          <div className="panel corner panel-pad">
            <div className="panel-title">
              <span>Cumulative work over time</span>
              <span className="legend" style={{ fontSize: 13 }}>
                <span><i style={{ background: "var(--blue)" }} />operations</span>
                <span><i style={{ background: "var(--orange)" }} />answers checked</span>
              </span>
            </div>
            <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} onMouseLeave={hide}>
              {yTicks.map((v) => (
                <g key={v}>
                  <line x1={pad.l} x2={W - pad.r} y1={y(v)} y2={y(v)} stroke="rgba(148,176,222,0.1)" />
                  <text x={pad.l - 8} y={y(v) + 4} textAnchor="end" className="chart-text" style={{ fontSize: 11 }}>
                    {v >= 1000 ? v / 1000 + "K" : v}
                  </text>
                </g>
              ))}
              {[0, 10, 20, 30, 40, 50, 60].filter((s) => s <= maxS).map((s) => (
                <text key={s} x={x(s)} y={H - 8} textAnchor="middle" className="chart-text" style={{ fontSize: 11 }}>
                  {s}s
                </text>
              ))}
              {area && <path d={area} fill="rgba(57,135,229,0.1)" />}
              <path d={line("queries")} fill="none" stroke="var(--orange)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
              <path d={line("ops")} fill="none" stroke="var(--blue)" strokeWidth="2" strokeLinejoin="round" strokeLinecap="round" />
              {pts.slice(1).map((p, i) => (
                <g key={i}>
                  <circle cx={x(p.s)} cy={y(p.ops)} r="4" fill="var(--blue)" stroke="#111827" strokeWidth="2" />
                  <circle cx={x(p.s)} cy={y(p.queries)} r="4" fill="var(--orange)" stroke="#111827" strokeWidth="2" />
                  <rect
                    x={x(p.s) - 10}
                    y={pad.t}
                    width="20"
                    height={H - pad.t - pad.b}
                    fill="transparent"
                    onMouseMove={(e) =>
                      show(e, <>
                        <div className="t-h">AFTER {p.s} S · SEQUENCE {i + 1}</div>
                        <div className="row"><span className="sw" style={{ background: "var(--blue)" }} />{fmt(p.ops)} operations</div>
                        <div className="row"><span className="sw" style={{ background: "var(--orange)" }} />{fmt(p.queries)} answers checked</div>
                      </>)
                    }
                  />
                </g>
              ))}
              {pts.length <= 1 && (
                <text x={W / 2} y={H / 2} textAnchor="middle" fill="#5f6e86" style={{ font: "400 13px var(--mono)" }}>
                  press start to stream live counts
                </text>
              )}
            </svg>
          </div>
          <div className="panel corner panel-pad">
            <div className="panel-title">
              <span>Operation mix so far</span>
              <span>{Object.values(kinds).reduce((a, b) => a + b, 0)} ops</span>
            </div>
            <div className="kinds">
              {kindList.length === 0 && <div className="mono small muted">upsert, delete, search, count, rebuild ...</div>}
              {kindList.map(([k, v]) => (
                <div key={k} className="krow">
                  <span className="mono small">{k}</span>
                  <div className="ktrack">
                    <motion.div className="kbar" initial={{ width: 0 }} animate={{ width: `${(100 * v) / kmax}%` }} transition={{ duration: 0.8 }} />
                  </div>
                  <span className="mono small" style={{ textAlign: "right" }}>{v}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
        {err && <div className="banner neutral" style={{ marginTop: 20 }}><div className="banner-tag">COULD NOT RUN</div><div className="banner-main" style={{ fontSize: 18 }}>{err}</div></div>}

        <div className="recorded">
          <div className="panel-title" style={{ marginBottom: 12 }}>Recorded on Qdrant 1.19.2 (full campaign)</div>
          <div className="rec-grid">
            <div><b>{fmt(curOps)}</b><span>operations in {curSeq} sequences, 3 distance metrics</span></div>
            <div><b>{O ? Math.round(O.share_queries_during_optimisation * 100) : 84}%</b><span>of queries ran during an optimisation</span></div>
            <div><b>{O ? O.cancelled : 17}</b><span>optimisations cancelled mid-flight, {O ? O.completed : 53} completed</span></div>
            <div><b>{data ? data.restart.restarts : 396}</b><span>crash restarts (SIGKILL), <em style={{ color: "var(--green)", fontStyle: "normal" }}>0 acknowledged writes lost</em></span></div>
          </div>
        </div>
      </Reveal>
      <Tip tip={tip} />
    </Section>
  );
}
