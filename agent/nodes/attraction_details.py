from __future__ import annotations

from agent.state import AtlasState


def attraction_details_node_factory(wikimedia_client):
    def node(state: AtlasState) -> AtlasState:
        details: dict[str, dict] = {}

        for day in state.get("day_plans", []):
            for item in day.get("items", []):
                if item.get("type") != "attraction":
                    continue

                key = item["name"]
                if key in details:
                    continue

                summary = wikimedia_client.get_summary(item["name"])
                if summary:
                    details[key] = summary
                else:
                    details[key] = {
                        "title": item["name"],
                        "extract": item.get("summary") or "No summary available.",
                        "thumbnail": None,
                        "wikipedia_url": None,
                    }

        return {"attraction_details": details}

    return node
