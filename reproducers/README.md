# Reproducers for the three Qdrant defects in the paper

| Defect | Affected releases | Fixed in | Reproducer |
|---|---|---|---|
| D1: deletions and overwrites made during an optimisation are lost when `update_collection` cancels it (deleted points come back, counts too high, stale payloads) | 1.10.1 (oldest tested) to 1.19.0 | 1.19.1, PR #10364 | `results/real_bug/vecc_shrink/repro_*.py` (self-checking; run `python repro_X.py <url> 10`) |
| D2: exact filtered search drops live points while an optimisation starts (scroll and count still return them) | 1.10.1 to 1.18.0 | 1.18.1 (window contains PR #9116) | `results/second_defect_1.18.0_shrink/repro_*.py` |
| D3: a `must_not` condition equal to the only positive condition is ignored when the field has a payload index | 1.15.0 to 1.19.2 (latest release on 14 Oct 2026) | development branch, PR #11075 (10 Oct 2026), not yet released | `d3_must_not_ignored_with_index.py` |

D1 and D2 depend on background timing: run the self-checking reproducers several times
(`python repro.py http://localhost:6333 10`). D3 is deterministic:

    python reproducers/d3_must_not_ignored_with_index.py http://localhost:6333

On an affected release the `indexed=True` rows for `must a, must_not a` and `should [a], must_not a`
return points 1 and 2; the correct answer (and the `indexed=False` rows) is the empty list.
