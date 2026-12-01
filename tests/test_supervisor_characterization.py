"""Characterization tests for the keyword supervisor routing."""

from __future__ import annotations

from agent.nodes.supervisor import supervisor_node


def test_plan_trip_turns_everything_on() -> None:
    out = supervisor_node({"user_query": "Plan a trip to Paris"})
    assert out["route_plan"] == {
        "needs_discovery": True,
        "needs_weather": True,
        "needs_budget": True,
    }


def test_weather_only_query() -> None:
    out = supervisor_node({"user_query": "What is the weather in Rome"})
    rp = out["route_plan"]
    assert rp["needs_weather"] is True
    assert rp["needs_discovery"] is False
    assert rp["needs_budget"] is False


def test_budget_keywords() -> None:
    out = supervisor_node({"user_query": "estimate hotel cost and currency"})
    assert out["route_plan"]["needs_budget"] is True


def test_empty_query_all_off() -> None:
    out = supervisor_node({"user_query": ""})
    assert out["route_plan"] == {
        "needs_discovery": False,
        "needs_weather": False,
        "needs_budget": False,
    }
