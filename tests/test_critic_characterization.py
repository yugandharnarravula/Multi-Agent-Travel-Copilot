"""Tests for the LLM-as-judge + deterministic critic and its revision loop."""

from __future__ import annotations

from agent.nodes.critic import MAX_REVISIONS, critic_node_factory
from agent.schemas import Critique
from tests.fakes import FakeLLM


def _state(days: int = 2, revision: int = 0, items=("A", "B")):
    return {
        "duration_days": days,
        "revision": revision,
        "day_plans": [{"day": d + 1, "items": [{"name": n, "type": "attraction"} for n in items]} for d in range(days)],
    }


def test_clean_plan_is_approved() -> None:
    node = critic_node_factory(FakeLLM([Critique(scores={"relevance": 0.9}, needs_revision=False)]))
    out = node(_state(items=("A", "B")))
    # distinct items per day but same across days -> duplicates are advisory only;
    # with LLM not requesting revision and day count correct, it finalizes.
    assert out["approved"] is True
    assert out["needs_revision"] is False
    assert out["critique_scores"] == {"relevance": 0.9}


def test_llm_revision_honored_only_with_low_score() -> None:
    # needs_revision=True AND a failing dimension (<0.5) -> revise.
    node = critic_node_factory(
        FakeLLM([Critique(scores={"relevance": 0.3}, issues=["too generic"], needs_revision=True)])
    )
    out = node(_state(revision=0))
    assert out["needs_revision"] is True
    assert out["approved"] is False
    assert out["revision"] == 1


def test_llm_revision_ignored_when_scores_are_fine() -> None:
    # Over-eager model: needs_revision=True but every score >= 0.5 -> do NOT loop.
    node = critic_node_factory(FakeLLM([Critique(scores={"relevance": 0.8, "coherence": 0.9}, needs_revision=True)]))
    out = node(_state(revision=0))
    assert out["needs_revision"] is False
    assert out["approved"] is True
    assert out["revision"] == 0


def test_revision_budget_is_bounded() -> None:
    node = critic_node_factory(FakeLLM([Critique(needs_revision=True)]))
    out = node(_state(revision=MAX_REVISIONS))
    # Out of budget -> stop looping, finalize.
    assert out["needs_revision"] is False
    assert out["approved"] is True


def test_deterministic_empty_day_forces_revision() -> None:
    node = critic_node_factory(FakeLLM([Critique(needs_revision=False)]))
    state = {"duration_days": 2, "revision": 0, "day_plans": [{"day": 1, "items": []}, {"day": 2, "items": []}]}
    out = node(state)
    assert out["needs_revision"] is True
    assert any("no items" in i for i in out["revision_issues"])


def test_critic_degrades_when_llm_fails() -> None:
    node = critic_node_factory(FakeLLM([ValueError("x"), ValueError("y")]))
    out = node(_state())
    # LLM failed, no deterministic issues -> finalize without crashing.
    assert out["approved"] is True
    assert out["critique_scores"] == {}
