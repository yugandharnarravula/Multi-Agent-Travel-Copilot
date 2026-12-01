"""Tests for the LLM intake node and its deterministic guards/fallback."""

from __future__ import annotations

from agent.nodes.intake import intake_node_factory
from agent.schemas import TripRequest
from tests.fakes import FakeLLM


def test_intake_maps_trip_request() -> None:
    req = TripRequest(
        destination="Lisbon",
        duration_days=4,
        travel_style="luxury",
        group_type="couple",
        goals=["food", "nightlife"],
    )
    node = intake_node_factory(FakeLLM([req]))
    out = node({"user_query": "4 lux days in Lisbon with my partner", "include_weather": True, "include_budget": True})

    assert out["destination"] == "Lisbon"
    assert out["duration_days"] == 4
    assert out["travel_style"] == "luxury"
    assert out["group_type"] == "couple"
    assert out["intake_source"] == "llm"
    assert out["needs_clarification"] is False
    assert out["route_plan"] == {"needs_discovery": True, "needs_weather": True, "needs_budget": True}
    assert out["prompt_versions"]["intake"] == "intake_v1"


def test_intake_respects_opt_outs() -> None:
    node = intake_node_factory(FakeLLM([TripRequest(destination="Rome", duration_days=2)]))
    out = node({"user_query": "Rome 2 days", "include_weather": False, "include_budget": False})
    assert out["route_plan"] == {"needs_discovery": True, "needs_weather": False, "needs_budget": False}


def test_intake_default_duration_when_missing() -> None:
    node = intake_node_factory(FakeLLM([TripRequest(destination="Rome", duration_days=None)]))
    out = node({"user_query": "Rome please", "duration_days": 5})
    assert out["duration_days"] == 5


def test_intake_guard_flags_missing_destination() -> None:
    node = intake_node_factory(FakeLLM([TripRequest(destination=None, duration_days=3)]))
    out = node({"user_query": "somewhere nice"})
    assert out["needs_clarification"] is True
    assert "no destination" in out["missing_info"]
    assert out["clarification_question"]


def test_intake_guard_flags_impossible_duration() -> None:
    node = intake_node_factory(FakeLLM([TripRequest(destination="Paris", duration_days=60)]))
    out = node({"user_query": "Paris for 60 days"})
    assert out["needs_clarification"] is True
    assert any("maximum" in m for m in out["missing_info"])


def test_intake_falls_back_to_regex_on_llm_failure() -> None:
    node = intake_node_factory(FakeLLM([ValueError("boom"), ValueError("boom")]))
    out = node({"user_query": "Plan a trip to Tokyo for 5 days", "include_weather": True, "include_budget": True})
    assert out["intake_source"] == "regex_fallback"
    assert out["destination"] == "Tokyo"
    assert out["duration_days"] == 5
    assert out["needs_clarification"] is False
