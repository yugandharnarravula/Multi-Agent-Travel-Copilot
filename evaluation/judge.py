"""LLM-as-judge for itineraries (fixed rubric, temperature 0, cheaper model).

The judge returns calibrated 0-1 scores plus a list of suspected hallucinated
places. It is validated against hand labels (see
``evaluation/judge_labels.jsonl`` + ``scripts/validate_judge.py``) and reported
with agreement, so its scores are trusted-but-checked rather than taken on faith.
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from agent.prompts import load as load_prompt
from agent.structured_output import structured_invoke


class JudgeVerdict(BaseModel):
    relevance: float = Field(ge=0.0, le=1.0)
    coherence: float = Field(ge=0.0, le=1.0)
    grounding: float = Field(ge=0.0, le=1.0)
    tone: float = Field(ge=0.0, le=1.0)
    hallucinated_places: list[str] = Field(default_factory=list)
    notes: str = ""

    def mean(self) -> float:
        return round((self.relevance + self.coherence + self.grounding + self.tone) / 4, 3)


def _itinerary_text(scenario: dict, payload: dict) -> str:
    lines = [
        f"User request: {scenario.get('input', {}).get('question')}",
        f"Destination in plan: {payload.get('destination')}  Days: {len(payload.get('days', []))}",
    ]
    if payload.get("needs_clarification"):
        lines.append(f"(clarification) {payload.get('clarification_question')}")
    for day in payload.get("days", []):
        names = ", ".join(i["name"] for i in day.get("items", []))
        lines.append(f"Day {day.get('day')}: {names}")
    return "\n".join(lines)


def judge(scenario: dict, payload: dict, llm) -> JudgeVerdict | None:
    """Return a JudgeVerdict, or None if the judge call failed."""
    prompt = load_prompt("judge")
    result = structured_invoke(
        llm,
        JudgeVerdict,
        [SystemMessage(content=prompt.text), HumanMessage(content=_itinerary_text(scenario, payload))],
    )
    if result.failed or result.value is None:
        return None
    return result.value  # type: ignore[return-value]


def deterministic_hallucination_rate(payload: dict) -> float:
    """Fraction of itinerary items with no geocode (cross-check proxy).

    An item the geocoder could not place is a candidate hallucination; this is a
    deterministic complement to the judge's subjective grounding score.
    """
    items = [i for day in payload.get("days", []) for i in day.get("items", [])]
    if not items:
        return 0.0
    unresolved = sum(1 for i in items if i.get("lat") is None or i.get("lon") is None)
    return round(unresolved / len(items), 3)
