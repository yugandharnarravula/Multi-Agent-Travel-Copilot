from __future__ import annotations

import logging
import re
import urllib.parse

import requests

logger = logging.getLogger(__name__)


class WikimediaClient:
    def __init__(self, timeout: int = 15) -> None:
        self.timeout = timeout
        self.summary_base_url = "https://en.wikipedia.org/api/rest_v1/page/summary"
        self.search_url = "https://en.wikipedia.org/w/api.php"
        self.headers = {
            "User-Agent": "AtlasTripPlanner/1.0 (local development project)",
            "Api-User-Agent": "AtlasTripPlanner/1.0 (local development project)",
            "Accept": "application/json",
        }

    def _clean_query(self, title: str) -> str:
        cleaned = title.strip()
        cleaned = cleaned.replace("’", "'").replace("–", "-").replace("—", "-")
        cleaned = re.sub(r"\s+", " ", cleaned)

        prefixes = [
            "the historic ",
            "the grand ",
            "the magical ",
            "the artistic district of ",
            "the artistic hill of ",
            "the nearby ",
            "the impressive ",
            "the elegant ",
            "the expansive ",
            "the regal ",
            "the world-renowned ",
            "the iconic ",
            "the famous ",
            "the beautiful ",
            "the popular ",
            "the most popular ",
            "its ",
            "plus ",
            "attractions in ",
            "one of the best ",
            "among the most acclaimed ",
        ]

        lowered = cleaned.lower()
        changed = True
        while changed:
            changed = False
            for prefix in prefixes:
                if lowered.startswith(prefix):
                    cleaned = cleaned[len(prefix) :].strip()
                    lowered = cleaned.lower()
                    changed = True

        cleaned = re.split(r"\s+\(|:\s+| - ", cleaned)[0].strip(" .,-:;()[]{}")
        return cleaned

    def _looks_bad(self, query: str) -> bool:
        low = query.lower().strip()
        if len(low) < 4:
            return True

        bad_exact = {
            "science",
            "art",
            "history",
            "food",
            "music",
            "culture",
            "attractions",
            "attractions in",
            "restaurants",
            "activities",
            "museum",
            "zoo",
            "garden",
            "gardens",
        }
        bad_contains = [
            "attractions in",
            "things to do",
            "in and around",
            "for visitors",
            "nearby natural sites",
            "state parks near",
            "e.g",
            "which",
            "where",
            "while",
            "include",
            "including",
        ]

        return low in bad_exact or any(x in low for x in bad_contains)

    def _search_best_title(self, query: str) -> str | None:
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "format": "json",
            "utf8": 1,
            "srlimit": 1,
        }
        try:
            response = requests.get(
                self.search_url,
                params=params,
                headers=self.headers,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            results = (data.get("query") or {}).get("search") or []
            if not results:
                return None
            return results[0].get("title")
        except requests.RequestException as exc:
            logger.warning("Wikimedia search failed for %s: %s", query, exc)
            return None

    def _fetch_summary_by_title(self, title: str) -> dict | None:
        try:
            encoded = urllib.parse.quote(title.replace(" ", "_"))
            response = requests.get(
                f"{self.summary_base_url}/{encoded}",
                headers=self.headers,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            content_urls = data.get("content_urls", {})
            desktop = (content_urls.get("desktop") or {}).get("page")
            return {
                "title": data.get("title", title),
                "extract": data.get("extract", "No summary available."),
                "thumbnail": (data.get("thumbnail") or {}).get("source"),
                "wikipedia_url": desktop,
            }
        except requests.RequestException as exc:
            logger.warning("Wikimedia summary failed for %s: %s", title, exc)
            return None

    def get_summary(self, raw_title: str) -> dict | None:
        query = self._clean_query(raw_title)
        if self._looks_bad(query):
            logger.warning("Skipping bad Wikimedia title candidate: %s", raw_title)
            return None

        best_title = self._search_best_title(query)
        if not best_title:
            logger.warning("No Wikimedia search match for %s", query)
            return None

        return self._fetch_summary_by_title(best_title)
