import { Fig, Stat, H2 } from "@/components/Fig";
import { RateChart, C } from "@/components/charts";
import { data } from "@/lib/data";
import { fmt } from "@/lib/stats";

/* eslint-disable @typescript-eslint/no-explicit-any */
type Cell = { t: string; c: "green" | "amber" | "red" | "grey" | "blue"; tip?: string };
const ENG = ["qdrant", "chromadb", "lancedb", "duckdb_vss"] as const;

function audit(): { id: string; name: string; cells: Cell[] }[] {
  const a = data.audit;
  const row = (id: string, name: string, f: (x: any, e: string) => Cell) => ({ id, name, cells: ENG.map((e) => f(a[e], e)) });
  return [
    row("C2", "Same id twice in one batch", (x) => {
      const r = x.C2_batch_dup_id;
      if (r.status === "error") return { t: "rejects batch", c: "amber", tip: r.error };
      if (r.winner === "second") return { t: "last wins", c: "green" };
      if (r.n_rows === 2) return { t: "both rows kept", c: "amber" };
      if (r.rows) return { t: "first wins", c: "amber" };
      return { t: "?", c: "grey" };
    }),
    row("C3", "Delete a missing id", (x) => ({ t: x.C3_delete_missing.behavior === "idempotent_noop" ? "no-op" : x.C3_delete_missing.behavior, c: "green" })),
    row("C4", "null written to a payload key", (x, e) => {
      const r = x.C4_null_payload;
      if (e === "qdrant") return { t: "depends on API path", c: "amber", tip: "upsert/overwrite keep the key; set_payload removes it" };
      if (r.model) return { t: "SQL NULL", c: "blue" };
      return { t: "null not stored", c: "blue" };
    }),
    row("C5", "NOT on a missing field", (x, e) => {
      const s: string = x.C5_negation_missing_field.semantics;
      if (e === "chromadb") return { t: "op.-dependent (2/3)", c: "amber", tip: "$ne/$nin include missing keys (2VL); range ops exclude them (3VL)" };
      return s.startsWith("3") ? { t: "3-valued (SQL)", c: "blue", tip: s } : { t: "2-valued", c: "blue", tip: s };
    }),
    row("C6", "Contradiction on indexed field", (x) => ({ t: x.C6_indexed_contradiction.pass ? "empty (correct)" : `${x.C6_indexed_contradiction.count} rows`, c: x.C6_indexed_contradiction.pass ? "green" : "red" })),
    row("C7", "bool matches int 1", (x) => (x.C7_type_strictness_bool_int ? { t: x.C7_type_strictness_bool_int.type_strict ? "strict" : "coerces", c: "green" } : { t: "n/a (typed columns)", c: "grey" })),
    row("C8", "Zero vector, cosine search", (x, e) => {
      const r = x.C8_zero_vec_cosine.results as any[];
      if (e === "lancedb") return { t: "row dropped", c: "amber", tip: "1 of 2 rows returned by an exhaustive search" };
      if (r.some((p) => p[1] === null)) return { t: "NaN distance", c: "amber" };
      return { t: "returned", c: "green" };
    }),
    row("C10", "Native array fields", (x) => ({ t: x.C10_native_arrays ? "yes" : "no", c: "grey" })),
    row("C11", "Exact (brute-force) mode", (x) => (x.C11_exact_mode ? { t: "available", c: "grey" } : { t: "ANN-only (O5 off)", c: "amber" })),
  ];
}

const cellBg: Record<Cell["c"], string> = { green: C.greenL, amber: C.amberL, red: C.red, grey: "#efece4", blue: "#dbe5ef" };

