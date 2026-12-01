"""LLM usage tracking: tokens, latency, and (estimated) cost.

A langchain callback captures per-call token usage and wall-time. Cost is
estimated from :mod:`utils.llm.pricing` and is only trustworthy for models whose
price row is ``verified``; otherwise ``cost_usd`` is reported as None.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from utils.llm.pricing import get_price


@dataclass
class LLMUsage:
    model: str = ""
    provider: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    calls: int = 0
    cost_usd: float | None = None
    cost_estimated: bool = False  # True when rate was unverified


def estimate_cost_usd(model: str, input_tokens: int, output_tokens: int) -> tuple[float | None, bool]:
    """Return (cost, is_estimated_from_unverified_rate). None if model unknown."""
    price = get_price(model)
    if price is None:
        return None, False
    cost = (input_tokens / 1_000_000) * price.input_per_mtok + (output_tokens / 1_000_000) * price.output_per_mtok
    return cost, not price.verified


class UsageTracker(BaseCallbackHandler):
    """Accumulates token usage + latency across LLM calls it is attached to."""

    def __init__(self, provider: str = "", model: str = "") -> None:
        self._provider = provider
        self._model = model
        self._starts: list[float] = []
        self.usage = LLMUsage(provider=provider, model=model)

    def on_llm_start(self, *args: Any, **kwargs: Any) -> None:
        self._starts.append(time.perf_counter())

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        if self._starts:
            self.usage.latency_s += time.perf_counter() - self._starts.pop()
        self.usage.calls += 1

        in_tok, out_tok, model = _extract_usage(response)
        self.usage.input_tokens += in_tok
        self.usage.output_tokens += out_tok
        if model and not self.usage.model:
            self.usage.model = model

        model_id = self.usage.model or self._model
        cost, estimated = estimate_cost_usd(model_id, self.usage.input_tokens, self.usage.output_tokens)
        self.usage.cost_usd = cost
        self.usage.cost_estimated = estimated

    def on_llm_error(self, *args: Any, **kwargs: Any) -> None:
        if self._starts:
            self.usage.latency_s += time.perf_counter() - self._starts.pop()


def _extract_usage(response: Any) -> tuple[int, int, str]:
    """Pull token counts + model id out of a langchain LLMResult, defensively."""
    in_tok = out_tok = 0
    model = ""
    try:
        output = getattr(response, "llm_output", None) or {}
        model = output.get("model_name", "") or output.get("model", "")
        usage = output.get("token_usage") or output.get("usage") or {}
        in_tok = int(usage.get("prompt_tokens", 0) or usage.get("input_tokens", 0) or 0)
        out_tok = int(usage.get("completion_tokens", 0) or usage.get("output_tokens", 0) or 0)
    except (AttributeError, TypeError, ValueError):
        pass

    if in_tok == 0 and out_tok == 0:
        # Fall back to usage_metadata on the message generations.
        try:
            for gen_list in getattr(response, "generations", []) or []:
                for gen in gen_list:
                    meta = getattr(getattr(gen, "message", None), "usage_metadata", None) or {}
                    in_tok += int(meta.get("input_tokens", 0) or 0)
                    out_tok += int(meta.get("output_tokens", 0) or 0)
        except (AttributeError, TypeError, ValueError):
            pass

    return in_tok, out_tok, model
