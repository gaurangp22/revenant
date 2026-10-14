"use client";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

export type Version = { server: string; client: string; all: number; no_rebuild: number; all_n: number; no_rebuild_n: number };
export type Ablation = { config: string; label: string; violating: number; sequences: number };
export type Faults = { names: string[]; long: string[]; configs: string[]; matrix: number[][]; runs_per_cell: number };
export type Shrink = { fault: string; from: number; to: number };
export type D3Ver = {
  server: string;
  bug: boolean;
  plain: { scroll: number[]; count: number; search: number[] };
  indexed: { scroll: number[]; count: number; search: number[] };
};
export type Stage = { status: string; points: number; expected_points: number; count: number; resurrected: number[]; missing: number[] };
export type Persistence = {
  server: string;
  upgrade_to: string;
  minimised_len: number;
  ops: string[];
  deleted_ids: number[];
  expected_live: number;
  at_failure: Stage;
  after_idle: Stage;
  after_restart_same_version: Stage;
  after_upgrade: Stage;
};
export type Defect = { id: string; title: string; what: string; from: string; to: string; fixed: string; fix_ref: string; status: string };
export type Data = {
  versions: Version[];
  bisect: { server: string; all: number; no_rebuild: number }[];
  ablation: Ablation[];
  faults: Faults;
  seeded_shrink: Shrink[];
  real_shrink_lengths: number[];
  persistence: Persistence;
  d3_versions: D3Ver[];
  current: Record<string, { sequences: number; ops: number; findings: number }>;
  restart: { sequences: number; restarts: number; findings: number };
  optimizer: {
    server_version: string;
    sequences: number;
    ops_executed: number;
    violations: number;
    completed: number;
    cancelled: number;
    queries: number;
    queries_by_status: Record<string, number>;
    share_queries_during_optimisation: number;
    optimiser_runs: Record<string, number>;
  };
  defects: Defect[];
};

const Ctx = createContext<Data | null>(null);

export function DataProvider({ children }: { children: ReactNode }) {
  const [data, setData] = useState<Data | null>(null);
  useEffect(() => {
    let alive = true;
    const load = (n: number) =>
      fetch("/data.json", { cache: "no-store" })
        .then((r) => r.json())
        .then((d) => alive && setData(d))
        .catch(() => alive && n < 5 && setTimeout(() => load(n + 1), 1500));
    load(0);
    return () => {
      alive = false;
    };
  }, []);
  return <Ctx.Provider value={data}>{children}</Ctx.Provider>;
}

export const useData = () => useContext(Ctx);

/** Compare dotted versions numerically. */
export function cmpVer(a: string, b: string) {
  const x = a.split(".").map(Number);
  const y = b.split(".").map(Number);
  for (let i = 0; i < Math.max(x.length, y.length); i++) {
    const d = (x[i] || 0) - (y[i] || 0);
    if (d) return d;
  }
  return 0;
}

export const fmt = (n: number) => n.toLocaleString("en-US");
