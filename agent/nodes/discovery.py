"""Discovery node: gather raw attraction/restaurant/activity/transport text.

Phase 3 parallelizes the four searches with a bounded thread pool; here they run
sequentially. Unavailable categories are surfaced as warnings instead of being
silently empty.
"""

from __future__ import annotations

from collections.abc import Callable
from functools import partial

from agent.state import AtlasState
from tools.place_tools import UNAVAILABLE_PREFIX
from utils.parallel import run_all
from utils.security import strip_injection


def discovery_node_factory(place_tool):
    tools = place_tool.place_search_tool_list

    def discovery_node(state: AtlasState) -> AtlasState:
        destination = state.get("destination", "the destination")

        # The four searches are independent -> run them concurrently. Search
        # output is untrusted; sanitize it before it reaches the structurer LLM.
        def _search(tool) -> str:
            return strip_injection(str(tool.invoke({"place": destination})))

        thunks: list[Callable[[], str]] = [partial(_search, t) for t in tools]
        attractions_raw, restaurants_raw, activities_raw, transportation = run_all(thunks)

        warnings = list(state.get("warnings", []))
        for label, text in [
            ("attractions", attractions_raw),
            ("restaurants", restaurants_raw),
            ("activities", activities_raw),
        ]:
            if isinstance(text, str) and text.startswith(UNAVAILABLE_PREFIX):
                warnings.append(f"discovery: {label} search returned no results for {destination}")

        return {
            "attractions_raw": attractions_raw,
            "restaurants_raw": restaurants_raw,
            "activities_raw": activities_raw,
            "transportation": transportation,
            "warnings": warnings,
        }

    return discovery_node
