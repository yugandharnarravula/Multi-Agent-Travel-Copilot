from __future__ import annotations

import logging
from typing import Any

import requests

logger = logging.getLogger(__name__)


class GeoapifyClient:
    def __init__(self, api_key: str, timeout: int = 15) -> None:
        if not api_key:
            raise ValueError("GEOAPIFY_API_KEY is required.")
        self.api_key = api_key
        self.timeout = timeout
        self.base_url = "https://api.geoapify.com/v1/geocode/search"

    def geocode_place(self, place_name: str, city_hint: str | None = None) -> dict[str, Any] | None:
        text = place_name if not city_hint else f"{place_name}, {city_hint}"
        params = {
            "text": text,
            "limit": 1,
            "format": "json",
            "apiKey": self.api_key,
        }

        try:
            response = requests.get(self.base_url, params=params, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()

            results = data.get("results", [])
            if not results:
                return None

            r = results[0]
            return {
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
        except requests.RequestException as exc:
            logger.warning("Geoapify geocoding failed for %s: %s", place_name, exc)
            return None
