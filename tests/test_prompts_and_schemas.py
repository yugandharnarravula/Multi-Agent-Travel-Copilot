"""Tests for the prompt registry and core schemas."""

from __future__ import annotations

import pytest

from agent.nodes.clarify import clarify_node
from agent.prompts import ACTIVE, active_versions, load
from agent.schemas import Itinerary, RouteSegment, TripRequest


def test_load_returns_versioned_prompt() -> None:
    p = load("intake")
    assert p.version == "intake_v1"
    assert p.role == "intake"
    assert "intake agent" in p.text.lower()


def test_all_active_prompts_exist() -> None:
    for role in ACTIVE:
        assert load(role).text  # non-empty


def test_load_unknown_role_raises() -> None:
    with pytest.raises(KeyError):
        load("does_not_exist")


def test_active_versions_snapshot() -> None:
    assert active_versions() == {
        "intake": "intake_v1",
        "structure": "structure_v1",
        "plan": "plan_v1",
        "critic": "critic_v1",
        "judge": "judge_v1",
    }


def test_trip_request_defaults() -> None:
    req = TripRequest()
    assert req.destination is None
    assert req.travel_style == "balanced"
    assert req.group_type == "solo"
    assert req.needs_clarification is False


def test_route_segment_alias() -> None:
    seg = RouteSegment(**{"from": "A", "to": "B", "duration_min": 5.0})
    assert seg.from_name == "A"
    assert seg.model_dump(by_alias=True)["from"] == "A"


def test_itinerary_has_new_fields() -> None:
    it = Itinerary(trip_title="X", destination="Paris", duration_days=3)
    dumped = it.model_dump()
    for key in ("warnings", "needs_clarification", "clarification_question", "prompt_versions"):
        assert key in dumped


def test_clarify_node_builds_clarification_payload() -> None:
    out = clarify_node(
        {
            "destination": "",
            "duration_days": 0,
            "clarification_question": "Where to?",
            "missing_info": ["no destination"],
        }
    )
    payload = out["final_payload"]
    assert payload["needs_clarification"] is True
    assert payload["clarification_question"] == "Where to?"
    assert payload["days"] == []
