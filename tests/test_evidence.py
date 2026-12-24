"""Regression checks for the archived paired simulator experiment."""
import json
from pathlib import Path

import pytest
from experiments.journal_seeded_stats import summarize, write_rows


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "results" / "journal"


def test_published_table_and_controls(tmp_path):
    results = summarize(DATA)
    write_rows(tmp_path, results)
    assert (tmp_path / "seeded_rows.tex").read_text() == (DATA / "seeded_rows.tex").read_text()
    saved = json.loads((DATA / "seeded_20faults.json").read_text())
    assert saved["summary"] == json.loads(json.dumps(results["summary"]))
    assert saved["per_fault"] == results["per_fault"]
    for name, test in results["fault_level_tests"].items():
        assert test["holm"] == pytest.approx(saved["fault_level_tests"][name]["holm"])
    for arm in results["summary"].values():
        assert arm["query_first"] + arm["relation_first"] + arm["exceptions"] == arm["detected_runs"]
    assert sum(row["executed"] for row in results["controls"]) == 36036
    assert all(not row["findings"] and not row["warnings"] for row in results["controls"])


def test_controlled_comparisons():
    arms = json.loads((DATA / "environment.json").read_text())["configs"]
    assert arms["stateful_query"] == dict(arms["random_full"], gen="stateful")
    history = arms["mr_only"]
    relations = [r for r in history["relations"] if not r.startswith("MR6_")]
    assert len(relations) == len(history["relations"]) - 1
    assert arms["without_mr6"] == dict(history, relations=relations)


def test_refuse_duplicate_run(tmp_path):
    (tmp_path / "environment.json").write_bytes((DATA / "environment.json").read_bytes())
    records = (DATA / "runs.jsonl").read_text().splitlines()
    records[1] = records[0]
    (tmp_path / "runs.jsonl").write_text("\n".join(records))
    with pytest.raises(ValueError, match="duplicated"):
        summarize(tmp_path)
