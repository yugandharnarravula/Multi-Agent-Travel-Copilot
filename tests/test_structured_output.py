"""Tests for structured output + single repair retry."""

from __future__ import annotations

from agent.schemas import TripRequest
from agent.structured_output import structured_invoke
from tests.fakes import FakeLLM


def _msgs():
    from langchain_core.messages import HumanMessage

    return [HumanMessage(content="hi")]


def test_success_first_try() -> None:
    llm = FakeLLM([TripRequest(destination="Paris", duration_days=3)])
    res = structured_invoke(llm, TripRequest, _msgs())
    assert res.failed is False
    assert res.repairs == 0
    assert res.value.destination == "Paris"
    assert llm.last_method == "json_schema"


def test_repairs_once_then_succeeds() -> None:
    llm = FakeLLM([ValueError("bad json"), TripRequest(destination="Rome", duration_days=2)])
    res = structured_invoke(llm, TripRequest, _msgs())
    assert res.failed is False
    assert res.repairs == 1
    assert res.value.destination == "Rome"


def test_fails_after_exhausting_repairs() -> None:
    llm = FakeLLM([ValueError("x"), ValueError("y")])
    res = structured_invoke(llm, TripRequest, _msgs(), max_repairs=1)
    assert res.failed is True
    assert res.value is None
    assert res.repairs == 1
