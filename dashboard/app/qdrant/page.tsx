import { Fig, Stat, H2 } from "@/components/Fig";
import { ReleaseChart, RateChart, C } from "@/components/charts";
import { data } from "@/lib/data";
import { releasePoints } from "@/lib/derived";
import { pct, fmt, wilson } from "@/lib/stats";

export default function Qdrant() {
  const q = data.qdrant;
  const pts = releasePoints();
  const L = q.latest;
  const per = q.persistence;
  const oracleTotals: Record<string, number> = {};
  q.versions.forEach((v) => v.oracles.forEach((o) => (oracleTotals[o.oracle] = (oracleTotals[o.oracle] ?? 0) + o.n)));
  const oracleRows = Object.entries(oracleTotals).sort((a, b) => b[1] - a[1]);
  const oracleSum = oracleRows.reduce((s, [, n]) => s + n, 0);
  const d3 = q.d3;
  const firstBug = d3.find((d) => d.bug)?.server;
  const lastClean = [...d3].reverse().find((d, i, a) => !d.bug && a.slice(0, i).every((x) => x.bug))?.server;

  return (
    <>
      <div className="kicker">§2 · Longitudinal study</div>
      <h1>Qdrant across 23 releases</h1>
      <p className="lede">
        Twelve releases from 1.10.1 to 1.19.2 got a full 40-sequence campaign each. Bisection added four more, the D3 probe six, and {L.version} is the latest release tested.
      </p>

      <div className="stats">
        <Stat v={pts.filter((p) => p.all > 0).length} unit={`/${pts.length}`} l="releases with confirmed violations" />
        <Stat v={pct(q.optimizer.share_queries_during_optimisation / 100 > 1 ? q.optimizer.share_queries_during_optimisation / 100 : q.optimizer.share_queries_during_optimisation)} l="queries issued while an optimisation ran" s={`${q.optimizer.completed} completed · ${q.optimizer.cancelled} cancelled`} />
        <Stat v={per.minimised_len} l="ops in the minimised D1 trace" s={`seed ${per.finding_seed}`} />
        <Stat v={0} l={`per-query / crash violations on ${L.version}`} s={`${fmt(Object.values(L.distances).reduce((s, c) => s + c.sequences, 0) + L.crashRestart.sequences + L.highdim.sequences + L.async.sequences)} sequences (2 open raw MR5)`} />
      </div>

      <H2 sec="2.1">Violation rate per release</H2>
      <Fig
        n="3"
        title="Share of sequences with a confirmed violation, per release (n = 40 each)."
        caption={
          <>
            Filled red: full tester. Open blue: the same campaign with the <code>rebuild</code> operation removed, which isolates D2 because D1 needs a cancelled optimisation. Whiskers are Wilson 95% intervals. Releases marked * were added during bisection. The rate drops to 0/40 exactly at the two vendor fix releases.
          </>
        }
      >
        <div className="legend">
          <span><i style={{ background: C.red, borderRadius: 6 }} />Full tester</span>
          <span><i style={{ background: "#fff", border: `1.5px solid ${C.accent}`, borderRadius: 6 }} />Without rebuild</span>
        </div>
        <ReleaseChart pts={pts} />
      </Fig>

      <div className="tbl-wrap">
        <table className="bt">
          <caption>
            <b>Table 1.</b> Campaign results for the twelve main releases. Oracle counts are first-violation oracles over confirmed sequences.
          </caption>
          <thead>
            <tr>
              <th>Server</th>
              <th>Client</th>
              <th className="r">Ops</th>
              <th className="r">Violating</th>
              <th className="r">95% CI</th>
              <th className="r">No rebuild</th>
              <th>Oracles (first violation)</th>
            </tr>
          </thead>
          <tbody>
            {q.versions.map((v) => {
              const [lo, hi] = wilson(v.all, v.n);
              return (
                <tr key={v.server} className={v.all === 0 ? "hl" : ""}>
                  <td className="mono"><b>{v.server}</b></td>
                  <td className="mono muted">{v.client}</td>
                  <td className="r">{fmt(v.ops)}</td>
                  <td className="r"><b>{v.all}</b>/{v.n}</td>
                  <td className="r mono small">[{pct(lo)}, {pct(hi)}]</td>
                  <td className="r">{v.noRebuild == null ? "–" : `${v.noRebuild}/${v.n}`}</td>
                  <td className="small mono">{v.oracles.map((o) => `${o.oracle}·${o.n}`).join("  ") || "–"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="two">
        <div>
          <H2 sec="2.2">Which oracles fire</H2>
          <Fig n="4" title="First-violation oracle, pooled over the twelve releases." caption={<>MR1 (state idempotence) and the count oracle O4 catch most resurrections; O5 is the exact-search oracle behind D2.</>}>
            <RateChart width={560} labelW={60} rowH={26} rows={oracleRows.map(([o, n]) => ({ label: o, k: n, n: oracleSum, color: o.startsWith("MR") ? C.amber : C.accent }))} />
          </Fig>
        </div>
        <div>
          <H2 sec="2.3">Ablation on 1.19.0</H2>
          <Fig n="5" title="Which part of the tester is needed to hit D1 (40 sequences each)." caption={<>Removing the rebuild operation or the optimiser stress profile drops detection to zero; a state-unaware generator never builds the needed state.</>}>
            <RateChart width={560} labelW={190} rowH={26} rows={q.ablation.map((a) => ({ label: a.label, k: a.violating, n: a.sequences, color: a.config === "vecc" ? C.red : "#c98a82", emph: a.config === "vecc" }))} />
          </Fig>
        </div>
      </div>

      <H2 sec="2.4">D1 survives restart and upgrade</H2>
      <p>
        The minimised trace <code>{per.ops.join(" → ")}</code> deletes point {per.deleted_ids.join(", ")} on {per.server}. The point comes back, and it is still there after each of the steps below.
      </p>
      <div className="tbl-wrap">
        <table className="bt">
          <caption><b>Table 2.</b> State of the collection after the failing trace.</caption>
          <thead>
            <tr><th>Checkpoint</th><th>Status</th><th className="r">Points</th><th className="r">Expected</th><th>Resurrected ids</th></tr>
          </thead>
          <tbody>
            {([
              ["at failure", per.at_failure],
              ["after idle (optimiser finished)", per.after_idle],
              [`after restart, ${per.server}`, per.after_restart_same_version],
              [`after upgrade to ${per.upgrade_to}`, per.after_upgrade],
            ] as const).map(([k, s]) => (
              <tr key={k}>
                <td>{k}</td>
                <td><span className={`chip ${s.status === "green" ? "green" : "amber"}`}>{s.status}</span></td>
                <td className="r"><b>{s.points}</b></td>
                <td className="r">{s.expected_points}</td>
                <td className="mono" style={{ color: C.red }}>{s.resurrected.join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <H2 sec="2.5">D3: bisected to 1.15.0</H2>
      <p>
        <code>must: [P], must_not: [P]</code> can match nothing. Once <code>P</code>&apos;s field has a payload index, releases from {firstBug} onwards return every P-point. {lastClean} is the last clean release. Qdrant fixed it on its own (PR #11075), four days before this campaign ran; {L.version} passes.
      </p>
      <div className="tbl-wrap">
        <table className="bt">
          <thead>
            <tr>
              <th>Release</th>
              {d3.map((d) => (
                <th key={d.server} className="c mono" style={{ fontSize: 10.5, fontWeight: 500, writingMode: "vertical-rl", transform: "rotate(180deg)", padding: "8px 4px" }}>{d.server}</th>
              ))}
              <th className="c mono" style={{ fontSize: 10.5, fontWeight: 500, writingMode: "vertical-rl", transform: "rotate(180deg)", padding: "8px 4px" }}>{L.version}</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>D3</td>
              {d3.map((d) => (
                <td key={d.server} className="c" style={{ padding: 3 }}>
                  <span style={{ display: "block", height: 18, background: d.bug ? C.red : C.greenL, borderRadius: 2 }} title={d.bug ? "reproduces" : "passes"} />
                </td>
              ))}
              <td className="c" style={{ padding: 3 }}><span style={{ display: "block", height: 18, background: L.d3Fixed ? C.greenL : C.red, borderRadius: 2 }} /></td>
            </tr>
          </tbody>
        </table>
      </div>

      <H2 sec="2.6">Stress tests on {L.version}</H2>
      <p>Qdrant {L.version} raises zero per-query, MR6, async, or crash-restart violations. Two raw MR5 retrieve-probe disagreements (Dot seed 123, high-dim seed 2007) ran with <code>do_shrink=False</code> and remain open for dedicated replay verification.</p>
      <div className="tbl-wrap">
        <table className="bt">
          <caption><b>Table 3.</b> Campaigns on Qdrant {L.version}.</caption>
          <thead>
            <tr><th>Campaign</th><th className="r">Sequences</th><th className="r">Ops</th><th className="r">Transitions</th><th className="r">Findings</th><th>Notes</th></tr>
          </thead>
          <tbody>
            {Object.entries(L.distances).map(([m, c]) => (
              <tr key={m}>
                <td>{m} distance</td><td className="r">{c.sequences}</td><td className="r">{fmt(c.ops_executed)}</td><td className="r">{c.transition_coverage}</td><td className="r"><b>{c.n_findings}</b></td>
                <td className="small muted">{c.n_findings ? `${c.n_findings} raw MR5 (do_shrink=False)` : ""}</td>
              </tr>
            ))}
            <tr><td>Hard kill + restart</td><td className="r">{L.crashRestart.sequences}</td><td className="r">{fmt(L.crashRestart.ops_executed)}</td><td className="r">{L.crashRestart.transition_coverage}</td><td className="r"><b>{L.crashRestart.n_findings}</b></td><td className="small muted">{L.crashRestart.total_hard_restarts} hard-kill restarts (Windows)</td></tr>
            <tr><td>High-dim (d = {L.highdim.dim})</td><td className="r">{L.highdim.sequences}</td><td className="r">{fmt(L.highdim.ops_executed)}</td><td className="r">{L.highdim.transition_coverage}</td><td className="r"><b>{L.highdim.n_findings}</b></td><td className="small muted">{L.highdim.n_findings ? `${L.highdim.n_findings} raw MR5 (do_shrink=False)` : ""}</td></tr>
            <tr><td>Async writes + concurrent reads</td><td className="r">{L.async.sequences}</td><td className="r">{fmt(L.async.total_async_writes)} writes</td><td className="r">–</td><td className="r"><b>{L.async.n_violations}</b></td><td className="small muted">median quiescence {(L.async.median_quiescence_ms / 1000).toFixed(1)} s, max {(L.async.max_quiescence_ms / 1000).toFixed(1)} s</td></tr>
          </tbody>
        </table>
      </div>

      <div className="tbl-wrap">
        <table className="bt">
          <caption><b>Table 4.</b> Cost of the reference model (200 ops per row).</caption>
          <thead><tr><th className="r">Dim</th><th className="r">Engine time (s)</th><th className="r">Reference time (s)</th><th className="r">Overhead</th><th className="r">Ops / s</th></tr></thead>
          <tbody>
            {L.overhead.map((o) => (
              <tr key={o.dim}><td className="r mono">{o.dim}</td><td className="r">{o.sut_sec.toFixed(1)}</td><td className="r">{o.ref_sec.toFixed(2)}</td><td className="r"><b>{o.ref_overhead_pct.toFixed(2)}%</b></td><td className="r">{o.ops_per_sec}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
