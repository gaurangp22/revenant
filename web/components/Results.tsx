"use client";
import { motion, useInView } from "framer-motion";
import { useRef } from "react";
import { cmpVer, useData, type Data } from "@/lib/data";
import { Reveal, Section, Tip, useTip } from "./ui";

/** Bar with a 4px rounded data end and a square baseline. */
function barUp(x: number, y: number, w: number, h: number, r = 4) {
  if (h <= 0) return `M${x},${y} h${w}`;
  r = Math.min(r, h, w / 2);
  return `M${x},${y + h} V${y + r} Q${x},${y} ${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h} Z`;
}

type TipFn = ReturnType<typeof useTip>;
export const TITLE: Record<string, string> = { D3: "An impossible filter returns data" };

function VersionsChart({ d, t }: { d: Data; t: TipFn }) {
  const ref = useRef<SVGSVGElement>(null);
  const inView = useInView(ref, { once: true, margin: "-80px" });
  const V = d.versions;
  const W = 1200,
    H = 470,
    m = { l: 58, r: 16, t: 128, b: 56 };
  const band = (W - m.l - m.r) / V.length;
  const bw = Math.min(24, band * 0.3);
  const y = (v: number) => H - m.b - (v / 100) * (H - m.t - m.b);
  const bx = (i: number) => m.l + i * band;
  const lastLE = (v: string) => V.reduce((a, x, i) => (cmpVer(x.server, v) <= 0 ? i : a), -1);
  const firstGE = (v: string) => V.findIndex((x) => cmpVer(x.server, v) >= 0);
  const spans = d.defects.map((df, k) => {
    const a = firstGE(df.from);
    const b = lastLE(df.to);
    return { ...df, a, b, row: k };
  });
  const affected = (i: number) => spans.filter((s) => i >= s.a && i <= s.b).map((s) => s.id);

  return (
    <svg ref={ref} viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} onMouseLeave={t.hide}>
      {[0, 25, 50, 75, 100].map((v) => (
        <g key={v}>
          <line x1={m.l} x2={W - m.r} y1={y(v)} y2={y(v)} stroke="rgba(148,176,222,0.1)" />
          <text x={m.l - 10} y={y(v) + 4} textAnchor="end" className="chart-text">
            {v}%
          </text>
        </g>
      ))}
      <text x={14} y={y(50)} transform={`rotate(-90 14 ${y(50)})`} textAnchor="middle" className="chart-text">
        sequences violating a contract
      </text>
      {/* defect spans */}
      {spans.map((s) => {
        const yy = 22 + s.row * 34;
        const x1 = bx(s.a) + 6;
        const x2 = s.status === "open" ? W - m.r - 4 : bx(s.b) + band - 6;
        const fixX = bx(s.b) + band;
        return (
          <g key={s.id}>
            <motion.rect
              x={x1}
              y={yy}
              height={6}
              rx={3}
              fill="var(--red)"
              initial={{ width: 0 }}
              animate={inView ? { width: x2 - x1 } : {}}
              transition={{ duration: 1.1, delay: 0.3 + s.row * 0.2, ease: [0.3, 0.7, 0.2, 1] }}
            />
            {s.status === "open" && <path d={`M${x2 - 2},${yy - 4} l10,7 l-10,7 z`} fill="var(--red)" opacity={inView ? 1 : 0} style={{ transition: "opacity .4s 1.4s" }} />}
            <text x={x1} y={yy + 24} fill="#e8edf6" style={{ font: "600 14px var(--sans)" }}>
              {s.id}
              <tspan fill="#b4c0d4" style={{ font: "400 13.5px var(--sans)" }}>
                {"  "}
                {TITLE[s.id] ?? s.title} · {s.from} to {s.to}
              </tspan>
            </text>
            {s.status !== "open" ? (
              <g transform={`translate(${fixX},${yy + 3})`} opacity={inView ? 1 : 0} style={{ transition: "opacity .4s 1.5s" }}>
                <line y1={m.t - yy - 12} y2={H - m.b - yy - 3} stroke="rgba(63,179,127,0.4)" strokeDasharray="3 4" />
                <circle r="7" fill="#0a0e17" stroke="var(--green)" strokeWidth="2" />
                <path d="M-3,0 l2,2.4 l4,-4.6" stroke="var(--green)" strokeWidth="1.8" fill="none" strokeLinecap="round" />
                <text x="12" y="4.5" fill="#8fe0bb" style={{ font: "500 12.5px var(--mono)" }}>
                  fixed {s.fixed}
                </text>
              </g>
            ) : (
              <text x={W - m.r - 16} y={yy + 24} textAnchor="end" fill="#ffb0b0" style={{ font: "500 12.5px var(--mono)" }}>
                still open in latest
              </text>
            )}
          </g>
        );
      })}
      {/* bars */}
      {V.map((v, i) => {
        const cx = bx(i) + band / 2;
        const x1 = cx - bw - 1,
          x2 = cx + 1;
        return (
          <g key={v.server}>
            <motion.path
              fill="var(--blue)"
              initial={{ d: barUp(x1, y(0), bw, 0) }}
              animate={inView ? { d: barUp(x1, y(v.all), bw, y(0) - y(v.all)) } : {}}
              transition={{ duration: 0.9, delay: 0.1 + i * 0.05, ease: [0.3, 0.7, 0.2, 1] }}
            />
            <motion.path
              fill="var(--orange)"
              initial={{ d: barUp(x2, y(0), bw, 0) }}
              animate={inView ? { d: barUp(x2, y(v.no_rebuild), bw, y(0) - y(v.no_rebuild)) } : {}}
              transition={{ duration: 0.9, delay: 0.2 + i * 0.05, ease: [0.3, 0.7, 0.2, 1] }}
            />
            {v.all === 0 && (
              <text x={cx} y={y(0) - 10} textAnchor="middle" fill="#8fe0bb" style={{ font: "500 12px var(--mono)" }}>
                0
              </text>
            )}
            <text x={cx} y={H - m.b + 22} textAnchor="middle" className="chart-text" style={{ fill: "#b4c0d4" }}>
              {v.server}
            </text>
            <rect
              x={bx(i)}
              y={m.t - 10}
              width={band}
              height={H - m.t - m.b + 10}
              fill="transparent"
              className="hover-band"
              onMouseMove={(e) =>
                t.show(
                  e,
                  <>
                    <div className="t-h">QDRANT {v.server} · client {v.client}</div>
                    <div className="row">
                      <span className="sw" style={{ background: "var(--blue)" }} />
                      all operations: <b>{v.all}%</b> ({v.all_n}/40)
                    </div>
                    <div className="row">
                      <span className="sw" style={{ background: "var(--orange)" }} />
                      without index rebuild: <b>{v.no_rebuild}%</b> ({v.no_rebuild_n}/40)
                    </div>
                    <div style={{ marginTop: 4, color: "var(--muted)" }}>affected by: {affected(i).join(", ") || "none"}</div>
                  </>
                )
              }
            />
          </g>
        );
      })}
      <line x1={m.l} x2={W - m.r} y1={y(0)} y2={y(0)} stroke="rgba(148,176,222,0.35)" />
      <text x={W - m.r} y={H - 8} textAnchor="end" className="chart-text">
        Qdrant server release (40 sequences each)
      </text>
    </svg>
  );
}

