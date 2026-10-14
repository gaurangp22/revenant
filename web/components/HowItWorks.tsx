"use client";
import { motion, useInView } from "framer-motion";
import { useEffect, useRef, useState } from "react";
import { Reveal, Section } from "./ui";

export const ORACLES: [string, string, string][] = [
  ["O1", "phantom point", "a result holds a point that does not exist"],
  ["O2", "filter soundness", "a result holds a point that fails the filter"],
  ["O3", "completeness", "scroll or retrieve misses a matching point"],
  ["O4", "count", "count differs from the matching points"],
  ["O5", "exact top-k", "exact search differs from brute force"],
  ["O6", "score fidelity", "a score differs from the true distance"],
  ["O7", "payload fidelity", "a payload differs from the stored one"],
  ["O8", "vector fidelity", "a vector differs from the stored one"],
  ["O9", "ordering", "results not sorted by score, or duplicated"],
  ["E1", "unexpected error", "a valid operation raised an error"],
];
export const MRS: [string, string, string][] = [
  ["MR1", "idempotence", "repeating every write changes nothing"],
  ["MR2", "order", "commuting writes can be swapped"],
  ["MR3", "equivalent filter", "equivalent filters give equal answers"],
  ["MR4", "fresh reload", "a fresh copy answers like the mutated one"],
  ["MR5", "index transparency", "payload indexes never change answers"],
];

const OPS: { op: string; oracle: string }[] = [
  { op: "upsert", oracle: "E1" },
  { op: "search", oracle: "O5" },
  { op: "delete", oracle: "E1" },
  { op: "count", oracle: "O4" },
  { op: "rebuild", oracle: "E1" },
  { op: "scroll", oracle: "O3" },
  { op: "set_payload", oracle: "E1" },
  { op: "search", oracle: "O6" },
  { op: "retrieve", oracle: "O8" },
  { op: "delete_filter", oracle: "E1" },
  { op: "search", oracle: "O9" },
  { op: "scroll", oracle: "O1" },
];
const OPT = ["idle", "indexing", "merge", "vacuum", "indexing", "idle"];

const P = {
  gq: "M222 205 C 262 205, 262 160, 302 160",
  gt: "M222 245 C 262 245, 262 300, 302 300",
  qj: "M538 160 C 590 160, 590 205, 642 205",
  tj: "M538 300 C 590 300, 590 245, 642 245",
  jp: "M858 200 C 900 200, 900 110, 942 110",
  js: "M858 240 C 900 240, 900 285, 942 285",
  sb: "M1042 320 L 1042 360",
};

function Node({ x, y, w, h, title, sub, accent, children }: { x: number; y: number; w: number; h: number; title: string; sub: string; accent?: string; children?: React.ReactNode }){
  return (
    <g transform={`translate(${x},${y})`}>
      <rect width={w} height={h} rx="12" fill="rgba(13,20,34,0.92)" stroke={accent ?? "rgba(148,176,222,0.32)"} strokeWidth="1.2" />
      <text x="18" y="30" fill="#e8edf6" style={{ font: "600 17px var(--sans)" }}>
        {title}
      </text>
      <text x="18" y="52" fill="#8494ad" style={{ font: "400 13px var(--mono)" }}>
        {sub}
      </text>
      {children}
    </g>
  );
}

type Tok = { el: SVGGElement; path: SVGPathElement; len: number; t0: number; dur: number; done?: () => void };

