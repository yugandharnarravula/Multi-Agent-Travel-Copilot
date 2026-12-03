"""Tests for provider-aware structured-output method selection."""

from __future__ import annotations

from agent.structured_output import preferred_methods


class _ChatGroq:
    pass


class _ChatOpenAI:
    pass


class _ChatAnthropic:
    pass


class _Other:
    pass


def test_groq_prefers_json_schema() -> None:
    assert preferred_methods(_ChatGroq())[0] == "json_schema"


def test_openai_prefers_function_calling() -> None:
    assert preferred_methods(_ChatOpenAI())[0] == "function_calling"


def test_anthropic_prefers_function_calling() -> None:
    assert preferred_methods(_ChatAnthropic())[0] == "function_calling"


def test_unknown_falls_back_to_both() -> None:
    methods = preferred_methods(_Other())
    assert set(methods) == {"json_schema", "function_calling"}
