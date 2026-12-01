"""OpenWeatherMap client (resilient HTTP + cache).

Returns ``{}`` when a lookup fails so callers can degrade to seasonal text and
record a warning; failures are logged, never swallowed silently.
"""

from __future__ import annotations

import logging
from typing import Any

from utils import cache
from utils.http import HTTPLayerError, get_http

logger = logging.getLogger(__name__)


class WeatherForecastTool:
    def __init__(self, api_key: str, timeout: int = 10) -> None:
        if not api_key:
            raise ValueError("Weather API key is required.")
        self.api_key = api_key
        self.base_url = "https://api.openweathermap.org/data/2.5"

    def _make_request(self, endpoint: str, place: str, extra_params: dict[str, Any] | None = None) -> dict[str, Any]:
        url = f"{self.base_url}/{endpoint}"
        params: dict[str, Any] = {"q": place, "appid": self.api_key, "units": "metric"}
        if extra_params:
            params.update(extra_params)

        cache_key = {"endpoint": endpoint, "params": {k: v for k, v in params.items() if k != "appid"}}
        cached = cache.get("openweather", cache_key)
        if cached is not None:
            return cached

        try:
            data = get_http().get_json(url, params=params)
        except HTTPLayerError as exc:
            logger.warning("OpenWeather %s failed for %s: %s", endpoint, place, exc)
            return {}

        cache.put("openweather", cache_key, data)
        return data

    def get_current_weather(self, place: str) -> dict[str, Any]:
        return self._make_request("weather", place)

    def get_forecast_weather(self, place: str, count: int = 10) -> dict[str, Any]:
        return self._make_request("forecast", place, {"cnt": count})
