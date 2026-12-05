import Link from "next/link";
import { Fig, Stat, H2 } from "@/components/Fig";
import { WindowGrid, RateChart, C } from "@/components/charts";
import { data, FINDINGS, CONFIG_LABEL } from "@/lib/data";
import { defectGrid, totals } from "@/lib/derived";
import { PAPER_TITLE, PAPER_SUBTITLE, AUTHORS, AFFILIATION, PROJECT } from "@/lib/meta";
import { fmt } from "@/lib/stats";
import { Cite } from "@/components/Cite";

const kindChip = { defect: ["red", "defect"], crash: ["red", "crash"], divergence: ["amber", "under-specified"] } as const;

export default function Overview() {
  const g = defectGrid();
  const t = totals();
  const s = data.seeded.summary;
  const newDefects = FINDINGS.filter((f) => f.status.startsWith("New")).length;
  return (
    <>
      <div className="kicker">Results companion · {PROJECT}</div>
      <h1>{PAPER_TITLE}</h1>
      <p className="lede">{PAPER_SUBTITLE}. A stateful tester runs long operation sequences against a vector database and a reference model side by side, and treats any disagreement the contract does not allow as a bug.</p>
      <div className="byline">
        {AUTHORS.join(", ")} · {AFFILIATION}
      </div>
      <div className="actions">
        <a className="btn" href="/paper.pdf" target="_blank" rel="noreferrer">Read the paper (PDF)</a>
        <Link className="btn ghost" href="/reproduce">Run a reproducer</Link>
      </div>

      <div className="stats">
        <Stat v={4} l="engines tested" s="Qdrant · Chroma · LanceDB · DuckDB-VSS" />
        <Stat v={t.releases} l="Qdrant releases" s={`1.10.1 → ${data.qdrant.latest.version}`} />
        <Stat v={3 + newDefects} l="defects reproduced" s={`3 Qdrant (vendor-known) · ${newDefects} new`} />
        <Stat v={`${s.vecc_v2.detected_faults}`} unit={`/${s.vecc_v2.total_faults}`} l="seeded faults found" s={`best ablation ${Math.max(...Object.entries(s).filter(([k]) => k !== "vecc_v2").map(([, v]) => v.detected_faults))}/20`} />
        <Stat v={fmt(t.sequences)} l="test sequences" s={`${fmt(t.opsKnown)}+ operations`} />
      </div>

      <H2 sec="0.1">What was found</H2>
      <p>Three Qdrant defects span 23 releases; all three were later fixed by the vendor, and the tester found them without source access. The LanceDB and DuckDB-VSS defects still reproduce on the latest releases and have not been reported upstream yet.</p>
      <div className="findings">
        {FINDINGS.map((f) => (
          <div className={`fcard ${f.kind}`} key={f.id}>
            <div className="top">
              <span className="id">
                {f.id} · {f.engine}
              </span>
              <span className={`chip ${kindChip[f.kind][0]}`}>{kindChip[f.kind][1]}</span>
            </div>
            <div className="t">{f.title}</div>
            <p className="d">{f.detail}</p>
            <div className="meta">
              <span>window</span>
              <b className="mono">{f.window}</b>
              <span>oracle</span>
              <b className="mono">{f.oracle}</b>
              <span>status</span>
              <b>{f.status}</b>
            </div>
          </div>
        ))}
      </div>

      <H2 sec="0.2">Where each Qdrant defect lives</H2>
      <Fig
        n="1"
        title="Reproduction windows across all tested Qdrant releases."
        caption={
          <>
            Red cells reproduce, green cells were tested and pass, dashed cells were not tested for that defect. D1 and D2 come from 40-sequence campaigns per release; D3 from a targeted probe. The windows match the vendor fix releases (D2 → 1.18.1, D1 → 1.19.1, D3 → after 1.19.2). <Link href="/qdrant">Details in §2.</Link>
          </>
        }
      >
        <div className="legend">
          <span><i style={{ background: C.red }} />reproduces</span>
          <span><i style={{ background: C.greenL }} />tested, passes</span>
          <span><i style={{ border: `1px dashed ${C.rule}` }} />not tested</span>
        </div>
        <WindowGrid versions={g.versions} rows={g.rows} />
      </Fig>

      <H2 sec="0.3">How much each component matters</H2>
      <Fig
        n="2"
        title="Seeded-fault detection by configuration (20 faults × 3 runs)."
        caption={
          <>
            Bars are the share of the 60 fault-runs detected; whiskers are Wilson 95% intervals. Only the full tester finds every fault. At the fault level, each ablation misses at least 7 faults the full tester finds (exact McNemar p ≤ 0.0078). <Link href="/benchmark">Full benchmark in §4.</Link>
          </>
        }
      >
        <RateChart
          rows={Object.entries(s).map(([k, v]) => ({
            label: CONFIG_LABEL[k],
            sub: `${v.detected_faults}/20 faults`,
            k: v.detected_runs,
            n: v.total_runs,
            color: k === "vecc_v2" ? C.accent : "#8fa9c2",
            emph: k === "vecc_v2",
          }))}
        />
      </Fig>

      <div className="note">
        <b>Scope.</b> The three Qdrant defects were already known to the vendor; the contribution there is black-box detection, bisection and minimisation, not discovery. The seeded faults were written by the authors. Both points are discussed as threats in the paper.
      </div>

      <H2 sec="0.4">Cite</H2>
      <Cite bibtex={BIBTEX} />
    </>
  );
}

const BIBTEX = `@article{pant2026deleted,
  title   = {When Deleted Vectors Come Back: Contract-Aware Stateful
             Testing Across Vector Database Architectures},
  author  = {Pant, Gaurang and Singh, Shreya and Deepak},
  year    = {2026},
  note    = {Manuscript under review}
}`;