function AblationChart({ d, t }: { d: Data; t: TipFn }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-60px" });
  return (
    <div ref={ref} className="abl">
      {d.ablation.map((a, i) => {
        const pct = (100 * a.violating) / a.sequences;
        return (
          <div
            key={a.config}
            className="abl-row"
            onMouseMove={(e) =>
              t.show(
                e,
                <>
                  <div className="t-h">{a.label.toUpperCase()}</div>
                  <div>
                    {a.violating} of {a.sequences} sequences exposed D1 on Qdrant 1.19.0
                  </div>
                </>
              )
            }
            onMouseLeave={t.hide}
          >
            <div className="abl-label" style={{ fontWeight: i === 0 ? 600 : 400, color: i === 0 ? "var(--text)" : "var(--text-2)" }}>
              {a.label}
            </div>
            <div className="abl-track">
              {a.violating > 0 ? (
                <motion.div
                  className="abl-bar"
                  initial={{ width: 0 }}
                  animate={inView ? { width: `${pct}%` } : {}}
                  transition={{ duration: 0.9, delay: i * 0.08, ease: [0.3, 0.7, 0.2, 1] }}
                />
              ) : (
                <motion.div className="abl-miss" initial={{ opacity: 0 }} animate={inView ? { opacity: 1 } : {}} transition={{ delay: 0.4 + i * 0.08 }}>
                  <svg width="14" height="14" viewBox="0 0 14 14">
                    <path d="M3 3l8 8M11 3l-8 8" stroke="var(--red)" strokeWidth="2" strokeLinecap="round" />
                  </svg>
                  0/40 missed
                </motion.div>
              )}
            </div>
            <div className="abl-val mono">{a.violating > 0 ? `${a.violating}/40` : ""}</div>
          </div>
        );
      })}
    </div>
  );
}

