from __future__ import annotations

from agent.state import AtlasState


def critic_node(state: AtlasState) -> AtlasState:
    missing = []

    if not state.get("day_plans"):
        missing.append("day_plans")

    route_plan = state.get("route_plan", {})

    if route_plan.get("needs_weather", False) and not state.get("weather"):
        missing.append("weather")

    if route_plan.get("needs_budget", False) and not state.get("budget"):
        missing.append("budget")

    if missing:
        return {"critique": f"Missing sections: {', '.join(missing)}", "approved": False}

    return {"critique": "Good enough to finalize", "approved": True}
