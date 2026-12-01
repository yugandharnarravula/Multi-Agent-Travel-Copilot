from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from langchain.tools import tool

from utils.place_search_clients import GooglePlaceSearchTool, TavilyPlaceSearchTool


class PlaceSearchTool:
    def __init__(self) -> None:
        self.google_api_key = os.getenv("GPLACES_API_KEY")
        self.google_client = GooglePlaceSearchTool(self.google_api_key) if self.google_api_key else None
        self.tavily_client = TavilyPlaceSearchTool()
        self.place_search_tool_list = self._setup_tools()

    def _execute_with_fallback(
        self, place: str, google_fn: Callable[[str], Any] | None, tavily_fn: Callable[[str], Any], label: str
    ) -> str:
        if google_fn is not None:
            try:
                result = google_fn(place)
                if result:
                    return f"{label.title()} in {place} (Google):\n{result}"
            except Exception:
                pass
        try:
            result = tavily_fn(place)
            if result:
                return f"{label.title()} in {place} (Fallback):\n{result}"
        except Exception:
            pass
        return f"Unable to fetch {label} for {place} from available sources."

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
