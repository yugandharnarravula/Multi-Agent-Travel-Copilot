from __future__ import annotations

import logging
from typing import Any

import requests

logger = logging.getLogger(__name__)


class ORSClient:
    def __init__(self, api_key: str, timeout: int = 20) -> None:
        if not api_key:
            raise ValueError("OPENROUTESERVICE_API_KEY is required.")
        self.api_key = api_key
        self.timeout = timeout
        self.base_url = "https://api.openrouteservice.org/v2/directions"

    def _request_route(
        self,
        start_lon: float,
        start_lat: float,
        end_lon: float,
        end_lat: float,
        profile: str,
    ) -> dict[str, Any] | None:
        url = f"{self.base_url}/{profile}"

        headers = {
            "Authorization": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        payload = {
            "coordinates": [
                [float(start_lon), float(start_lat)],
                [float(end_lon), float(end_lat)],
            ]
        }

        try:
            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=self.timeout,
            )

            if response.status_code >= 400:
                logger.warning(
                    "ORS returned %s for profile=%s route %s -> %s. Body: %s",
                    response.status_code,
                    profile,
                    [start_lon, start_lat],
                    [end_lon, end_lat],
                    response.text,
                )
                return None

            data = response.json()
            data["_profile_used"] = profile
            return data

        except requests.RequestException as exc:
            logger.warning(
                "ORS directions request failed for profile=%s %s -> %s: %s",
                profile,
                [start_lon, start_lat],
                [end_lon, end_lat],
                exc,
            )
            return None

    def get_route(
        self,
        start_lon: float,
        start_lat: float,
        end_lon: float,
        end_lat: float,
        profile: str = "driving-car",
    ) -> dict[str, Any] | None:
        primary = self._request_route(
            start_lon=start_lon,
            start_lat=start_lat,
            end_lon=end_lon,
            end_lat=end_lat,
            profile=profile,
        )
        if primary:
            return primary

        if profile != "foot-walking":
            fallback = self._request_route(
                start_lon=start_lon,
                start_lat=start_lat,
                end_lon=end_lon,
                end_lat=end_lat,
                profile="foot-walking",
            )
            if fallback:
                return fallback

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
