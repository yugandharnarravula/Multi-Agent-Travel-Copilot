"""Place discovery tool backed by Tavily search.

Every search is logged with context (no silent ``except: pass``). Results are
cached on disk keyed by (category, place) so repeated runs don't re-hit the API,
and the returned text records whether the source answered so the discovery node
can raise a warning when a search fails.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from langchain.tools import tool

from utils import cache
from utils.place_search_clients import TavilyPlaceSearchTool

logger = logging.getLogger(__name__)

UNAVAILABLE_PREFIX = "Unable to fetch"


class PlaceSearchTool:
    def __init__(self) -> None:
        self.tavily_client = TavilyPlaceSearchTool()
        self.place_search_tool_list = self._setup_tools()

    def _cached_or_call(self, label: str, place: str, fn: Callable[[str], Any]) -> str | None:
        key = {"source": "tavily", "label": label, "place": place}
        cached = cache.get("place_search", key)
        if cached is not None:
            return cached or None
        try:
            result = fn(place)
        except Exception as exc:  # third-party SDK — log, degrade, do not crash
            logger.warning("%s search failed for %s: %s", label, place, exc)
            return None
        text = str(result).strip() if result else ""
        cache.put("place_search", key, text)
        return text or None

    def _search(self, place: str, fn: Callable[[str], Any], label: str) -> str:
        text = self._cached_or_call(label, place, fn)
        if text:
            return f"{label.title()} in {place} (Tavily):\n{text}"
        return f"{UNAVAILABLE_PREFIX} {label} for {place} from available sources."

    def _setup_tools(self) -> list[Any]:
        @tool
        def search_attractions(place: str) -> str:
            """Find popular tourist attractions in a location."""
            return self._search(place, self.tavily_client.tavily_search_attractions, "attractions")

        @tool
        def search_restaurants(place: str) -> str:
            """Find good restaurants in a location."""
            return self._search(place, self.tavily_client.tavily_search_restaurants, "restaurants")

        @tool
        def search_activities(place: str) -> str:
            """Find activities in a location."""
            return self._search(place, self.tavily_client.tavily_search_activity, "activities")

        @tool
        def search_transportation(place: str) -> str:
            """Find transportation options in a location."""
            return self._search(place, self.tavily_client.tavily_search_transportation, "transportation")

        return [search_attractions, search_restaurants, search_activities, search_transportation]
