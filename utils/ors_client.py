"""OpenRouteService directions client (resilient HTTP + cache).

The legacy host ``api.openrouteservice.org`` was deprecated (HTTP 410, 2026-04)
in favour of ``api.heigit.org/openrouteservice``. The base URL is configurable
via ``ORS_BASE_URL`` so the owner can repoint it without code changes.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from utils import cache
from utils.http import HTTPLayerError, get_http

logger = logging.getLogger(__name__)

_DEFAULT_BASE = "https://api.heigit.org/openrouteservice/v2/directions"


class ORSClient:
    def __init__(self, api_key: str, timeout: int = 20) -> None:
        if not api_key:
            raise ValueError("OPENROUTESERVICE_API_KEY is required.")
        self.api_key = api_key
        self.base_url = os.getenv("ORS_BASE_URL", _DEFAULT_BASE).rstrip("/")

    def _request_route(
        self, start_lon: float, start_lat: float, end_lon: float, end_lat: float, profile: str
    ) -> dict[str, Any] | None:
        url = f"{self.base_url}/{profile}"
        payload = {"coordinates": [[float(start_lon), float(start_lat)], [float(end_lon), float(end_lat)]]}
        cache_key = {"url": url, "payload": payload}

        cached = cache.get("ors", cache_key)
        if cached is not None:
            return cached or None

        headers = {
            "Authorization": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        try:
            resp = get_http().request("POST", url, headers=headers, json=payload)
            data = resp.json()
        except HTTPLayerError as exc:
            logger.warning("ORS directions failed profile=%s: %s", profile, exc)
            return None
        except ValueError as exc:  # malformed JSON
            logger.warning("ORS returned non-JSON profile=%s: %s", profile, exc)
            return None

        data["_profile_used"] = profile
        cache.put("ors", cache_key, data)
        return data

    def get_route(
        self, start_lon: float, start_lat: float, end_lon: float, end_lat: float, profile: str = "driving-car"
    ) -> dict[str, Any] | None:
        primary = self._request_route(start_lon, start_lat, end_lon, end_lat, profile)
        if primary:
            return primary
        if profile != "foot-walking":
            return self._request_route(start_lon, start_lat, end_lon, end_lat, "foot-walking")
        return None

    def extract_summary(self, route_data: dict[str, Any]) -> dict[str, Any]:
        routes = route_data.get("routes", [])
        if not routes:
            return {"distance_km": None, "duration_min": None, "profile": route_data.get("_profile_used")}
        summary = routes[0].get("summary", {})
        distance_m = float(summary.get("distance", 0.0))
        duration_s = float(summary.get("duration", 0.0))
        return {
            "distance_km": round(distance_m / 1000, 2),
            "duration_min": round(duration_s / 60, 1),
            "profile": route_data.get("_profile_used"),
        }
