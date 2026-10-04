# Result files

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
