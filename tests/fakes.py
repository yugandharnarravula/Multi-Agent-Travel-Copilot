"""Lightweight fakes for testing LLM nodes without network calls."""

from __future__ import annotations

from typing import Any


class _FakeStructuredRunnable:
    def __init__(self, results: list[Any]) -> None:
        self._results = list(results)
        self.calls = 0

    def invoke(self, _messages: Any, config: Any = None, **_kwargs: Any) -> Any:
        # Repeat the last result once the list is exhausted.
        idx = min(self.calls, len(self._results) - 1)
        result = self._results[idx]
        self.calls += 1
        if isinstance(result, Exception):
            raise result
        return result


class FakeLLM:
    """Stands in for a chat model.

    ``results`` is a list consumed across successive ``invoke`` calls on the
    structured runnable; entries may be Pydantic objects (returned) or
    Exceptions (raised), which lets tests exercise the repair/fallback paths.
    """

    def __init__(self, results: list[Any]) -> None:
        self._results = results
        self.last_method: str | None = None

    def with_structured_output(self, _schema: Any, method: str | None = None) -> _FakeStructuredRunnable:
        self.last_method = method
        return _FakeStructuredRunnable(self._results)
