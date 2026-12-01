from __future__ import annotations

from agent.state import AtlasState


def supervisor_node(state: AtlasState) -> AtlasState:
    query = (state.get("user_query") or "").lower()
    needs_discovery = any(
        word in query
        for word in [
            "plan",
            "trip",
            "itinerary",
            "visit",
            "attraction",
            "restaurant",
            "activity",
            "transport",
            "travel",
        ]
    )
    needs_weather = any(word in query for word in ["weather", "forecast", "rain", "temperature"])
    needs_budget = any(word in query for word in ["budget", "cost", "expense", "hotel", "price", "currency"])

    if "plan" in query or "trip" in query or "itinerary" in query:
        needs_discovery = True
        needs_weather = True
        needs_budget = True

    return {
        "route_plan": {"needs_discovery": needs_discovery, "needs_weather": needs_weather, "needs_budget": needs_budget}
    }
