import { wilson, pct } from "@/lib/stats";

export const C = {
  ink: "#1a1a1a",
  ink2: "#4a4a48",
  ink3: "#7c7a74",
  rule: "#d9d5cb",
  soft: "#ece9e1",
  accent: "#1f4e79",
  accentL: "#8fb0cf",
  red: "#b03a2e",
  redL: "#e7b3ac",
  amber: "#b7791f",
  amberL: "#ecd3a6",
  green: "#2e7d4f",
  greenL: "#b9dbc6",
};

/* ------------------------------------------------------------------ */
/* Horizontal rate chart: one row per item, bar to k/n, Wilson 95% CI */
/* ------------------------------------------------------------------ */
export type RateRow = { label: string; sub?: string; k: number; n: number; color?: string; emph?: boolean };

export function RateChart({ rows, width = 1000, labelW = 270, rowH = 30, ticks = [0, 0.25, 0.5, 0.75, 1] }: { rows: RateRow[]; width?: number; labelW?: number; rowH?: number; ticks?: number[] }) {
  const padR = 92;
  const top = 8;
  const plotW = width - labelW - padR;
  const h = top + rows.length * rowH + 30;
  const x = (v: number) => labelW + v * plotW;
  return (
    <svg viewBox={`0 0 ${width} ${h}`} role="img">
      {ticks.map((t) => (
        <g key={t}>
          <line x1={x(t)} x2={x(t)} y1={top - 2} y2={top + rows.length * rowH} stroke={t === 0 ? C.ink3 : C.soft} strokeWidth={t === 0 ? 1 : 1} />
          <text x={x(t)} y={top + rows.length * rowH + 18} fontSize={11} textAnchor="middle" className="mono" fill={C.ink3}>
            {pct(t)}
          </text>
        </g>
      ))}
      {rows.map((r, i) => {
        const y = top + i * rowH;
        const p = r.n ? r.k / r.n : 0;
        const [lo, hi] = wilson(r.k, r.n);
        const col = r.color ?? C.accent;
        const cy = y + rowH / 2;
        return (
          <g key={r.label + i}>
            <text x={labelW - 12} y={cy + (r.sub ? -3 : 4)} fontSize={13} textAnchor="end" fill={C.ink} fontWeight={r.emph ? 600 : 400}>
              {r.label}
            </text>
            {r.sub && (
              <text x={labelW - 12} y={cy + 12} fontSize={10.5} textAnchor="end" fill={C.ink3} className="mono">
                {r.sub}
              </text>
            )}
            <rect x={x(0)} y={cy - 7} width={Math.max(0, x(p) - x(0))} height={14} fill={col} opacity={0.85} />
            <line x1={x(lo)} x2={x(hi)} y1={cy} y2={cy} stroke={C.ink} strokeWidth={1.2} />
            <line x1={x(lo)} x2={x(lo)} y1={cy - 5} y2={cy + 5} stroke={C.ink} strokeWidth={1.2} />
            <line x1={x(hi)} x2={x(hi)} y1={cy - 5} y2={cy + 5} stroke={C.ink} strokeWidth={1.2} />
            <text x={width - padR + 10} y={cy + 4} fontSize={12} className="mono" fill={C.ink2}>
              {r.k}/{r.n}
              <tspan fill={C.ink3}> {pct(p)}</tspan>
            </text>
          </g>
        );
      })}
    </svg>
  );
}

/* ------------------------------------------------------------------ */
/* Per-release violation rate: two series with Wilson CIs              */
/* ------------------------------------------------------------------ */
export type ReleasePoint = { v: string; all: number; n: number; noRebuild: number | null; bisect?: boolean };

