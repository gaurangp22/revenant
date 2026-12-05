// Collects the experiment outputs under ../results into one JSON file that the
// dashboard imports at build time. Run automatically before `dev` and `build`.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, "..", "..");
const R = (...p) => path.join(ROOT, "results", ...p);
const readJSON = (p) => JSON.parse(fs.readFileSync(p, "utf8"));

function readCSV(p) {
  if (!fs.existsSync(p)) return [];
  const [head, ...rows] = fs.readFileSync(p, "utf8").trim().split(/\r?\n/);
  const cols = head.split(",");
  return rows.map((r) => Object.fromEntries(r.split(",").map((v, i) => [cols[i], v])));
}

const cmpVer = (a, b) => {
  const x = a.split(".").map(Number), y = b.split(".").map(Number);
  for (let i = 0; i < 3; i++) if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) - (y[i] || 0);
  return 0;
};

// ---- Qdrant longitudinal study
const all = readCSV(R("versions", "versions.csv"));
const noRb = Object.fromEntries(readCSV(R("versions_no_rebuild", "versions.csv")).map((r) => [r.server, r]));
const oracleCols = (r) =>
  Object.entries(r)
    .filter(([k, v]) => k.startsWith("n_") && v)
    .map(([k, v]) => ({ oracle: k.slice(2), n: Number(v) }))
    .sort((a, b) => b.n - a.n);
const versions = all
  .map((r) => ({
    server: r.server,
    client: r.client,
    all: Number(r.violating_sequences),
    n: Number(r.sequences),
    ops: Number(r.ops_executed),
    noRebuild: noRb[r.server] ? Number(noRb[r.server].violating_sequences) : null,
    oracles: oracleCols(r),
  }))
  .sort((a, b) => cmpVer(a.server, b.server));

const bAll = readCSV(R("bisect_fixed_client", "versions.csv"));
const bNo = Object.fromEntries(readCSV(R("bisect_no_rebuild", "versions.csv")).map((r) => [r.server, r]));
const bisect = bAll
  .map((r) => ({
    server: r.server,
    all: Number(r.violating_sequences),
    n: Number(r.sequences),
    noRebuild: bNo[r.server] ? Number(bNo[r.server].violating_sequences) : null,
  }))
  .sort((a, b) => cmpVer(a.server, b.server));

const d3 = readJSON(R("d3_versions.json")).map((v) => ({ server: v.server, bug: v.bug }));

const legacy = readJSON(path.join(ROOT, "scripts", "dashboard", "data.json"));
const ext = readJSON(R("journal", "qdrant_extended.json"));
const strip = (o) => {
  const { kinds, findings_sample, findings_summary, null_semantics, disabled_ops, weight_overrides, ...rest } = o;
  return rest;
};

const qdrant = {
  versions,
  bisect,
  d3,
  ablation: legacy.ablation,
  persistence: legacy.persistence,
  optimizer: legacy.optimizer,
  restartLegacy: legacy.restart,
  latest: {
    version: ext.version,
    d3Fixed: ext.d3_check.d3_fixed,
    distances: Object.fromEntries(Object.entries(ext.distances).map(([k, v]) => [k, strip(v)])),
    crashRestart: strip(ext.crash_restart),
    highdim: strip(ext.highdim_128),
    async: ext.async_concurrent,
    overhead: ext.overhead_sweep,
  },
};

// ---- Other engines
const multi = readJSON(R("journal", "multivdbms_campaigns.json"));
const duck = readJSON(R("journal", "duckdb_vss_campaigns.json"));
const campaigns = {
  ChromaDB: Object.fromEntries(Object.entries(multi.chromadb).map(([k, v]) => [k, { ...strip(v), findings: v.findings_summary }])),
  LanceDB: Object.fromEntries(Object.entries(multi.lancedb).map(([k, v]) => [k, { ...strip(v), findings: v.findings_summary }])),
  "DuckDB-VSS": Object.fromEntries(Object.entries(duck).filter(([, v]) => typeof v === "object").map(([k, v]) => [k, strip(v)])),
};

const seeded = readJSON(R("journal", "seeded_20faults.json"));

const out = {
  generated: new Date().toISOString(),
  qdrant,
  audit: readJSON(R("journal", "contract_audit.json")),
  probes: readJSON(R("journal", "deep_lifecycle_probes.json")),
  campaigns,
  crossPlatform: readJSON(R("journal", "cross_platform_confirmation.json")),
  seeded: {
    summary: seeded.summary,
    perFault: seeded.per_fault,
    statTests: seeded.stat_tests,
    faultLevel: seeded.fault_level_tests,
    d1Ablation: seeded.d1_ablation_stats,
  },
};

fs.mkdirSync(path.join(HERE, "..", "data"), { recursive: true });
fs.writeFileSync(path.join(HERE, "..", "data", "results.json"), JSON.stringify(out, null, 1));
console.log(`synced results.json (${versions.length} releases, ${Object.keys(seeded.per_fault).length} seeded faults)`);