export default function Engines() {
  const rows = audit();
  const cp = data.crossPlatform;
  const k = cp.duckdb_vss_crash;
  const crashRows = [
    { label: "Original 4-op trace", sub: "Linux, default malloc", ...k.original_4op_reproducer_runs["linux_2.0.1_default"] },
    { label: "Original 4-op trace", sub: "Linux, MALLOC_CHECK_=3", ...k.original_4op_reproducer_runs["linux_2.0.1_MALLOC_CHECK_3"] },
    { label: "Original 4-op trace", sub: "Windows", ...k.original_4op_reproducer_runs["windows_2.0.1"] },
    { label: "Empty index, compact ×2", sub: "Linux, on disk", ...k["minimisation_variants_linux_2.0.1"].empty_index_double_compact_disk },
    { label: "Empty index, compact ×2", sub: "Linux, in memory", ...k["minimisation_variants_linux_2.0.1"].empty_index_double_compact_in_memory_no_persistence_flag },
    { label: "Empty index, compact ×2", sub: "Windows, in memory", ...k["windows_2.0.1_minimal_in_memory"] },
    { label: "Empty index, compact ×1", sub: "control", ...k["minimisation_variants_linux_2.0.1"].empty_index_single_compact_disk },
    { label: "10 rows, compact ×2", sub: "control", ...k["minimisation_variants_linux_2.0.1"].index_with_10_rows_double_compact_disk },
    { label: "DuckDB 1.5.6", sub: "minimal, Linux", ...k.linux_older_versions_minimal_in_memory["1.5.6"] },
    { label: "DuckDB 1.4.4", sub: "minimal, Linux", ...k.linux_older_versions_minimal_in_memory["1.4.4"] },
  ].map((r: any) => ({ label: r.label, sub: r.sub, k: r.crashed, n: r.runs, color: r.sub === "control" ? "#b9b5ab" : "#6d1f17" }));
  const grid = k["metric_x_checkpoint_linux_2.0.1"];
  const lance = cp.lancedb_dup_pk_merge_insert.linux_older_versions as Record<string, string>;
  const zero = cp.lancedb_zero_vector_cosine.linux_older_versions as Record<string, string>;
  const lanceVers = ["0.42.1", ...Object.keys(zero)];

  return (
    <>
      <div className="kicker">§3 · Cross-engine study</div>
      <h1>Four engines, one contract</h1>
      <p className="lede">
        The same tester runs against a client–server engine (Qdrant), an embedded document store (Chroma), a columnar file format (LanceDB) and a SQL extension (DuckDB-VSS). Only the semantic parameters Θ and a thin adapter change.
      </p>

      <div className="stats">
        <Stat v={rows.length} l="contract points audited per engine" s="C2–C11" />
        <Stat v={3} l="observations outside Qdrant" s="2 LanceDB · 1 DuckDB-VSS" />
        <Stat v={fmt(Object.values(data.campaigns).flatMap((m) => Object.values(m)).reduce((s, c) => s + c.ops_executed, 0))} l="ops in Chroma, LanceDB, DuckDB campaigns" />
        <Stat v="0" l="confirmed silent errors" s="Two ChromaDB exceptions involved duplicate IDs" />
      </div>

      <H2 sec="3.1">Contract audit</H2>
      <Fig
        n="6"
        title="How each engine behaves at each under-specified contract point (tested releases)."
        caption={<>Red: violates the engine&apos;s own documented contract. Amber: a dialect choice or under-specified behaviour that a naive cross-engine test would report as a bug. Blue: a semantic difference Θ must encode. Grey: capability. Hover a cell for the raw observation.</>}
      >
        <div className="tbl-wrap" style={{ margin: 0 }}>
          <table className="bt">
            <thead>
              <tr>
                <th>Point</th>
                <th>Probe</th>
                {ENG.map((e) => (
                  <th key={e} className="c">
                    {data.audit[e].engine}
                    <div className="mono muted" style={{ fontWeight: 400, fontSize: 11 }}>{data.audit[e].version}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="mono"><b>{r.id}</b></td>
                  <td>{r.name}</td>
                  {r.cells.map((c, i) => (
                    <td key={i} className="c" style={{ padding: 4 }}>
                      <div title={c.tip} style={{ background: cellBg[c.c], color: c.c === "red" ? "#fff" : C.ink, fontSize: 12, padding: "5px 6px", borderRadius: 2 }}>{c.t}</div>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Fig>

      <H2 sec="3.2">Campaigns</H2>
      <div className="tbl-wrap">
        <table className="bt">
          <caption><b>Table 5.</b> Stateful campaigns on the three non-Qdrant engines. Raw findings include exceptions. Approximate-search warnings are shown by check identifier.</caption>
          <thead><tr><th>Engine</th><th>Metric</th><th className="r">Sequences</th><th className="r">Ops</th><th className="r">Transitions</th><th className="r">Raw</th><th className="r">Confirmed</th><th className="r">Wall time</th></tr></thead>
          <tbody>
            {Object.entries(data.campaigns).flatMap(([eng, ms]) =>
              Object.entries(ms).map(([m, c]) => (
                <tr key={eng + m}>
                  <td>{eng}</td><td>{m}</td><td className="r">{c.sequences}</td><td className="r">{fmt(c.ops_executed)}</td><td className="r">{c.transition_coverage}</td>
                  <td className="r">{c.n_findings || "–"}{Object.keys(c.warnings).length ? <span className="muted small"> ({Object.keys(c.warnings).join(", ")})</span> : null}</td>
                  <td className="r"><b>0</b></td>
                  <td className="r mono small">{(c.seconds / 60).toFixed(1)} min</td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      <p className="small muted">The LanceDB observations come from targeted probes (a merge key does not establish uniqueness, and cosine similarity is undefined at zero norm). On DuckDB-VSS, Dot (seed 313, after 13 clean sequences) and Euclid crashed natively inside MR1 before JSON persistence.</p>

      <H2 sec="3.3">DuckDB-VSS: segfault on double compaction</H2>
      <p>
        <code>CREATE INDEX … USING HNSW</code> on an empty table, then <code>PRAGMA hnsw_compact_index</code> twice, kills the process. Python&apos;s faulthandler puts the crash in the second compaction in 25 of 25 faulting runs. It reproduces with every metric, with or without a checkpoint, on Linux and Windows, from 1.4.4 to 2.0.1.
      </p>
      <Fig n="7" title="Crash rate of each trace variant (DuckDB 2.0.1 unless noted)." caption={<>Grey rows are controls that change one thing: a single compaction, or ten rows in the index. Neither crashes, which pins the trigger to compacting an empty index twice. Whiskers: Wilson 95%.</>}>
        <RateChart rows={crashRows} labelW={300} rowH={36} />
      </Fig>
      <div className="tbl-wrap">
        <table className="bt">
          <caption><b>Table 6.</b> Minimal trigger by metric and checkpoint, Linux, 20 runs each.</caption>
          <thead><tr><th>Metric</th><th className="r">With CHECKPOINT</th><th className="r">Without</th></tr></thead>
          <tbody>
            {["cosine", "ip", "l2sq"].map((m) => (
              <tr key={m}><td className="mono">{m}</td><td className="r">{grid[`${m}_ckpt`].crashed}/20</td><td className="r">{grid[`${m}_nockpt`].crashed}/20</td></tr>
            ))}
          </tbody>
        </table>
      </div>

      <H2 sec="3.4">LanceDB: two differences across versions</H2>
      <div className="tbl-wrap">
        <table className="bt">
          <caption><b>Table 7.</b> LanceDB versions tested on Linux (0.42.1 also on Windows).</caption>
          <thead><tr><th>Version</th><th>L1 · merge_insert with a duplicate key</th><th>L2 · zero vector, exact cosine search</th></tr></thead>
          <tbody>
            {lanceVers.map((v) => {
              const dup = v === "0.42.1" ? cp.lancedb_dup_pk_merge_insert["linux_0.42.1"] : lance[v];
              const z = v === "0.42.1" ? cp.lancedb_zero_vector_cosine["linux_0.42.1"] : zero[v];
              return (
                <tr key={v}>
                  <td className="mono"><b>{v}</b></td>
                  <td>{/reproduced/.test(String(dup)) ? <span className="chip amber">both rows stored</span> : <span className="chip green">{String(dup)}</span>}</td>
                  <td>{/dropped/.test(z) ? <span className="chip amber">dropped</span> : <span className="chip amber">{z}</span>}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="note warn">
        <b>Interpretation.</b> Both LanceDB cases involve unresolved semantics.
      </div>
    </>
  );
}
