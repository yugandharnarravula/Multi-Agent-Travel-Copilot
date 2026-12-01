from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


class GooglePlaceSearchTool:
    def __init__(self, api_key: str) -> None:
        if not api_key:
            raise ValueError("Google Places API key is required.")
        # Lazy import: langchain_google_community is an optional dependency.
        from langchain_google_community import GooglePlacesAPIWrapper, GooglePlacesTool

        self.places_wrapper = GooglePlacesAPIWrapper(gplaces_api_key=api_key)
        self.places_tool = GooglePlacesTool(api_wrapper=self.places_wrapper)

    def _run_search(self, query: str) -> str:
        result = self.places_tool.run(query)
        return str(result).strip() if result else ""

    def google_search_attractions(self, place: str) -> str:
        return self._run_search(f"Top tourist attractions in and around {place}")

    def google_search_restaurants(self, place: str) -> str:
        return self._run_search(f"Top restaurants and eateries in and around {place}")

    def google_search_activity(self, place: str) -> str:
        return self._run_search(f"Best activities in and around {place}")

    def google_search_transportation(self, place: str) -> str:
        return self._run_search(f"Transportation options available in {place}")


class TavilyPlaceSearchTool:
    def __init__(self) -> None:
        from langchain_tavily import TavilySearch

        self.tavily_tool = TavilySearch(topic="general", include_answer="advanced")

    def _run_search(self, query: str) -> str:
        result = self.tavily_tool.invoke({"query": query})
        if isinstance(result, dict):
            if result.get("answer"):
                return str(result["answer"]).strip()
            if result.get("results"):
                return str(result["results"]).strip()
        return str(result).strip() if result else ""

    def tavily_search_attractions(self, place: str) -> str:
        return self._run_search(f"Top tourist attractions in and around {place}")

    def tavily_search_restaurants(self, place: str) -> str:
        return self._run_search(f"Top restaurants and eateries in and around {place}")

    def tavily_search_activity(self, place: str) -> str:
        return self._run_search(f"Best activities in and around {place}")

    def tavily_search_transportation(self, place: str) -> str:
        return self._run_search(f"Transportation options available in {place}")
