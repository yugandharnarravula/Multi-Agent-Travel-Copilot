from __future__ import annotations

from agent.state import AtlasState


def finalizer_node(state: AtlasState) -> AtlasState:
    destination = state.get("destination", "Trip")
    days = state.get("duration_days", 3)
    attraction_details = state.get("attraction_details", {})

    structured_days = []

    for day_plan in state.get("day_plans", []):
        items = []

        for item in day_plan.get("items", []):
            row = {
                "type": item["type"],
                "slot": item["slot"],
                "name": item["name"],
                "display_name": item["name"],
                "address": item.get("address"),
                "summary": item.get("summary"),
                "google_maps_url": item.get("google_maps_url"),
                "lat": item.get("lat"),
                "lon": item.get("lon"),
            }

            if item["type"] == "attraction":
                details = attraction_details.get(item["name"], {})
                row["about"] = details.get("extract") or item.get("summary")
                row["thumbnail"] = details.get("thumbnail")
                row["wikipedia_url"] = details.get("wikipedia_url")

            items.append(row)

        structured_days.append(
            {
                "day": day_plan["day"],
                "title": day_plan["title"],
                "items": items,
                "route_segments": day_plan.get("route_segments", []),
            }
        )

    payload = {
        "trip_title": f"{destination.title()} Trip",
        "destination": destination,
        "duration_days": days,
        "weather": state.get("weather", ""),
        "budget": state.get("budget", ""),
        "days": structured_days,
        # Phase 1 additions (backward compatible — new keys only).
        "warnings": list(state.get("warnings", [])),
        "needs_clarification": False,
        "clarification_question": None,
        "prompt_versions": dict(state.get("prompt_versions", {})),
        # Phase 3 additions.
        "critique_scores": dict(state.get("critique_scores", {})),
        "revisions": int(state.get("revision", 0)),
        "schema_repairs": int(state.get("schema_repairs", 0)),
    }

    return {"final_payload": payload}
