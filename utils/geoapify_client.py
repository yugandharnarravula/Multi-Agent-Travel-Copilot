"""Geoapify forward-geocoding client (resilient HTTP + on-disk cache)."""

from __future__ import annotations

import logging
from typing import Any

from utils import cache
from utils.http import HTTPLayerError, get_http

logger = logging.getLogger(__name__)


class GeoapifyClient:
    def __init__(self, api_key: str, timeout: int = 15) -> None:
        if not api_key:
            raise ValueError("GEOAPIFY_API_KEY is required.")
        self.api_key = api_key
        self.base_url = "https://api.geoapify.com/v1/geocode/search"

    def geocode_place(self, place_name: str, city_hint: str | None = None) -> dict[str, Any] | None:
        """Return the top geocode hit, or None when nothing is found / the call
        fails. Failures are logged (never swallowed silently)."""
        text = place_name if not city_hint else f"{place_name}, {city_hint}"
        cache_key = {"text": text}
        cached = cache.get("geoapify", cache_key)
        if cached is not None:
            return cached or None  # cached empty result stored as {}

        params = {"text": text, "limit": 1, "format": "json", "apiKey": self.api_key}
        try:
            data = get_http().get_json(self.base_url, params=params)
        except HTTPLayerError as exc:
            logger.warning("Geoapify geocoding failed for %s: %s", place_name, exc)
            return None

        results = data.get("results", [])
        if not results:
            cache.put("geoapify", cache_key, {})
            return None

        r = results[0]
        out = {
            "name": place_name,
            "formatted": r.get("formatted", place_name),
            "lat": r.get("lat"),
            "lon": r.get("lon"),
            "city": r.get("city") or r.get("county") or r.get("state"),
            "country": r.get("country"),
            "result_type": r.get("result_type"),
            "address_line1": r.get("address_line1"),
            "address_line2": r.get("address_line2"),
        }
        cache.put("geoapify", cache_key, out)
        return out
