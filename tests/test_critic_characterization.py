"""Characterization tests for the field-existence critic.

The current critic performs no LLM judgment: it only checks that required
sections are present and never routes back for a revision. Phase 3 replaces it
with a real LLM-as-judge + validators loop; these tests document the old
behavior so the change is explicit.
"""

from __future__ import annotations

from agent.nodes.critic import critic_node


def test_missing_day_plans_not_approved() -> None:
    out = critic_node({"route_plan": {}})
    assert out["approved"] is False
    assert "day_plans" in out["critique"]


def test_missing_weather_when_required() -> None:
    state = {
        "day_plans": [{"day": 1}],
        "route_plan": {"needs_weather": True, "needs_budget": False},
        "weather": "",
    }
    out = critic_node(state)
    assert out["approved"] is False
    assert "weather" in out["critique"]


def test_all_present_approved() -> None:
    state = {
        "day_plans": [{"day": 1}],
        "route_plan": {"needs_weather": True, "needs_budget": True},
        "weather": "sunny",
        "budget": "100 USD",
    }
    out = critic_node(state)
    assert out["approved"] is True
    assert out["critique"] == "Good enough to finalize"