export default function HowItWorks() {
  const svgRef = useRef<SVGSVGElement>(null);
  const layer = useRef<SVGGElement>(null);
  const paths = useRef<Record<string, SVGPathElement | null>>({});
  const inView = useInView(svgRef, { margin: "-100px" });
  const [judge, setJudge] = useState<{ state: "idle" | "ok" | "bad"; oracle: string }>({ state: "idle", oracle: "" });
  const [pass, setPass] = useState(0);
  const [bugs, setBugs] = useState(0);
  const [shrinkN, setShrinkN] = useState<number | null>(null);
  const [opt, setOpt] = useState(0);
  const [lastOp, setLastOp] = useState("");

  useEffect(() => {
    if (!inView) return;
    const toks: Tok[] = [];
    const timers: ReturnType<typeof setTimeout>[] = [];
    const later = (ms: number, f: () => void) => timers.push(setTimeout(f, ms));
    const NS = "http://www.w3.org/2000/svg";
    const mk = (label: string, kind: "op" | "ans" | "ok" | "bad") => {
      const g = document.createElementNS(NS, "g");
      if (kind === "op" || kind === "bad") {
        const w = label.length * 7.6 + 18;
        const r = document.createElementNS(NS, "rect");
        r.setAttribute("x", String(-w / 2));
        r.setAttribute("y", "-11");
        r.setAttribute("width", String(w));
        r.setAttribute("height", "22");
        r.setAttribute("rx", "6");
        r.setAttribute("fill", kind === "bad" ? "#3a1518" : "#0f2440");
        r.setAttribute("stroke", kind === "bad" ? "#e66767" : "#3987e5");
        r.setAttribute("stroke-width", "1.2");
        const t = document.createElementNS(NS, "text");
        t.textContent = label;
        t.setAttribute("text-anchor", "middle");
        t.setAttribute("y", "4.5");
        t.setAttribute("fill", kind === "bad" ? "#ffc4c4" : "#cfe2fb");
        t.setAttribute("style", "font: 500 12.5px var(--mono)");
        g.append(r, t);
      } else {
        const c = document.createElementNS(NS, "circle");
        c.setAttribute("r", kind === "ans" ? "5" : "6");
        c.setAttribute("fill", kind === "ok" ? "#3fb37f" : "#3987e5");
        c.setAttribute("stroke", "#0a0e17");
        c.setAttribute("stroke-width", "2");
        g.append(c);
      }
      layer.current?.appendChild(g);
      return g;
    };
    const send = (pathKey: keyof typeof P, label: string, kind: "op" | "ans" | "ok" | "bad", dur: number, done?: () => void) => {
      const path = paths.current[pathKey];
      if (!path) return;
      toks.push({ el: mk(label, kind), path, len: path.getTotalLength(), t0: performance.now(), dur, done });
    };
    let raf = 0;
    const frame = (now: number) => {
      raf = requestAnimationFrame(frame);
      for (let i = toks.length - 1; i >= 0; i--) {
        const k = toks[i];
        const p = Math.min(1, (now - k.t0) / k.dur);
        const e = p < 0.5 ? 2 * p * p : 1 - Math.pow(-2 * p + 2, 2) / 2;
        const pt = k.path.getPointAtLength(e * k.len);
        k.el.setAttribute("transform", `translate(${pt.x},${pt.y})`);
        k.el.style.opacity = String(p > 0.92 ? (1 - p) / 0.08 : Math.min(1, p / 0.08));
        if (p >= 1) {
          k.el.remove();
          toks.splice(i, 1);
          k.done?.();
        }
      }
    };
    raf = requestAnimationFrame(frame);

    let n = 0;
    const cycle = () => {
      const o = OPS[n % OPS.length];
      const isBug = n % OPS.length === OPS.length - 1;
      n++;
      setLastOp(o.op);
      let arrived = 0;
      const both = () => {
        if (++arrived < 2) return;
        let back = 0;
        const judged = () => {
          if (++back < 2) return;
          if (isBug) {
            setJudge({ state: "bad", oracle: "O1" });
            send("js", "violation", "bad", 1100, () => {
              setShrinkN(40);
              later(450, () => setShrinkN(13));
              later(900, () => setShrinkN(6));
              later(1350, () => {
                setShrinkN(6);
                send("sb", "6 ops", "bad", 700, () => {
                  setBugs((b) => b + 1);
                  later(1400, () => setShrinkN(null));
                });
              });
            });
            later(1900, () => setJudge({ state: "idle", oracle: "" }));
          } else {
            setJudge({ state: "ok", oracle: o.oracle });
            send("jp", "", "ok", 900, () => setPass((x) => x + 1));
            later(900, () => setJudge({ state: "idle", oracle: "" }));
          }
        };
        send("qj", "", "ans", 900, judged);
        send("tj", "", "ans", 900, judged);
      };
      send("gq", o.op, "op", 1300, both);
      send("gt", o.op, "op", 1300, both);
      later(isBug ? 4200 : 1500, cycle);
    };
    cycle();
    const ot = setInterval(() => setOpt((x) => x + 1), 2300);
    return () => {
      cancelAnimationFrame(raf);
      timers.forEach(clearTimeout);
      clearInterval(ot);
      toks.forEach((t) => t.el.remove());
    };
  }, [inView]);

  const optState = OPT[opt % OPT.length];
  const jColor = judge.state === "bad" ? "var(--red)" : judge.state === "ok" ? "var(--green)" : "var(--border-strong)";


  return (
    <Section
      id="how"
      num="01"
      eyebrow="How it works"
      title="Two systems, one sequence, and a strict judge"
      lede="A generator writes random but valid operation sequences. Each operation goes to the real Qdrant server and to a brute-force truth model. The judge compares every answer against contracts that do not depend on approximation, so any mismatch is a real bug. A stress profile keeps Qdrant busy reorganising itself in the background, which is exactly where the bugs hide."
    >
      <Reveal>
        <div className="panel corner" style={{ padding: "18px 18px 8px" }}>
          <svg ref={svgRef} viewBox="0 0 1200 430" style={{ width: "100%", height: "auto", display: "block" }}>
            <defs>
              <marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0 0L10 5L0 10z" fill="rgba(148,176,222,0.5)" />
              </marker>
              <marker id="arr-r" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0 0L10 5L0 10z" fill="rgba(230,103,103,0.7)" />
              </marker>
              <pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
                <line x1="0" y1="0" x2="0" y2="6" stroke="rgba(217,89,38,0.25)" strokeWidth="2" />
              </pattern>
            </defs>
            {/* wires */}
            {(Object.keys(P) as (keyof typeof P)[]).map((k) => (
              <path
                key={k}
                ref={(el) => {
                  paths.current[k] = el;
                }}
                d={P[k]}
                fill="none"
                stroke={k === "js" || k === "sb" ? "rgba(230,103,103,0.45)" : "rgba(148,176,222,0.32)"}
                strokeWidth="1.5"
                markerEnd={k === "js" || k === "sb" ? "url(#arr-r)" : "url(#arr)"}
              />
            ))}
            <path d="M420 86 L 420 112" stroke="rgba(217,89,38,0.7)" strokeWidth="1.5" strokeDasharray="4 4" className="flow-dash" markerEnd="url(#arr)" />

            <Node x={22} y={170} w={200} h={110} title="Generator" sub="stateful, valid ops">
              <text x="18" y="84" fill="#b4c0d4" style={{ font: "400 13px var(--mono)" }}>
                next: <tspan fill="#8fb8ee">{lastOp || "upsert"}</tspan>
              </text>
            </Node>
            <g transform="translate(300,22)">
              <rect width="240" height="64" rx="12" fill="url(#hatch)" stroke="rgba(217,89,38,0.55)" strokeWidth="1.2" />
              <text x="18" y="27" fill="#e8edf6" style={{ font: "600 15px var(--sans)" }}>
                Stress profile
              </text>
              <text x="18" y="48" fill="#d6b3a3" style={{ font: "400 12.5px var(--mono)" }}>
                forces vacuum, merge, rebuild
              </text>
            </g>
            <Node x={302} y={114} w={236} h={96} title="Qdrant server" sub="system under test" accent="rgba(57,135,229,0.6)">
              <g transform="translate(18,66)">
                <circle cx="5" cy="5" r="5" fill={optState === "idle" ? "#3fb37f" : "#d95926"} />
                <text x="18" y="9.5" fill="#b4c0d4" style={{ font: "400 13px var(--mono)" }}>
                  optimiser: {optState}
                </text>
              </g>
              {optState !== "idle" && (
                <g transform="translate(206,30)">
                  <g className="spin">
                    <circle r="11" fill="none" stroke="#d95926" strokeWidth="2" strokeDasharray="5 4" />
                  </g>
                </g>
              )}
            </Node>
            <Node x={302} y={254} w={236} h={96} title="Truth model" sub="brute force, in memory" accent="rgba(63,179,127,0.5)">
              <text x="18" y="78" fill="#b4c0d4" style={{ font: "400 13px var(--mono)" }}>
                exact answers, no index
              </text>
            </Node>
            <g transform="translate(642,150)">
              <motion.rect width="216" height="150" rx="12" fill="rgba(13,20,34,0.92)" strokeWidth="1.6" animate={{ stroke: jColor }} transition={{ duration: 0.25 }} />
              <text x="18" y="30" fill="#e8edf6" style={{ font: "600 17px var(--sans)" }}>
                Judge
              </text>
              <text x="18" y="52" fill="#8494ad" style={{ font: "400 13px var(--mono)" }}>
                oracles + relations
              </text>
              {[...ORACLES, ...MRS].map(([id], i) => {
                const lit = judge.oracle === id;
                const col = i % 5;
                const row = Math.floor(i / 5);
                return (
                  <g key={id} transform={`translate(${18 + col * 37},${70 + row * 24})`}>
                    <rect width="33" height="18" rx="4" fill={lit ? (judge.state === "bad" ? "#e66767" : "#3fb37f") : "rgba(148,176,222,0.08)"} style={{ transition: "fill .25s" }} />
                    <text x="16.5" y="13" textAnchor="middle" fill={lit ? "#0a0e17" : "#8494ad"} style={{ font: "600 11px var(--sans)" }}>
                      {id}
                    </text>
                  </g>
                );
              })}
            </g>
            <Node x={942} y={66} w={200} h={88} title="Contract holds" sub="answers agree" accent="rgba(63,179,127,0.5)">
              <text x="182" y="30" textAnchor="end" fill="#3fb37f" style={{ font: "600 20px var(--mono)" }}>
                {pass}
              </text>
            </Node>
            <Node x={942} y={232} w={200} h={88} title="Shrinker" sub="delta debugging" accent="rgba(230,103,103,0.45)">
              <text x="18" y="76" fill={shrinkN ? "#ffc4c4" : "#5f6e86"} style={{ font: "500 13px var(--mono)" }}>
                {shrinkN ? `ddmin: 40 to ${shrinkN} ops` : "waiting"}
              </text>
            </Node>
            <g transform="translate(942,362)">
              <rect width="200" height="56" rx="12" fill="rgba(58,21,24,0.6)" stroke="rgba(230,103,103,0.6)" strokeWidth="1.2" />
              <text x="18" y="24" fill="#ffd0d0" style={{ font: "600 15px var(--sans)" }}>
                Bug report
              </text>
              <text x="18" y="44" fill="#d9a3a3" style={{ font: "400 12.5px var(--mono)" }}>
                self-checking .py
              </text>
              <text x="182" y="36" textAnchor="end" fill="#e66767" style={{ font: "600 20px var(--mono)" }}>
                {bugs}
              </text>
            </g>
            <text x="22" y="410" fill="#5f6e86" style={{ font: "400 12.5px var(--mono)" }}>
              animation: one token = one operation, sent to both systems; answers meet at the judge
            </text>
          </svg>
        </div>
      </Reveal>

      <div className="how-grid">
        <Reveal className="panel panel-pad corner" delay={0.05}>
          <div className="panel-title">Exact oracles · checked on every answer</div>
          <div className="oracle-list">
            {ORACLES.map(([id, name, d]) => (
              <div key={id} className={"oracle" + (judge.oracle === id ? (judge.state === "bad" ? " bad" : " lit") : "")}>
                <span className="oid">{id}</span>
                <span className="oname">{name}</span>
                <span className="odesc">{d}</span>
              </div>
            ))}
          </div>
          <div className="panel-title" style={{ marginTop: 22 }}>
            Metamorphic relations · the database against itself
          </div>
          <div className="oracle-list">
            {MRS.map(([id, name, d]) => (
              <div key={id} className="oracle mr">
                <span className="oid">{id}</span>
                <span className="oname">{name}</span>
                <span className="odesc">{d}</span>
              </div>
            ))}
          </div>
        </Reveal>
        <Reveal className="panel panel-pad corner formal" delay={0.12}>
          <div className="panel-title">Formal definitions</div>
          <div className="small muted" style={{ marginTop: -8, marginBottom: 14 }}>
            <i className="mi">M</i> truth model, <i className="mi">R</i> result, <i className="mi">φ</i> filter, <i className="mi">q</i> query vector
          </div>
          <div className="math">
            <div className="eq">
              <span className="tag">O1</span>
              <span>
                <i>ids</i>(<i>R</i>) <span className="op">⊆</span> <i>live</i>(<i>M</i>)
              </span>
            </div>
            <div className="eq">
              <span className="tag">O2</span>
              <span>
                <span className="op">∀</span> <i>p</i> <span className="op">∈</span> <i>R</i> : <i>φ</i>(<i>p</i>)
              </span>
            </div>
            <div className="eq">
              <span className="tag">O3</span>
              <span>
                {"{"} <i>p</i> <span className="op">∈</span> <i>M</i> : <i>φ</i>(<i>p</i>) {"}"} <span className="op">⊆</span> <i>ids</i>(<i>R</i>)
              </span>
            </div>
            <div className="eq">
              <span className="tag">O4</span>
              <span>
                <i>count</i>(<i>φ</i>) = <span className="op">|</span>
                {"{"} <i>p</i> <span className="op">∈</span> <i>M</i> : <i>φ</i>(<i>p</i>) {"}"}
                <span className="op">|</span>
              </span>
            </div>
            <div className="eq">
              <span className="tag">O5</span>
              <span>
                <i>sort</i>(<i>s</i>
                <sub>R</sub>) <span className="op">≈</span> <i>sort</i>(<i>s</i>
                <sub>M</sub>
                <sup>k</sup>), &nbsp;<span className="op">|</span>
                <i>a</i> <span className="op">−</span> <i>b</i>
                <span className="op">|</span> <span className="op">≤</span> 10<sup>−3</sup> + 10<sup>−4</sup>
                <span className="op">|</span>
                <i>b</i>
                <span className="op">|</span>
              </span>
            </div>
            <div className="eq">
              <span className="tag">O6</span>
              <span>
                <span className="op">∀</span> (<i>p</i>, <i>s</i>) <span className="op">∈</span> <i>R</i> : <i>s</i> <span className="op">≈</span> <i>dist</i>(<i>q</i>, <i>v</i>
                <sub>p</sub>)
              </span>
            </div>
            <div className="eq">
              <span className="tag">O9</span>
              <span>
                <i>s</i>
                <sub>1</sub> <span className="op">≥</span> <i>s</i>
                <sub>2</sub> <span className="op">≥</span> <span className="op">…</span> <span className="op">≥</span> <i>s</i>
                <sub>k</sub>
              </span>
            </div>
            <div className="eq">
              <span className="tag">MR4</span>
              <span>
                <i>Q</i>(<i>D</i>) = <i>Q</i>(<i>fresh</i>(<i>D</i>))
              </span>
            </div>
            <div className="eq">
              <span className="tag">MR5</span>
              <span>
                <i>Q</i>(<i>D</i>) = <i>Q</i>(<i>D</i> + <i>payload indexes</i>)
              </span>
            </div>
          </div>
          <p className="small muted" style={{ marginTop: 16, marginBottom: 0 }}>
            Approximate search (HNSW) is only allowed to be approximate. Everything above must hold exactly, so a single
            mismatch is a bug, never noise.
          </p>
        </Reveal>
      </div>
    </Section>
  );
}
