import { Fig, H2 } from "@/components/Fig";
import { Pipeline } from "@/components/charts";
import { PROJECT } from "@/lib/meta";

const ORACLES: [string, "Exact" | "Temporal" | "Approx", string, string][] = [
  ["O1", "Exact", "No phantom ID: nothing deleted or never inserted is returned", "D1"],
  ["O2", "Exact", "Every returned point satisfies the query filter", ""],
  ["O3", "Exact", "Scroll and Retrieve omit no qualifying live point", ""],
  ["O4", "Exact", "Count equals the exact cardinality |L_Θ(S, F)|", "D1"],
  ["O5", "Exact", "Exact-mode top-k equals brute force up to ties (needs θ_exact)", "D2"],
  ["O6", "Exact", "Every returned score equals σ(v, q) within ε", ""],
  ["O7/O8", "Exact", "Returned payload / vector equals the latest write", "U2"],
  ["O9", "Exact", "Results monotonically sorted, non-finite-free, unique IDs, and r ≤ k", ""],
  ["E1", "Exact", "A valid operation raises no unexpected exception", ""],
  ["MR1", "Exact", "Repeating every write leaves exact probes unchanged", "D1, K1"],
  ["MR2", "Exact", "Swapping adjacent writes on disjoint IDs leaves state unchanged", ""],
  ["MR3", "Exact", "Equivalent filter rewrites (8 rules) give identical answers", ""],
  ["MR4", "Exact", "Mutated collection agrees with a fresh load of its own points", "D3"],
  ["MR5", "Exact", "Creating payload indexes first preserves exact answers", "D3"],
  ["MR6", "Exact", "Contradiction = ∅, two-valued partitioning, range monotonicity", "F15 (simulator)"],
  ["MR7", "Exact", "Reopening persistent storage preserves exact probe answers", ""],
  ["O10", "Temporal", "After wait=false writes quiesce, state matches the model", ""],
  ["O11", "Temporal", "In-flight reads see no phantom IDs or torn payloads", ""],
  ["A1/A2", "Approx", "ANN recall@k < 0.5 or a short result list (warning only)", ""],
];

const THETA = [
  ["θ_null", "store · delete · strip", "What a null in a partial payload update does", "Qdrant: store on upsert, delete on set_payload"],
  ["θ_3vl", "2vl · 3vl", "Whether a missing field satisfies NOT P", "Qdrant: 2vl · Chroma: op.-dependent · LanceDB, DuckDB: 3vl"],
  ["θ_dup", "last · first · error", "Same id twice in one batch", "Qdrant last · DuckDB first · Chroma error"],
  ["θ_exact", "true · false", "Engine has a documented exhaustive search", "Chroma: false, so O5 is switched off"],
];

export default function Method() {
  return (
    <>
      <div className="kicker">§1 · Approach</div>
      <h1>Testing against a contract, not a single engine</h1>
      <p className="lede">
        Vector databases disagree on the details: what null means, how NOT treats a missing field, which duplicate wins. {PROJECT} makes those choices explicit as a parameter vector Θ, so the reference model accepts exactly what one engine promises, and nothing else.
      </p>

      <Fig n="9" title="Pipeline." caption={<>The generator walks a lifecycle state machine (empty → populated → indexed → optimising → restarted) with a profile that keeps the optimiser busy. Each operation runs on the engine and on the Θ-parametrised model; exact oracles compare them, and violations are shrunk with ddmin and replayed three times before they count.</>}>
        <Pipeline />
      </Fig>

      <H2 sec="1.1">The semantic parameter vector</H2>
      <div className="defbox">
        <div className="hd">Definition 2 <span>(Semantic parameter vector)</span></div>
        <p>
          <span className="math">Θ = (θ<sub>null</sub>, θ<sub>3vl</sub>, θ<sub>dup</sub>, θ<sub>exact</sub>)</span> fixes four independent specification choices. A behaviour that differs between engines but matches the engine&apos;s own Θ is not a bug.
        </p>
      </div>
      <div className="tbl-wrap">
        <table className="bt">
          <thead><tr><th>Axis</th><th>Values</th><th>Decides</th><th>Observed</th></tr></thead>
          <tbody>
            {THETA.map(([a, v, d, o]) => (
              <tr key={a}>
                <td className="math"><b>{a.replace("_", "")}</b></td>
                <td className="mono small">{v}</td>
                <td>{d}</td>
                <td className="small">{o}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <H2 sec="1.2">Oracles and relations</H2>
      <div className="tbl-wrap">
        <table className="bt">
          <caption><b>Table 10.</b> The oracle suite. Only A1/A2 depend on approximate search, and they never count as bugs. The last column lists the defects each oracle caught first.</caption>
          <thead><tr><th>ID</th><th>Kind</th><th>Checks that…</th><th>Caught</th></tr></thead>
          <tbody>
            {ORACLES.map(([id, k, d, c]) => (
              <tr key={id}>
                <td className="mono"><b>{id}</b></td>
                <td><span className={`chip ${k === "Exact" ? "blue" : k === "Temporal" ? "green" : "grey"}`}>{k}</span></td>
                <td>{d}</td>
                <td className="mono small">{c || <span className="muted">–</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <H2 sec="1.3">Guarantees</H2>
      <div className="defbox">
        <div className="hd">Theorem 1 <span>(Soundness of exact oracles modulo Θ)</span></div>
        <p>
          If an engine conforms to its documented contract under Θ, and its approximate search is a valid ANN operator, then no exact oracle (O1–O9, E1) and no exact relation (MR1–MR5, MR7) fires on any valid trace. An observed disagreement requires checking the adapter and the declared semantics before assigning a cause.
        </p>
        <p className="small muted" style={{ fontFamily: "var(--sans)" }}>The proof is a short induction on trace length; the theorem is close to the definitions. Its value is in fixing what the tester may and may not report.</p>
      </div>
      <div className="defbox">
        <div className="hd">Theorem 2 <span>(Model-free filter invariants)</span></div>
        <p>
          For any state <span className="math">S</span>, filter <span className="math">F</span> and predicate <span className="math">P</span>: Count(P ∧ ¬P) = 0 under both logics; under two-valued logic Count(F) = Count(F ∧ P) + Count(F ∧ ¬P); and both k &gt; b ⊆ k ≥ b and k &lt; b ⊆ k ≤ b under both.
        </p>
        <p className="small muted" style={{ fontFamily: "var(--sans)" }}>These checks still depend on the predicate semantics. With SQL NULL, a row can fall outside both halves of the two-valued partition.</p>
      </div>
      <p className="small muted">The partitioning check adapts Rigger and Su&apos;s ternary logic partitioning (OOPSLA 2020) to two-valued vector-database filters.</p>
    </>
  );
}