export function ReleaseChart({ pts }: { pts: ReleasePoint[] }) {
  const W = 1000, H = 330, L = 52, R = 16, T = 18, B = 62;
  const pw = W - L - R, ph = H - T - B;
  const step = pw / pts.length;
  const x = (i: number) => L + step * (i + 0.5);
  const y = (v: number) => T + (1 - v) * ph;
  const series = [
    { key: "all" as const, color: C.red, dx: -5, name: "Full tester" },
    { key: "noRebuild" as const, color: C.accent, dx: 5, name: "Without rebuild operation" },
  ];
  // D1 fixed boundary: between 1.19.0 and 1.19.1. D2 boundary: between 1.18.0 and 1.18.1.
  const idx = (v: string) => pts.findIndex((p) => p.v === v);
  const marks = [
    { at: idx("1.18.1"), label: "D2 fixed (1.18.1)" },
    { at: idx("1.19.1"), label: "D1 fixed (1.19.1)" },
  ].filter((m) => m.at > 0);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img">
      {[0, 0.25, 0.5, 0.75, 1].map((t) => (
        <g key={t}>
          <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke={t === 0 ? C.ink3 : C.soft} />
          <text x={L - 8} y={y(t) + 4} fontSize={11} textAnchor="end" className="mono" fill={C.ink3}>
            {pct(t)}
          </text>
        </g>
      ))}
      <text transform={`translate(14 ${T + ph / 2}) rotate(-90)`} fontSize={11.5} textAnchor="middle" fill={C.ink2}>
        sequences with a confirmed violation
      </text>
      {marks.map((m) => {
        const xm = L + step * m.at;
        return (
          <g key={m.label}>
            <line x1={xm} x2={xm} y1={T - 6} y2={T + ph} stroke={C.ink2} strokeDasharray="3 3" />
            <text x={xm + 5} y={T + 4} fontSize={11} fill={C.ink2} className="serif" fontStyle="italic">
              {m.label}
            </text>
          </g>
        );
      })}
      {series.map((s) => {
        const pp = pts
          .map((p, i) => ({ i, k: p[s.key], n: p.n }))
          .filter((p): p is { i: number; k: number; n: number } => p.k != null);
        return (
          <g key={s.key}>
            <polyline
              points={pp.map((p) => `${x(p.i) + s.dx},${y(p.k / p.n)}`).join(" ")}
              fill="none"
              stroke={s.color}
              strokeWidth={1.2}
              opacity={0.45}
            />
            {pp.map((p) => {
              const [lo, hi] = wilson(p.k, p.n);
              const cx = x(p.i) + s.dx;
              return (
                <g key={p.i}>
                  <line x1={cx} x2={cx} y1={y(lo)} y2={y(hi)} stroke={s.color} strokeWidth={1.3} />
                  <line x1={cx - 3} x2={cx + 3} y1={y(lo)} y2={y(lo)} stroke={s.color} strokeWidth={1.3} />
                  <line x1={cx - 3} x2={cx + 3} y1={y(hi)} y2={y(hi)} stroke={s.color} strokeWidth={1.3} />
                  <circle cx={cx} cy={y(p.k / p.n)} r={3.6} fill={s.key === "all" ? s.color : "#fff"} stroke={s.color} strokeWidth={1.5}>
                    <title>{`${pts[p.i].v} · ${s.name}: ${p.k}/${p.n}`}</title>
                  </circle>
                </g>
              );
            })}
          </g>
        );
      })}
      {pts.map((p, i) => (
        <g key={p.v}>
          <text
            transform={`translate(${x(i) + 4} ${T + ph + 12}) rotate(-45)`}
            fontSize={11}
            textAnchor="end"
            className="mono"
            fill={p.bisect ? C.ink3 : C.ink}
          >
            {p.v}
            {p.bisect ? "*" : ""}
          </text>
        </g>
      ))}
    </svg>
  );
}

/* ------------------------------------------------------------------ */
/* Defect window grid: rows = defects, cols = releases                 */
/* ------------------------------------------------------------------ */
export type GridRow = { id: string; label: string; cells: Record<string, "bug" | "clean" | undefined> };

export function WindowGrid({ versions, rows }: { versions: string[]; rows: GridRow[] }) {
  const L = 190, R = 10, T = 10, rowH = 34, B = 64;
  const W = 1000;
  const cw = (W - L - R) / versions.length;
  const H = T + rows.length * rowH + B;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img">
      {rows.map((r, ri) => {
        const y = T + ri * rowH;
        return (
          <g key={r.id}>
            <text x={L - 12} y={y + rowH / 2 + 1} fontSize={13} textAnchor="end" fill={C.ink} fontWeight={600} className="mono">
              {r.id}
            </text>
            <text x={L - 12} y={y + rowH / 2 + 13} fontSize={10.5} textAnchor="end" fill={C.ink3}>
              {r.label}
            </text>
            {versions.map((v, i) => {
              const s = r.cells[v];
              const fill = s === "bug" ? C.red : s === "clean" ? C.greenL : "transparent";
              return (
                <rect key={v} x={L + i * cw + 1.5} y={y + 5} width={cw - 3} height={rowH - 10} fill={fill} stroke={s ? "none" : C.rule} strokeDasharray={s ? undefined : "2 2"} rx={1.5}>
                  <title>{`${r.id} on ${v}: ${s === "bug" ? "reproduces" : s === "clean" ? "does not reproduce" : "not tested for this defect"}`}</title>
                </rect>
              );
            })}
          </g>
        );
      })}
      {versions.map((v, i) => (
        <text key={v} transform={`translate(${L + i * cw + cw / 2 + 4} ${T + rows.length * rowH + 10}) rotate(-50)`} fontSize={10.5} textAnchor="end" className="mono" fill={C.ink2}>
          {v}
        </text>
      ))}
    </svg>
  );
}

