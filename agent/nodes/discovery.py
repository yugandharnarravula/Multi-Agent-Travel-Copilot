from __future__ import annotations

from agent.state import AtlasState


def discovery_node_factory(place_tool):
    def discovery_node(state: AtlasState) -> AtlasState:
        destination = state.get("destination", "the destination")

        attractions_raw = place_tool.place_search_tool_list[0].invoke({"place": destination})
        restaurants_raw = place_tool.place_search_tool_list[1].invoke({"place": destination})
        activities_raw = place_tool.place_search_tool_list[2].invoke({"place": destination})
        transportation = place_tool.place_search_tool_list[3].invoke({"place": destination})

        return {
            "attractions_raw": attractions_raw,
            "restaurants_raw": restaurants_raw,
            "activities_raw": activities_raw,
            "transportation": transportation,
        }

    return discovery_node
