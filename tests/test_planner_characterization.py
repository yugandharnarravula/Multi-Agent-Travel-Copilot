"""Characterization tests for the regex planner.

These pin the CURRENT behavior of the regex-based planner so that the Phase 1
switch to an LLM intake agent (with the regex kept as a fallback) does not
silently change extraction for the fallback path.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from agent.nodes.planner import (
    _extract_days,
    _extract_destination,
    _extract_start_date,
    planner_node,
)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Plan a trip to Paris for 5 days", "Paris"),
        ("I want to travel to Tokyo with my family", "Tokyo"),
        ("visit New York City", "New York City"),
        ("go to Bangkok for 3 days", "Bangkok"),
        ("itinerary for Rome", "Rome"),
    ],
)
def test_extract_destination(query: str, expected: str) -> None:
    assert _extract_destination(query) == expected


def test_extract_destination_none_when_no_pattern() -> None:
    assert _extract_destination("hello there") is None


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("5 days in Paris", 5),
        ("a 10 day trip", 10),
        ("one week vacation", None),
        ("no duration here", None),
    ],
)
def test_extract_days(query: str, expected: int | None) -> None:
    assert _extract_days(query) == expected


def test_extract_start_date_iso() -> None:
    assert _extract_start_date("trip from 2026-04-10") == "2026-04-10"


def test_extract_start_date_month_name_defaults_current_year() -> None:
    result = _extract_start_date("starting April 10")
    assert result == f"{datetime.now().year}-04-10"


def test_extract_start_date_none() -> None:
    assert _extract_start_date("sometime soon") is None


def test_planner_node_full_extraction() -> None:
    state = {"user_query": "Plan a luxury trip to Paris for 5 days with my family"}
    out = planner_node(state)

    assert out["destination"] == "Paris"
    assert out["duration_days"] == 5
    assert out["travel_style"] == "luxury"
    assert out["group_type"] == "family"


def test_planner_node_defaults_when_nothing_matches() -> None:
    out = planner_node({"user_query": "hello"})

    assert out["destination"] == "the requested destination"
    assert out["duration_days"] == 3
    assert out["travel_style"] == "balanced"
    assert out["group_type"] == "solo"
    assert out["trip_start_date"] is None


def test_planner_node_collects_goals() -> None:
    out = planner_node({"user_query": "trip to Lisbon with food and nightlife and beaches"})
    assert set(out["goals"]) == {"food", "nightlife", "beaches"}
