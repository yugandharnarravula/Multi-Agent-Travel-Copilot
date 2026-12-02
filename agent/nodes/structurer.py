"""Structurer node: turn messy search text into clean, typed place entities.

Replaces the old "ask for STRICT JSON + regex-extract + hand-parse" approach
with provider-native structured output (``StructuredPlaces``) plus one repair
retry. A deterministic post-filter (``agent.validators``) still runs to drop
generic/garbage names the model slips through.
"""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage

from agent import validators
from agent.prompts import load as load_prompt
from agent.schemas import StructuredPlaces
from agent.state import AtlasState
from agent.structured_output import structured_invoke
from utils import embeddings

logger = logging.getLogger(__name__)


def _semantic_dedupe(rows: list[dict]) -> list[dict]:
    """Merge near-duplicate names via HF embeddings (no-op unless enabled)."""
    if not embeddings.enabled() or len(rows) < 2:
        return rows
    keep = set(embeddings.dedupe_indices([r["name"] for r in rows]))
    return [r for i, r in enumerate(rows) if i in keep]


def _to_rows(places) -> list[dict]:
    return [
        {
            "name": p.name,
            "summary": p.summary,
            "best_time": p.best_time,
            "meal": p.meal,
        }
        for p in places
    ]


def structurer_node_factory(llm):
    prompt = load_prompt("structure")

    def node(state: AtlasState) -> AtlasState:
        destination = state.get("destination", "")
        user_query = state.get("user_query", "")
        attractions_raw = state.get("attractions_raw", "")
        restaurants_raw = state.get("restaurants_raw", "")
        activities_raw = state.get("activities_raw", "")

        human = f"""Destination: {destination}
User query: {user_query}

Raw attractions text:
{attractions_raw}

Raw restaurants text:
{restaurants_raw}

Raw activities text:
{activities_raw}
"""

        result = structured_invoke(
            llm,
            StructuredPlaces,
            [SystemMessage(content=prompt.text), HumanMessage(content=human)],
        )

        warnings = list(state.get("warnings", []))
        repairs = int(state.get("schema_repairs", 0)) + result.repairs
        cleaned: dict[str, list[dict]]

        if result.failed or result.value is None:
            warnings.append("structurer: model did not return valid structured places; itinerary may be sparse")
            cleaned = {"attractions": [], "restaurants": [], "activities": []}
        else:
            places: StructuredPlaces = result.value  # type: ignore[assignment]
            cleaned = {
                "attractions": _semantic_dedupe(validators.clean_rows(_to_rows(places.attractions), "attraction"))[:20],
                "restaurants": _semantic_dedupe(validators.clean_rows(_to_rows(places.restaurants), "restaurant"))[:20],
                "activities": _semantic_dedupe(validators.clean_rows(_to_rows(places.activities), "activity"))[:12],
            }

        prompt_versions = dict(state.get("prompt_versions", {}))
        prompt_versions["structure"] = prompt.version

        return {
            "structured_places_raw": cleaned,
            "schema_repairs": repairs,
            "warnings": warnings,
            "prompt_versions": prompt_versions,
        }

    return node
