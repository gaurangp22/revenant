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
        Each fault is a small, realistic change to a faulty adapter: a stale index, a wrong boundary, a filter that ignores one clause. Every configuration gets three independent runs per fault with the same budget.
      </p>

      <div className="stats">
        <Stat v={full.detected_faults} unit="/20" l="faults found by the full tester" s={`${full.detected_runs}/${full.total_runs} fault-runs`} />
        <Stat v={full.median_seq_detected ?? "–"} l="median sequences to first detection" />
        <Stat v={full.median_min_len ?? "–"} l="median ops after shrinking" s={`max ${full.max_min_len ?? "–"}`} />
        <Stat v="0.0078" l="largest fault-level p-value" s="exact McNemar, one-sided" />
      </div>

      <H2 sec="4.1">Detection matrix</H2>
      <Fig
        n="8"
        title="Detected runs out of three, per fault and configuration."
        caption={<>Darker is more reliable. The metamorphic-only and random configurations each miss a different set of seven faults; the full tester misses none. The crash-oracle baselines stand in for fuzzers that only look for crashes.</>}
      >
        <Heatmap rows={faults.map((f) => ({ id: f.id, label: f.label }))} cols={cols} colLabels={CONFIG_LABEL} get={(r, c) => s.perFault[faults.find((f) => f.id === r)!.key][c]} />
      </Fig>

      <H2 sec="4.2">Summary and run-level tests</H2>
      <div className="tbl-wrap">
        <table className="bt">
          <caption><b>Table 8.</b> Run-level results (60 fault-runs per configuration). Tests compare each configuration with the full tester.</caption>
          <thead>
            <tr><th>Configuration</th><th className="r">Runs</th><th className="r">Rate</th><th className="r">Wilson 95%</th><th className="r">Faults</th><th className="r">Fisher p</th><th className="r">Mann–Whitney p</th><th className="r">Â₁₂</th></tr>
          </thead>
          <tbody>
            {cols.map((c) => {
              const v = s.summary[c];
              const t = s.statTests[`vecc_v2_vs_${c}`];
              return (
                <tr key={c} className={c === "vecc_v2" ? "hl" : ""}>
                  <td>{c === "vecc_v2" ? <b>{CONFIG_LABEL[c]}</b> : CONFIG_LABEL[c]}</td>
                  <td className="r">{v.detected_runs}/{v.total_runs}</td>
                  <td className="r"><b>{pct(v.detected_runs / v.total_runs)}</b></td>
                  <td className="r mono small">[{pct(v.wilson_95ci[0])}, {pct(v.wilson_95ci[1])}]</td>
                  <td className="r">{v.detected_faults}/20</td>
                  <td className="r mono small">{t ? pval(t.fisher_p) : "–"}</td>
                  <td className="r mono small">{t ? pval(t.mwu_p) : "–"}</td>
                  <td className="r mono small">{t ? t.vargha_delaney_a12.toFixed(2) : "–"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <H2 sec="4.3">Fault-level tests</H2>
      <p>
        Run-level tests treat the three runs of one fault as independent, which overstates the sample. The tests below use the fault as the unit: McNemar on detected/not-detected per fault, and Wilcoxon signed-rank on per-fault detection rates.
      </p>
      <div className="tbl-wrap">
        <table className="bt">
          <caption><b>Table 9.</b> Full tester against each ablation, n = 20 faults.</caption>
          <thead><tr><th>Ablation</th><th className="r">Faults found</th><th className="r">Missed only by ablation</th><th className="r">Missed only by full</th><th className="r">McNemar p (exact)</th><th className="r">Wilcoxon p</th></tr></thead>
          <tbody>
            {Object.entries(s.faultLevel).map(([c, v]) => (
              <tr key={c}>
                <td>{CONFIG_LABEL[c]}</td>
                <td className="r">{v.faults_detected}/20</td>
                <td className="r"><b>{v.faults_missed_by_ablation}</b></td>
                <td className="r">{v.faults_missed_by_vecc}</td>
                <td className="r mono small">{pval(v.mcnemar_exact_one_sided_p)}</td>
                <td className="r mono small">{pval(v.wilcoxon_per_fault_rate_p)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="note warn">
        <b>Threat to validity.</b> The authors wrote the seeded faults, and the baselines are re-implementations inside the same harness rather than the original tools. The real-defect results in §2 and §3 do not depend on either.
      </div>
    </>
  );
}
