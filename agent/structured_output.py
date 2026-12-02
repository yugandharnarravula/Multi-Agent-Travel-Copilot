"""Provider-native structured output with a single repair retry.

Wraps ``llm.with_structured_output(..., method="json_schema")`` so every LLM
node gets a validated Pydantic object instead of hand-parsed JSON. If the first
call fails validation, we retry ONCE, feeding the validation error back to the
model. The number of repairs used is returned so callers can log a
schema-repair rate.
"""

from __future__ import annotations

import logging
from typing import TypeVar

from langchain_core.messages import BaseMessage, HumanMessage
from pydantic import BaseModel

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class StructuredResult:
    """Outcome of a structured call."""

    def __init__(self, value: BaseModel | None, repairs: int, failed: bool) -> None:
        self.value = value
        self.repairs = repairs
        self.failed = failed


def structured_invoke(
    llm,
    schema: type[T],
    messages: list[BaseMessage],
    *,
    max_repairs: int = 1,
) -> StructuredResult:
    """Invoke ``llm`` constrained to ``schema``; retry once on failure.

    Returns a :class:`StructuredResult`. On total failure ``value`` is None and
    ``failed`` is True — the caller is expected to degrade gracefully (e.g. fall
    back to a deterministic path) rather than crash.
    """
    from utils.llm.usage import UsageTracker
    from utils.observability import LLM_CALLS, LLM_TOKENS, SCHEMA_REPAIRS, span

    structured = llm.with_structured_output(schema, method="json_schema")
    tracker = UsageTracker()

    last_err: str | None = None
    with span("llm.structured", schema=schema.__name__) as sp:
        for attempt in range(max_repairs + 1):
            msgs = list(messages)
            if attempt > 0:
                SCHEMA_REPAIRS.inc()
                msgs.append(
                    HumanMessage(
                        content=(
                            "Your previous response failed schema validation with error: "
                            f"{last_err}. Return a corrected response that matches the "
                            "required schema exactly. Do not add commentary."
                        )
                    )
                )
            try:
                value = structured.invoke(msgs, config={"callbacks": [tracker]})
                if value is None:
                    raise ValueError("structured output returned None")
                model = tracker.usage.model or "unknown"
                LLM_CALLS.labels(model=model, outcome="ok").inc()
                LLM_TOKENS.labels(model=model, kind="input").inc(tracker.usage.input_tokens)
                LLM_TOKENS.labels(model=model, kind="output").inc(tracker.usage.output_tokens)
                sp.set_attribute("repairs", attempt)
                return StructuredResult(value=value, repairs=attempt, failed=False)
            except Exception as exc:  # noqa: BLE001 - we record and retry/degrade
                last_err = str(exc)[:300]
                logger.warning(
                    "Structured call for %s failed (attempt %d/%d): %s",
                    schema.__name__,
                    attempt + 1,
                    max_repairs + 1,
                    last_err,
                )

        LLM_CALLS.labels(model=tracker.usage.model or "unknown", outcome="failed").inc()
        return StructuredResult(value=None, repairs=max_repairs, failed=True)