const HEAT = ["rgba(148,176,222,0.06)", "#1b3a63", "#285d9f", "#3987e5"];

function Heatmap({ d, t }: { d: Data; t: TipFn }) {
  const ref = useRef<HTMLDivElement>(null);
  const inView = useInView(ref, { once: true, margin: "-60px" });
  const F = d.faults;
  return (
    <div ref={ref} className="heat" style={{ gridTemplateColumns: `230px repeat(${F.names.length}, minmax(0, 1fr)) 76px` }}>
      <div />
      {F.names.map((n, j) => (
        <div key={n} className="heat-col" onMouseMove={(e) => t.show(e, <><div className="t-h">{n}</div><div>{F.long[j].split("_").slice(1).join(" ")}</div></>)} onMouseLeave={t.hide}>
          {n}
        </div>
      ))}
      <div className="heat-col" style={{ textAlign: "right" }}>runs</div>
      {F.configs.map((c, i) => {
        const tot = F.matrix[i].reduce((a, b) => a + b, 0);
        return [
          <div key={c} className="heat-row" style={{ fontWeight: i === 0 ? 600 : 400, color: i === 0 ? "var(--text)" : "var(--text-2)" }}>
            {c}
          </div>,
          ...F.matrix[i].map((v, j) => (
            <motion.div
              key={c + j}
              className="heat-cell"
              style={{ background: HEAT[v], color: v >= 2 ? "#fff" : v === 1 ? "#cfe2fb" : "#5f6e86" }}
              initial={{ opacity: 0, scale: 0.6 }}
              animate={inView ? { opacity: 1, scale: 1 } : {}}
              transition={{ delay: 0.03 * (i * 4 + j), duration: 0.35 }}
              onMouseMove={(e) =>
                t.show(
                  e,
                  <>
                    <div className="t-h">{F.names[j]} · {c.toUpperCase()}</div>
                    <div>{F.long[j].split("_").slice(1).join(" ")}</div>
                    <div style={{ marginTop: 4 }}>
                      detected in <b>{v} of {F.runs_per_cell}</b> runs
                    </div>
                  </>
                )
              }
              onMouseLeave={t.hide}
            >
              {v}
            </motion.div>
          )),
          <div key={c + "t"} className="heat-tot mono" style={{ color: tot === 42 ? "var(--green)" : tot === 0 ? "var(--red)" : "var(--text-2)" }}>
            {tot}/42
          </div>,
        ];
      })}
    </div>
  );
}

