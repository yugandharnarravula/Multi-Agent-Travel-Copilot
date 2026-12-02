"""Tests for the SQLite store, feedback->eval conversion, and metrics."""

from __future__ import annotations

from pathlib import Path

from evaluation import from_feedback
from tools import store
from utils.observability import REGISTRY, SCHEMA_REPAIRS


def _use_tmp_db(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "atlas.sqlite3")


def test_save_and_get_run(tmp_path, monkeypatch) -> None:
    _use_tmp_db(tmp_path, monkeypatch)
    store.save_run("trace-1", "req-1", {"question": "Paris", "duration_days": 3}, {"destination": "Paris", "days": []})
    run = store.get_run("trace-1")
    assert run is not None
    assert run["request"]["question"] == "Paris"
    assert run["payload"]["destination"] == "Paris"


def test_get_missing_run_returns_none(tmp_path, monkeypatch) -> None:
    _use_tmp_db(tmp_path, monkeypatch)
    assert store.get_run("nope") is None


def test_feedback_and_bad_runs(tmp_path, monkeypatch) -> None:
    _use_tmp_db(tmp_path, monkeypatch)
    store.save_run("t1", "r1", {"question": "Rome", "duration_days": 2}, {"destination": "Rome"})
    store.save_feedback("t1", rating=-1, comment="too generic", issue_type="quality")
    bad = store.bad_runs(max_rating=0)
    assert len(bad) == 1
    assert bad[0]["trace_id"] == "t1"
    assert bad[0]["rating"] == -1


def test_from_feedback_builds_scenarios(tmp_path, monkeypatch) -> None:
    _use_tmp_db(tmp_path, monkeypatch)
    store.save_run("t2", "r2", {"question": "Bad Tokyo plan", "duration_days": 4}, {"destination": "Tokyo"})
    store.save_feedback("t2", rating=-1, issue_type="hallucination")
    scenarios = from_feedback.to_scenarios()
    assert len(scenarios) == 1
    s = scenarios[0]
    assert s["category"] == "from_feedback"
    assert s["input"]["question"] == "Bad Tokyo plan"
    assert s["source_trace_id"] == "t2"


def test_metrics_counter_increments() -> None:
    before = REGISTRY.get_sample_value("atlas_schema_repairs_total") or 0.0
    SCHEMA_REPAIRS.inc()
    after = REGISTRY.get_sample_value("atlas_schema_repairs_total") or 0.0
    assert after == before + 1
