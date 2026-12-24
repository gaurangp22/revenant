import raw from "@/data/results.json";

/* eslint-disable @typescript-eslint/no-explicit-any */
export type Release = {
  server: string;
  client: string;
  all: number;
  n: number;
  ops: number;
  noRebuild: number | null;
  oracles: { oracle: string; n: number }[];
};
export type Campaign = {
  sequences: number;
  ops_executed: number;
  valid_op_rate: number;
  transition_coverage: number;
  warnings: Record<string, number>;
  n_findings: number;
  seconds: number;
  timing_breakdown: { gen_sec: number; exec_sec: number; mr_sec: number; shrink_sec: number };
  findings?: { seed: number; oracle: string; message: string }[];
};
export type FaultCell = { hits: number; runs: number; median_seq: number | null; min_len: number | null; oracles: string[] };

export type Results = {
  generated: string;
  qdrant: {
    versions: Release[];
    bisect: { server: string; all: number; n: number; noRebuild: number | null }[];
    d3: { server: string; bug: boolean }[];
    ablation: { config: string; label: string; violating: number; sequences: number }[];
    persistence: any;
    optimizer: {
      server_version: string;
      sequences: number;
      completed: number;
      cancelled: number;
      queries: number;
      share_queries_during_optimisation: number;
      optimiser_runs: Record<string, number>;
    };
    restartLegacy: { sequences: number; restarts: number; findings: number };
    latest: {
      version: string;
      d3Fixed: boolean;
      distances: Record<string, Campaign>;
      crashRestart: Campaign & { total_hard_restarts: number };
      highdim: Campaign & { dim: number; sample_points_count: number; sample_indexed_vectors_count: number };
      async: {
        sequences: number;
        total_async_writes: number;
        total_concurrent_queries: number;
        median_quiescence_ms: number;
        max_quiescence_ms: number;
        n_violations: number;
      };
      overhead: { dim: number; ops_executed: number; sut_sec: number; ref_sec: number; ref_overhead_pct: number; ops_per_sec: number }[];
    };
  };
  audit: Record<string, any>;
  probes: any;
  campaigns: Record<string, Record<string, Campaign>>;
  crossPlatform: any;
  seeded: {
    summary: Record<
      string,
      {
        exceptions: number;
        detected_runs: number;
        total_runs: number;
        wilson_95ci: [number, number];
        detected_faults: number;
        total_faults: number;
        median_seq_detected: number | null;
        median_min_len: number | null;
        max_min_len?: number | null;
      }
    >;
    perFault: Record<string, Record<string, FaultCell>>;
    statTests: Record<string, { fisher_p: number; mwu_p: number; vargha_delaney_a12: number }>;
    faultLevel: Record<
      string,
      { holm: number; mcnemar_two_sided: number; faults_missed_by_ablation: number; faults_missed_by_vecc: number; mcnemar_exact_one_sided_p: number; wilcoxon_per_fault_rate_p: number; faults_detected: number }
    >;
    d1Ablation: any;
  };
};

export const data = raw as unknown as Results;

export const CONFIG_LABEL: Record<string, string> = {
  vecc_v2: "Full tester",
  mr_only: "History + E1",
  random_full: "Random + query",
  stateful_crash: "Stateful E1 only",
  random_crash: "Random E1 only",
  stateful_query: "Stateful + query",
  without_mr6: "History without MR6",
};

/** The defects and divergences reported in the paper, in one list. */
export type Finding = {
  id: string;
  engine: string;
  title: string;
  kind: "defect" | "crash" | "divergence";
  window: string;
  status: string;
  oracle: string;
  detail: string;
};

export const FINDINGS: Finding[] = [
  {
    id: "D1",
    engine: "Qdrant",
    title: "Deleted points come back permanently",
    kind: "defect",
    window: "1.10.1 – 1.19.0",
    status: "Fixed upstream in 1.19.1 (PR #10364)",
    oracle: "O1, O4, MR1",
    detail:
      "Deletes made during an optimisation are lost when a settings change cancels it. The lost delete survives restarts and upgrades to a fixed release.",
  },
  {
    id: "D2",
    engine: "Qdrant",
    title: "Exact filtered search drops live points",
    kind: "defect",
    window: "1.10.1 – 1.18.0",
    status: "Fixed upstream in 1.18.1 (PR #9116)",
    oracle: "O5",
    detail: "A deleted-mask snapshot taken too early makes exact search skip points inserted while an optimisation starts.",
  },
  {
    id: "D3",
    engine: "Qdrant",
    title: "must_not ignored on indexed fields",
    kind: "defect",
    window: "1.15.0 – 1.19.2",
    status: "Fixed upstream in 1.20.0 (PR #11075); passes on 1.20.3",
    oracle: "MR4, MR5, MR6",
    detail: "must:[P], must_not:[P] matches nothing, yet returns every P-point once the field has a payload index.",
  },
  {
    id: "L1",
    engine: "LanceDB",
    title: "merge_insert stores both rows for one merge key",
    kind: "divergence",
    window: "≥ 0.21.0 – 0.42.1",
    status: "Contract unresolved",
    oracle: "C2 audit",
    detail: "A batch with the same id twice inserts both rows. The duplicate survives optimize() and reopen.",
  },
  {
    id: "L2",
    engine: "LanceDB",
    title: "Zero vector dropped from exact cosine search",
    kind: "divergence",
    window: "0.30.0 – 0.42.1",
    status: "Contract unresolved",
    oracle: "C8 audit",
    detail: "count_rows() is 2 but an exhaustive cosine search with limit 2 returns 1 row. 0.21–0.25 returned it first with NaN instead.",
  },
  {
    id: "K1",
    engine: "DuckDB-VSS",
    title: "Segfault: empty HNSW index compacted twice",
    kind: "crash",
    window: "≥ 1.4.4 – 2.0.1",
    status: "Observed in archived campaigns",
    oracle: "MR1 (idempotence)",
    detail: "Two PRAGMA hnsw_compact_index calls on an empty index crash the process in 30–95% of runs across variants on Linux and Windows.",
  },
  {
    id: "U1",
    engine: "All four",
    title: "Batch duplicate-ID semantics disagree",
    kind: "divergence",
    window: "current releases",
    status: "Under-specified contract",
    oracle: "C2 audit",
    detail: "Qdrant keeps the last row, DuckDB the first, Chroma raises an error, LanceDB keeps both.",
  },
  {
    id: "U2",
    engine: "Qdrant",
    title: "null in set_payload deletes the key",
    kind: "divergence",
    window: "1.10.1 – 1.20.3",
    status: "Under-specified contract",
    oracle: "O7, O4 (literal model)",
    detail: "upsert and overwrite store null; set_payload removes the key. Documentation is silent.",
  },
];