function ShrinkChart({ d, t }: { d: Data; t: TipFn }) {
  const ref = useRef<SVGSVGElement>(null);
  const inView = useInView(ref, { once: true, margin: "-60px" });
  const faults = d.faults.names;
  const by: Record<string, { from: number; to: number }[]> = {};
  d.seeded_shrink.forEach((s) => (by[s.fault] ||= []).push(s));
  const W = 620,
    rowH = 25,
    m = { l: 52, r: 20, t: 16, b: 40 };
  const H = m.t + (faults.length + 1.4) * rowH + m.b;
  const maxX = 42;
  const x = (v: number) => m.l + (v / maxX) * (W - m.l - m.r);
  const realY = m.t + faults.length * rowH + rowH * 0.9;
  return (
    <svg ref={ref} viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto" }} onMouseLeave={t.hide}>
      {[0, 10, 20, 30, 40].map((v) => (
        <g key={v}>
          <line x1={x(v)} x2={x(v)} y1={m.t - 6} y2={H - m.b} stroke="rgba(148,176,222,0.1)" />
          <text x={x(v)} y={H - m.b + 18} textAnchor="middle" className="chart-text">
            {v}
          </text>
        </g>
      ))}
      <text x={W - m.r} y={H - 6} textAnchor="end" className="chart-text">
        operations in the failing sequence
      </text>
      {faults.map((f, i) => {
        const runs = by[f] || [];
        const yy = m.t + i * rowH + rowH / 2;
        const from = Math.max(...runs.map((r) => r.from));
        const min = Math.min(...runs.map((r) => r.to));
        return (
          <g
            key={f}
            onMouseMove={(e) =>
              t.show(
                e,
                <>
                  <div className="t-h">{f} · {d.faults.long[i].split("_").slice(1).join(" ")}</div>
                  {runs.map((r, k) => (
                    <div key={k}>
                      run {k + 1}: {r.from} to <b>{r.to}</b> operations
                    </div>
                  ))}
                </>
              )
            }
          >
            <rect x={0} y={yy - rowH / 2} width={W} height={rowH} fill="transparent" />
            <text x={m.l - 12} y={yy + 4} textAnchor="end" className="chart-text" style={{ fill: "#b4c0d4" }}>
              {f}
            </text>
            <motion.line
              y1={yy}
              y2={yy}
              x1={x(from)}
              stroke="rgba(148,176,222,0.35)"
              strokeWidth="2"
              initial={{ x2: x(from) }}
              animate={inView ? { x2: x(min) } : {}}
              transition={{ duration: 1.1, delay: 0.2 + i * 0.05, ease: [0.3, 0.7, 0.2, 1] }}
            />
            <circle cx={x(from)} cy={yy} r="5" fill="var(--orange)" stroke="#111827" strokeWidth="2" />
            {runs.map((r, k) => (
              <motion.circle
                key={k}
                cy={yy}
                r="5"
                fill="var(--blue)"
                stroke="#111827"
                strokeWidth="2"
                initial={{ cx: x(r.from), opacity: 0 }}
                animate={inView ? { cx: x(r.to), opacity: 1 } : {}}
                transition={{ duration: 1.1, delay: 0.2 + i * 0.05 + k * 0.08, ease: [0.3, 0.7, 0.2, 1] }}
              />
            ))}
          </g>
        );
      })}
      <line x1={m.l - 40} x2={W - m.r} y1={realY - rowH * 0.62} y2={realY - rowH * 0.62} stroke="rgba(148,176,222,0.16)" />
      <text x={m.l - 12} y={realY + 4} textAnchor="end" className="chart-text" style={{ fill: "#b4c0d4" }}>
        real
      </text>
      {d.real_shrink_lengths.map((v, k) => (
        <motion.circle
          key={k}
          cx={x(v)}
          cy={realY + ((k % 3) - 1) * 5}
          r="4.5"
          fill="var(--blue)"
          stroke="#111827"
          strokeWidth="2"
          initial={{ opacity: 0 }}
          animate={inView ? { opacity: 1 } : {}}
          transition={{ delay: 1.2 + k * 0.03 }}
          onMouseMove={(e) => t.show(e, <><div className="t-h">REAL QDRANT FAILURE</div><div>shrunk to <b>{v}</b> operations</div></>)}
        />
      ))}
    </svg>
  );
}

