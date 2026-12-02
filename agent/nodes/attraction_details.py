"""Attraction details node: enrich attractions with Wikimedia summaries.

The per-attraction Wikimedia lookups are independent and run concurrently
(bounded, and rate-limited at the HTTP layer for en.wikipedia.org).
"""

from __future__ import annotations

from agent.state import AtlasState
from utils.parallel import map_bounded


def attraction_details_node_factory(wikimedia_client):
    def node(state: AtlasState) -> AtlasState:
        # Collect unique attractions (name -> its fallback summary).
        wanted: dict[str, str] = {}
        for day in state.get("day_plans", []):
            for item in day.get("items", []):
                if item.get("type") == "attraction" and item["name"] not in wanted:
                    wanted[item["name"]] = item.get("summary") or "No summary available."

        names = list(wanted)
        summaries = map_bounded(wikimedia_client.get_summary, names)

        details: dict[str, dict] = {}
        for name, summary in zip(names, summaries, strict=True):
            details[name] = summary or {
                "title": name,
                "extract": wanted[name],
                "thumbnail": None,
                "wikipedia_url": None,
            }

        return {"attraction_details": details}

    return node
