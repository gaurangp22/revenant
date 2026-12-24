import { Fig, Stat, H2 } from "@/components/Fig";
import { Heatmap } from "@/components/charts";
import { data, CONFIG_LABEL } from "@/lib/data";
import { seededFaults } from "@/lib/derived";
import { pct, pval } from "@/lib/stats";

export default function Benchmark() {
  const s = data.seeded;
  const cols = Object.keys(s.summary);
  const faults = seededFaults();
  const full = s.summary.vecc_v2;
  return (
    <>
      <div className="kicker">§4 · Controlled evaluation</div>
      <h1>Twenty seeded faults</h1>
      <p className="lede">
        Each fault is a small, realistic change to a faulty adapter: a stale index, a wrong boundary, a filter that ignores one clause. Every configuration gets three seed sets per fault with the same budget.
      </p>

      <div className="stats">
        <Stat v={full.detected_faults} unit="/20" l="faults found by the full tester" s={`${full.detected_runs}/${full.total_runs} fault-runs`} />
        <Stat v={full.median_seq_detected ?? "–"} l="median sequences to first detection" />
        <Stat v={full.median_min_len ?? "–"} l="median ops after shrinking" s={`max ${full.max_min_len ?? "–"}`} />
        <Stat v={full.exceptions} l="exception as first signal" s="59 first signals were discrepancies" />
      </div>

      <H2 sec="4.1">Detection matrix</H2>
      <Fig
        n="8"
        title="Detected runs out of three, per fault and configuration."
        caption={<>The full tester added two hits on F15 compared with stateful query checks. E1 flags an unexpected exception.</>}
      >
        <Heatmap rows={faults.map((f) => ({ id: f.id, label: f.label }))} cols={cols} colLabels={CONFIG_LABEL} get={(r, c) => s.perFault[faults.find((f) => f.id === r)!.key][c]} />
      </Fig>

      <H2 sec="4.2">First signal per run</H2>
      <p>Query checks include MR3. History checks use MR1, MR2, MR4, MR5 and MR6 with E1. The full configuration combines these checks and requests MR7 where available. All 14 stateful E1-only hits were Python KeyErrors in the simulator.</p>
      <div className="tbl-wrap">
        <table className="bt">
          <caption><b>Table 8.</b> Run-level results (60 fault-runs per configuration). Discrepancies and exceptions count separately.</caption>
          <thead>
            <tr><th>Configuration</th><th className="r">Runs</th><th className="r">Rate</th><th className="r">Discrepancies</th><th className="r">Exceptions</th><th className="r">Faults</th></tr>
          </thead>
          <tbody>
            {cols.map((c) => {
              const v = s.summary[c];
              return (
                <tr key={c} className={c === "vecc_v2" ? "hl" : ""}>
                  <td>{c === "vecc_v2" ? <b>{CONFIG_LABEL[c]}</b> : CONFIG_LABEL[c]}</td>
                  <td className="r">{v.detected_runs}/{v.total_runs}</td>
                  <td className="r"><b>{pct(v.detected_runs / v.total_runs)}</b></td>
                  <td className="r">{v.detected_runs-v.exceptions}</td>
                  <td className="r">{v.exceptions}</td>
                  <td className="r">{v.detected_faults}/20</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <H2 sec="4.3">Fault-level tests</H2>
      <p>
        Each fault counts once if any seed detects it. We compare paired outcomes with two-sided exact McNemar tests and apply Holm adjustment across six comparisons. No discordant pairs gives p = 1.
      </p>
      <div className="tbl-wrap">
        <table className="bt">
          <caption><b>Table 9.</b> Full tester against each ablation, n = 20 faults.</caption>
          <thead><tr><th>Ablation</th><th className="r">Faults found</th><th className="r">Missed only by ablation</th><th className="r">Missed only by full</th><th className="r">McNemar p (exact)</th><th className="r">Holm-adjusted p</th></tr></thead>
          <tbody>
            {Object.entries(s.faultLevel).map(([c, v]) => (
              <tr key={c}>
                <td>{CONFIG_LABEL[c]}</td>
                <td className="r">{v.faults_detected}/20</td>
                <td className="r"><b>{v.faults_missed_by_ablation}</b></td>
                <td className="r">{v.faults_missed_by_vecc}</td>
                <td className="r mono small">{pval(v.mcnemar_two_sided)}</td>
                <td className="r mono small">{pval(v.holm)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="note warn">
        <b>Threat to validity.</b> The seeded faults were designed for this study. The baselines use the same harness. The real-defect results in §2 and §3 do not depend on either.
      </div>
    </>
  );
}
