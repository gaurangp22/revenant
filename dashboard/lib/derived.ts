import { data } from "./data";
import { cmpVer } from "./stats";
import type { ReleasePoint, GridRow } from "@/components/charts";

const q = data.qdrant;

/** The 16 releases with full campaign data (12 main + 4 bisection-only), ordered. */
export function releasePoints(): ReleasePoint[] {
  const m = new Map<string, ReleasePoint>();
  for (const b of q.bisect) m.set(b.server, { v: b.server, all: b.all, n: b.n, noRebuild: b.noRebuild, bisect: true });
  for (const v of q.versions) m.set(v.server, { v: v.server, all: v.all, n: v.n, noRebuild: v.noRebuild });
  return [...m.values()].sort((a, b) => cmpVer(a.v, b.v));
}

/** All 23 distinct releases and which defect reproduces on each. */
export function defectGrid(): { versions: string[]; rows: GridRow[] } {
  const latest = q.latest.version;
  const vs = new Set<string>([latest]);
  releasePoints().forEach((p) => vs.add(p.v));
  q.d3.forEach((d) => vs.add(d.server));
  const versions = [...vs].sort(cmpVer);

  const d1: GridRow["cells"] = {}, d2: GridRow["cells"] = {}, d3: GridRow["cells"] = {};
  for (const p of releasePoints()) {
    d1[p.v] = p.all > 0 ? "bug" : "clean";
    if (p.noRebuild != null) d2[p.v] = p.noRebuild > 0 ? "bug" : "clean";
  }
  for (const d of q.d3) d3[d.server] = d.bug ? "bug" : "clean";
  d1[latest] = "clean";
  d2[latest] = "clean";
  d3[latest] = q.latest.d3Fixed ? "clean" : "bug";
  return {
    versions,
    rows: [
      { id: "D1", label: "lost delete / resurrection", cells: d1 },
      { id: "D2", label: "exact filtered search", cells: d2 },
      { id: "D3", label: "must_not on indexed field", cells: d3 },
    ],
  };
}

export const seededFaults = () =>
  Object.keys(data.seeded.perFault).map((k) => {
    const [id, ...rest] = k.split("_");
    return { key: k, id, label: rest.join(" ").replace(/\bvs\b/g, "vs.") };
  });

export const totals = () => {
  const camp = Object.values(data.campaigns).flatMap((m) => Object.values(m));
  const otherOps = camp.reduce((s, c) => s + c.ops_executed, 0);
  const otherSeq = camp.reduce((s, c) => s + c.sequences, 0);
  const qOps = q.versions.reduce((s, v) => s + v.ops, 0);
  const qSeq = q.versions.reduce((s, v) => s + v.n, 0) + q.bisect.filter((b) => !q.versions.find((v) => v.server === b.server)).reduce((s, b) => s + b.n, 0);
  const latestCamp = [...Object.values(q.latest.distances), q.latest.crashRestart, q.latest.highdim];
  const lOps = latestCamp.reduce((s, c) => s + c.ops_executed, 0);
  const lSeq = latestCamp.reduce((s, c) => s + c.sequences, 0) + q.latest.async.sequences;
  return { releases: defectGrid().versions.length, sequences: qSeq + otherSeq + lSeq, opsKnown: qOps + otherOps + lOps };
};
