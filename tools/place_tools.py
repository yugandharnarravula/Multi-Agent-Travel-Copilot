"""Place discovery tool with a Google -> Tavily -> cache fallback chain.

Every source attempt is logged with context (no silent ``except: pass``). Results
are cached on disk keyed by (category, place, source) so repeated runs don't
re-hit the search APIs, and the returned text records which source answered so
the discovery node can raise a warning when everything fails.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from typing import Any

from langchain.tools import tool

from utils import cache
from utils.place_search_clients import GooglePlaceSearchTool, TavilyPlaceSearchTool

logger = logging.getLogger(__name__)

UNAVAILABLE_PREFIX = "Unable to fetch"


class PlaceSearchTool:
    def __init__(self) -> None:
        self.google_api_key = os.getenv("GPLACES_API_KEY")
        self.google_client: GooglePlaceSearchTool | None = None
        if self.google_api_key:
            try:
                self.google_client = GooglePlaceSearchTool(self.google_api_key)
            except (ImportError, ValueError) as exc:
                logger.warning("Google Places unavailable, using Tavily only: %s", exc)

        self.tavily_client = TavilyPlaceSearchTool()
        self.place_search_tool_list = self._setup_tools()

    def _cached_or_call(self, source: str, label: str, place: str, fn: Callable[[str], Any]) -> str | None:
        key = {"source": source, "label": label, "place": place}
        cached = cache.get("place_search", key)
        if cached is not None:
            return cached or None
        try:
            result = fn(place)
        except Exception as exc:  # third-party SDK — log, degrade, do not crash
            logger.warning("%s search (%s) failed for %s: %s", label, source, place, exc)
            return None
        text = str(result).strip() if result else ""
        cache.put("place_search", key, text)
        return text or None

    def _execute_with_fallback(
        self, place: str, google_fn: Callable[[str], Any] | None, tavily_fn: Callable[[str], Any], label: str
    ) -> str:
        if google_fn is not None:
            text = self._cached_or_call("google", label, place, google_fn)
            if text:
                return f"{label.title()} in {place} (Google):\n{text}"

        text = self._cached_or_call("tavily", label, place, tavily_fn)
        if text:
            return f"{label.title()} in {place} (Tavily):\n{text}"

        return f"{UNAVAILABLE_PREFIX} {label} for {place} from available sources."

    def _setup_tools(self) -> list[Any]:
        @tool
        def search_attractions(place: str) -> str:
            """Find popular tourist attractions in a location."""
            google_fn = self.google_client.google_search_attractions if self.google_client else None
            return self._execute_with_fallback(
                place, google_fn, self.tavily_client.tavily_search_attractions, "attractions"
            )

        @tool
        def search_restaurants(place: str) -> str:
            """Find good restaurants in a location."""
            google_fn = self.google_client.google_search_restaurants if self.google_client else None
            return self._execute_with_fallback(
                place, google_fn, self.tavily_client.tavily_search_restaurants, "restaurants"
            )

        @tool
        def search_activities(place: str) -> str:
            """Find activities in a location."""
            google_fn = self.google_client.google_search_activity if self.google_client else None
            return self._execute_with_fallback(
                place, google_fn, self.tavily_client.tavily_search_activity, "activities"
            )

        @tool
        def search_transportation(place: str) -> str:
            """Find transportation options in a location."""
            google_fn = self.google_client.google_search_transportation if self.google_client else None
            return self._execute_with_fallback(
                place, google_fn, self.tavily_client.tavily_search_transportation, "transportation"
            )

        return [search_attractions, search_restaurants, search_activities, search_transportation]
