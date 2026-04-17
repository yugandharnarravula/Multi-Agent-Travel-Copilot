from __future__ import annotations

from typing import Any, Dict

import requests


class WeatherForecastTool:
    def __init__(self, api_key: str, timeout: int = 10) -> None:
        if not api_key:
            raise ValueError("Weather API key is required.")
        self.api_key = api_key
        self.base_url = "https://api.openweathermap.org/data/2.5"
        self.timeout = timeout

    def _make_request(self, endpoint: str, place: str, extra_params: Dict[str, Any] | None = None) -> Dict[str, Any]:
        url = f"{self.base_url}/{endpoint}"
        params: Dict[str, Any] = {"q": place, "appid": self.api_key, "units": "metric"}
        if extra_params:
            params.update(extra_params)
        try:
            response = requests.get(url, params=params, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except requests.RequestException:
            return {}

    def get_current_weather(self, place: str) -> Dict[str, Any]:
        return self._make_request("weather", place)

    def get_forecast_weather(self, place: str, count: int = 10) -> Dict[str, Any]:
        return self._make_request("forecast", place, {"cnt": count})