/* ------------------------------------------------------------------ */
/* Heatmap: seeded faults x configurations                             */
/* ------------------------------------------------------------------ */
export function Heatmap({ rows, cols, colLabels, get }: { rows: { id: string; label: string }[]; cols: string[]; colLabels: Record<string, string>; get: (r: string, c: string) => { hits: number; runs: number } }) {
  const L = 300, T = 70, cw = 112, rh = 24, R = 10;
  const W = L + cols.length * cw + R;
  const H = T + rows.length * rh + 40;
  const shade = (f: number) => {
    if (f === 0) return "#f3f1ec";
    if (f < 0.5) return "#c9d9e8";
    if (f < 1) return "#6f97bd";
    return C.accent;
  };
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img">
      {cols.map((c, j) => (
        <text key={c} x={L + j * cw + cw / 2} y={T - 14} fontSize={12} textAnchor="middle" fill={C.ink} fontWeight={j === 0 ? 600 : 400}>
          {colLabels[c].split(" + ").map((part, k, a) => (
            <tspan key={k} x={L + j * cw + cw / 2} dy={k === 0 ? -(a.length - 1) * 14 : 14}>
              {part}
              {k < a.length - 1 ? " +" : ""}
            </tspan>
          ))}
        </text>
      ))}
      {rows.map((r, i) => {
        const y = T + i * rh;
        return (
          <g key={r.id}>
            <text x={10} y={y + rh / 2 + 4} fontSize={11.5} className="mono" fill={C.ink3}>
              {r.id}
            </text>
            <text x={44} y={y + rh / 2 + 4} fontSize={12} fill={C.ink2}>
              {r.label}
            </text>
            {cols.map((c, j) => {
              const { hits, runs } = get(r.id, c);
              const f = runs ? hits / runs : 0;
              return (
                <g key={c}>
                  <rect x={L + j * cw + 2} y={y + 2} width={cw - 4} height={rh - 4} fill={shade(f)} rx={1}>
                    <title>{`${r.id} · ${colLabels[c]}: detected in ${hits} of ${runs} runs`}</title>
                  </rect>
                  <text x={L + j * cw + cw / 2} y={y + rh / 2 + 4} fontSize={11} textAnchor="middle" className="mono" fill={f >= 0.5 ? "#fff" : C.ink3}>
                    {hits}/{runs}
                  </text>
                </g>
              );
            })}
          </g>
        );
      })}
      <line x1={10} x2={W - R} y1={T + rows.length * rh + 6} y2={T + rows.length * rh + 6} stroke={C.ink} strokeWidth={1.2} />
      <text x={44} y={T + rows.length * rh + 28} fontSize={12.5} fill={C.ink} fontWeight={600}>
        Faults detected at least once
      </text>
      {cols.map((c, j) => {
        const found = rows.filter((r) => get(r.id, c).hits > 0).length;
        return (
          <text key={c} x={L + j * cw + cw / 2} y={T + rows.length * rh + 28} fontSize={14} textAnchor="middle" className="serif" fontWeight={600} fill={found === rows.length ? C.accent : C.ink2}>
            {found}/{rows.length}
          </text>
        );
      })}
    </svg>
  );
}

/* ------------------------------------------------------------------ */
/* Method pipeline diagram                                            */
/* ------------------------------------------------------------------ */
export function Pipeline() {
  const boxes = [
    { x: 10, t: "Contract", s: ["Θ = (θnull, θ3vl,", "θdup, θexact)"] },
    { x: 205, t: "Stateful generator", s: ["lifecycle state machine", "optimiser stress profile"] },
    { x: 400, t: "Engine + reference", s: ["adapter, run side by side", "with the Θ-model"] },
    { x: 595, t: "Oracles", s: ["O1–O11 · MR1–MR7", "A1–A2 (warnings)"] },
    { x: 790, t: "Shrink + replay", s: ["ddmin, replay 3×", "standalone script"] },
  ];
  return (
    <svg viewBox="0 -4 990 160" role="img">
      <defs>
        <marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
          <path d="M0,0 L10,5 L0,10 z" fill={C.ink2} />
        </marker>
      </defs>
      {boxes.map((b, i) => (
        <g key={b.t}>
          <rect x={b.x} y={34} width={180} height={78} fill={i === 3 ? "#f6e4e1" : i === 0 ? "#e3ebf3" : "#fff"} stroke={i === 3 ? C.red : i === 0 ? C.accent : C.ink2} strokeWidth={1.2} rx={2} />
          <text x={b.x + 90} y={62} textAnchor="middle" fontSize={15} className="serif" fontWeight={600} fill={C.ink}>
            {b.t}
          </text>
          {b.s.map((line, k) => (
            <text key={k} x={b.x + 90} y={83 + k * 15} textAnchor="middle" fontSize={12} fill={C.ink3}>
              {line}
            </text>
          ))}
          {i < boxes.length - 1 && <line x1={b.x + 182} x2={b.x + 203} y1={73} y2={73} stroke={C.ink2} strokeWidth={1.3} markerEnd="url(#ar)" />}
        </g>
      ))}
      <path d="M 100 34 C 100 14, 490 14, 490 32" fill="none" stroke={C.accent} strokeDasharray="4 3" strokeWidth={1.1} markerEnd="url(#ar)" />
      <text x={295} y={8} fontSize={12} textAnchor="middle" fill={C.accent} className="serif" fontStyle="italic">
        Θ decides which behaviours the reference model accepts
      </text>
      <path d="M 880 114 C 880 138, 300 138, 300 114" fill="none" stroke={C.ink3} strokeDasharray="4 3" strokeWidth={1.1} markerEnd="url(#ar)" />
      <text x={590} y={152} fontSize={12} textAnchor="middle" fill={C.ink3} className="serif" fontStyle="italic">
        a minimised trace becomes a standalone reproducer
      </text>
    </svg>
  );
}
