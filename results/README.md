# Evidence guide

## Current paper

| File in journal/ | Role |
|---|---|
| environment.json | Interpreter, platform, dependencies, configurations and seed starts |
| runs.jsonl | 420 fault runs and three fault-free controls. Each row records the first signal, timings and reduced trace when available |
| seeded_20faults.json | Seven configurations, first-signal counts, paired tests and sequence-to-detection vectors |
| seeded_rows.tex | Generated LaTeX rows verified by `tests/test_evidence.py` |
| seeded_original.json | Earlier five-configuration summary retained for comparison |
| local_control/ | Qdrant Python client in-memory control, distinct from server campaigns |
| qdrant_extended.json | Archived extended Qdrant regimes and timings |
| contract_audit.json, multivdbms_campaigns.json | Archived native API and cross-engine measurements |
| deep_lifecycle_probes.json, cross_platform_confirmation.json, duckdb_vss_*.json | Storage-engine lifecycle probes (re-verified with HNSW plan detection) and cross-platform confirmation logs |

The primary endpoint is at least one finding per fault over three seeds. The paper reports two-sided exact paired McNemar tests with Holm adjustment across six comparisons. A tie with no discordances gets p = 1. The retained one-sided, Wilcoxon and run-level statistics are exploratory. A missed run has a sequence penalty of 81 in the legacy timing comparison. Actual elapsed seconds are recorded separately and include parallel execution. Comparisons share the same faults and seeds. The 20 faults are a selected regression suite.

## Historical campaign index

The section numbers below refer to earlier drafts. Use the file names to identify the archived measurements.

| Folder | What it is | Used in the paper |
|---|---|---|
| `final_prelim/` | Seeded-fault study (E1), fault-free and local-mode false-alarm runs (E2, E3), generation quality (E4), Figure 1 | Section 5.2 |
| `final_server/` | Qdrant 1.19.1 server, 40 sequences, all oracles and relations, null semantics as the server behaves | Section 5.3 |
| `final_null/` | Same server, 20 sequences, model follows the literal reading of the documentation (null is stored); minimised reproducers | Section 5.3 |
| `final_optimizer_activity.json` | Optimiser runs and collection status during 10 instrumented server sequences | Section 5.3 |
| `server_smoke/` | Earlier server run made before MR4 was changed to compare the server with itself; MR4 fires on seeds 12 and 14 because of the null behaviour | Section 5.3 (MR4 remark) |
| `versions_preliminary/` | The same 40 sequences on the latest patch of every Qdrant minor release from 1.10 to 1.19, each with its matching client. **Preliminary:** releases 1.10 to 1.18 report many violations that 1.19.1 does not; the cause has not been established | Future work only |

Each campaign folder contains `summary.json` (counts, coverage, semantics used), `findings.jsonl` (one line per
violation) and `repro_*.py` (stand-alone reproducers, run as `python repro_X.py <server URL>`).

## Added for the final paper

| Folder / file | What it is | Paper |
|---|---|---|
| `versions/`, `versions_no_rebuild/` | 12 releases with their own client, 40 sequences each, with and without the index rebuild | Table 6, Fig. 3 |
| `bisect_fixed_client/`, `bisect_no_rebuild/` | 1.17.0-1.19.2 driven by client 1.19.1 (client/server cross-check and bisection) | Section 7.2 |
| `real_bug/` | ablation and minimisation on 1.19.0 (`real_bug.csv`, one folder per configuration) | Table 7 |
| `persistence.json` | a lost deletion after idle, restart and upgrade to 1.19.2 | Section 7.2 |
| `second_defect_1.18.0_shrink/` | minimisation attempt for D2 on 1.18.0 | Section 7.2 |
| `current_Dot/`, `current_Cosine/`, `current_Euclid/` | 1.19.2, 100 sequences per distance (finds D3) | Section 7.2 |
| `current_restart/`, `restart_1.19.1/`, `restart_1.19.0_no_rebuild/` | crash-restart campaigns | Section 7.3 |
| `current_optimizer_activity.json` | optimiser runs and collection status on 1.19.2 | Section 7.3 |
| `d3_versions.json` | D3 checked on 22 releases | Section 7.2 |
| `qdrant_d1_supplementary.json` | D1 ablation, persistence, optimiser and restart summaries collected from the files above, read by the dashboard | Section 7.2 |
| `versions_preliminary/` | the earlier run of the version study (superseded by `versions/`) | none |