export default function Results() {
  const d = useData();
  const tip = useTip();
  const sh = d?.seeded_shrink ?? [];
  const sorted = sh.map((s) => s.to).sort((a, b) => a - b);
  const med = sorted.length ? sorted[Math.floor(sorted.length / 2)] : 3;
  return (
    <Section
      id="results"
      num="07"
      eyebrow="Results"
      title="What the experiments show"
      lede="Every number here is read from the result files of the paper. Hover any bar, cell or dot for the exact values."
    >
      {!d ? (
        <div className="panel panel-pad muted">Loading results ...</div>
      ) : (
        <div className="stack" style={{ gap: 24 }}>
          <Reveal className="panel corner panel-pad">
            <div className="chart-head">
              <div>
                <h3>Twelve Qdrant releases, 40 random sequences each</h3>
                <p className="small muted" style={{ margin: "6px 0 0" }}>
                  Share of sequences that break a contract. Without index-rebuild operations only D2 is reachable, and it
                  disappears exactly at its fix. With them, D1 shows up on every release until 1.19.1.
                </p>
              </div>
              <div className="legend">
                <span>
                  <i style={{ background: "var(--blue)" }} />
                  all operations
                </span>
                <span>
                  <i style={{ background: "var(--orange)" }} />
                  without index rebuild
                </span>
                <span>
                  <i style={{ background: "var(--red)", height: 5, borderRadius: 3 }} />
                  defect lifetime
                </span>
              </div>
            </div>
            <VersionsChart d={d} t={tip} />
          </Reveal>

          <div className="grid-2" style={{ alignItems: "stretch" }}>
            <Reveal className="panel corner panel-pad">
              <div className="chart-head">
                <div>
                  <h3>Ablation on Qdrant 1.19.0</h3>
                  <p className="small muted" style={{ margin: "6px 0 0" }}>
                    Sequences (of 40) that expose D1 when one ingredient is removed. Crash oracles alone see nothing: the bug
                    never raises an error.
                  </p>
                </div>
              </div>
              <AblationChart d={d} t={tip} />
            </Reveal>
            <Reveal className="panel corner panel-pad" delay={0.08}>
              <div className="chart-head">
                <div>
                  <h3>Shrinking: from about 40 operations to 2 to 6</h3>
                  <p className="small muted" style={{ margin: "6px 0 0" }}>
                    Each planted fault, 3 runs. Median reproducer: {med} operations.
                  </p>
                </div>
                <div className="legend">
                  <span>
                    <i style={{ background: "var(--orange)", borderRadius: "50%" }} />
                    generated
                  </span>
                  <span>
                    <i style={{ background: "var(--blue)", borderRadius: "50%" }} />
                    after ddmin
                  </span>
                </div>
              </div>
              <ShrinkChart d={d} t={tip} />
            </Reveal>
          </div>

          <Reveal className="panel corner panel-pad">
            <div className="chart-head">
              <div>
                <h3>14 planted faults × 4 testing approaches</h3>
                <p className="small muted" style={{ margin: "6px 0 0" }}>
                  Runs (of 3) in which each approach detected each fault. Only VecContract finds all of them; random API calls with a
                  crash oracle find none.
                </p>
              </div>
              <div className="legend">
                {HEAT.map((c, i) => (
                  <span key={i}>
                    <i style={{ background: c, border: i === 0 ? "1px solid var(--border-strong)" : "none" }} />
                    {i} of 3
                  </span>
                ))}
              </div>
            </div>
            <Heatmap d={d} t={tip} />
          </Reveal>
        </div>
      )}
      <Tip tip={tip.tip} />
    </Section>
  );
}
