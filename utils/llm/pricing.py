"""LLM price table.

IMPORTANT: these $/1M-token rates are UNVERIFIED placeholders unless marked
``verified=True``. They exist so cost-per-itinerary can be *estimated* from the
real (measured) token counts. Do not quote a dollar figure as fact unless its
row is verified against the provider's current pricing page.

To make a row authoritative: look up the provider's pricing page, set the
numbers, set ``verified=True`` and update ``source``/``checked`` for that entry.
"""

from __future__ import annotations

from dataclasses import dataclass

PRICING_LAST_REVIEWED = "2026-12-01"


@dataclass(frozen=True)
class Price:
    input_per_mtok: float  # USD per 1,000,000 input tokens
    output_per_mtok: float  # USD per 1,000,000 output tokens
    verified: bool = False
    source: str = ""
    checked: str = ""


# Keyed by model id as reported by the provider. Unknown models -> cost unknown.
PRICES: dict[str, Price] = {
    # Placeholders — UPDATE and set verified=True from the provider pricing page.
    "openai/gpt-oss-120b": Price(0.0, 0.0, verified=False, source="groq pricing page"),
    "openai/gpt-oss-20b": Price(0.0, 0.0, verified=False, source="groq pricing page"),
    "qwen/qwen3.8-27b": Price(0.0, 0.0, verified=False, source="groq pricing page"),
    "gpt-4o-mini": Price(0.0, 0.0, verified=False, source="openai.com/api/pricing"),
    "claude-haiku-4-5-20251001": Price(0.0, 0.0, verified=False, source="anthropic.com/pricing"),
}


def get_price(model: str) -> Price | None:
    return PRICES.get(model)
