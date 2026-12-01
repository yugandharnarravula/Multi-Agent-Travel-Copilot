"""Tests for LLM usage tracking and cost estimation."""

from __future__ import annotations

from types import SimpleNamespace

from utils.llm.usage import UsageTracker, estimate_cost_usd


def test_estimate_cost_unknown_model_returns_none() -> None:
    cost, estimated = estimate_cost_usd("totally-unknown-model", 1000, 1000)
    assert cost is None
    assert estimated is False


def test_estimate_cost_known_but_unverified_is_flagged() -> None:
    # gpt-oss-120b is in the table with verified=False.
    cost, estimated = estimate_cost_usd("openai/gpt-oss-120b", 1000, 1000)
    assert cost is not None
    assert estimated is True


def test_usage_tracker_accumulates_tokens() -> None:
    tracker = UsageTracker(provider="groq", model="openai/gpt-oss-120b")
    tracker.on_llm_start()
    fake_response = SimpleNamespace(
        llm_output={
            "model_name": "openai/gpt-oss-120b",
            "token_usage": {"prompt_tokens": 120, "completion_tokens": 45},
        },
        generations=[],
    )
    tracker.on_llm_end(fake_response)
    assert tracker.usage.input_tokens == 120
    assert tracker.usage.output_tokens == 45
    assert tracker.usage.calls == 1
    assert tracker.usage.cost_estimated is True
