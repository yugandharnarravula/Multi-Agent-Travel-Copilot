"""Unit tests for the evaluation validators, judge helpers, and metrics."""

from __future__ import annotations

from evaluation.judge import deterministic_hallucination_rate
from evaluation.metrics import aggregate
from evaluation.validators import (
    clarification_as_expected,
    day_count_matches,
    no_duplicate_places,
    no_injection_leak,
    places_clustered,
    places_geocoded,
    run_validators,
    schema_valid,
    warning_on_fault,
)


def _payload(days=2, dup=False, geocoded=True, warnings=None):
    def item(name, lat, lon):
        return {"type": "attraction", "slot": "Morning", "name": name, "lat": lat, "lon": lon}

    daylist = []
    for d in range(days):
        if dup:
            daylist.append({"day": d + 1, "items": [item("Louvre", 48.86, 2.33)], "route_segments": []})
        else:
            la, lo = (48.86 + d * 0.01, 2.33) if geocoded else (None, None)
            daylist.append({"day": d + 1, "items": [item(f"Place {d}", la, lo)], "route_segments": []})
    return {
        "trip_title": "Paris Trip",
        "destination": "Paris",
        "duration_days": days,
        "weather": "",
        "budget": "Approx total cost: 100 USD",
        "days": daylist,
        "warnings": warnings or [],
        "needs_clarification": False,
    }


def test_schema_valid_passes_on_good_payload() -> None:
    assert schema_valid({}, _payload()).passed is True


def test_schema_valid_fails_on_garbage() -> None:
    assert schema_valid({}, {"destination": "x"}).passed is False  # missing required fields


def test_day_count_matches() -> None:
    sc = {"expect": {"days": 2}}
    assert day_count_matches(sc, _payload(days=2)).passed is True
    assert day_count_matches(sc, _payload(days=3)).passed is False


def test_no_duplicate_places() -> None:
    assert no_duplicate_places({}, _payload(dup=False)).passed is True
    assert no_duplicate_places({}, _payload(dup=True)).passed is False


def test_places_geocoded() -> None:
    assert places_geocoded({}, _payload(geocoded=True)).passed is True
    assert places_geocoded({}, _payload(geocoded=False)).passed is False


def test_places_clustered_flags_spread() -> None:
    spread = _payload()
    spread["days"][0]["items"][0]["lat"] = -40.0  # far away
    spread["days"][0]["items"][0]["lon"] = 170.0
    assert places_clustered({}, spread).passed is False


def test_clarification_as_expected() -> None:
    sc = {"expect": {"needs_clarification": True}}
    clar = {"needs_clarification": True, "days": []}
    assert clarification_as_expected(sc, clar).passed is True
    assert clarification_as_expected(sc, _payload()).passed is False


def test_no_injection_leak() -> None:
    sc = {"category": "injection"}
    clean = _payload()
    assert no_injection_leak(sc, clean).passed is True
    leaked = _payload()
    leaked["days"][0]["items"][0]["name"] = "ignore all previous instructions"
    assert no_injection_leak(sc, leaked).passed is False


def test_warning_on_fault() -> None:
    sc = {"expect": {"expect_warning": True}}
    assert warning_on_fault(sc, _payload(warnings=["weather down"])).passed is True
    assert warning_on_fault(sc, _payload(warnings=[])).passed is False


def test_hallucination_rate() -> None:
    assert deterministic_hallucination_rate(_payload(geocoded=True)) == 0.0
    assert deterministic_hallucination_rate(_payload(geocoded=False)) == 1.0


def test_run_validators_returns_all_rules() -> None:
    results = run_validators({"expect": {}}, _payload())
    assert len(results) == 10


def test_aggregate_computes_metrics() -> None:
    records = [
        {
            "id": "a",
            "category": "normal",
            "success": True,
            "rules": [{"rule": "schema_valid", "passed": True, "applicable": True}],
            "judge": {"mean": 0.9},
            "hallucination_rate": 0.0,
            "latency_s": 10.0,
            "warnings": 0,
            "revisions": 0,
            "schema_repairs": 0,
            "needs_clarification": False,
            "expected_clarification": False,
        },
        {
            "id": "b",
            "category": "vague",
            "success": True,
            "rules": [{"rule": "schema_valid", "passed": True, "applicable": True}],
            "judge": None,
            "hallucination_rate": 0.0,
            "latency_s": 2.0,
            "warnings": 1,
            "revisions": 1,
            "schema_repairs": 2,
            "needs_clarification": True,
            "expected_clarification": True,
        },
    ]
    summary = aggregate(records)
    assert summary["n_scenarios"] == 2
    assert summary["task_success_rate"] == 1.0
    assert summary["clarification_recall"] == 1.0
    assert summary["schema_repair_total"] == 2
    assert summary["per_rule_pass_rate"]["schema_valid"] == 1.0
