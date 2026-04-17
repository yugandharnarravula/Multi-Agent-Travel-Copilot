from __future__ import annotations

import os
from typing import Any, List

from langchain.tools import tool

from utils.weather_client import WeatherForecastTool


class WeatherInfoTool:
    def __init__(self) -> None:
        self.api_key = os.getenv("OPENWEATHERMAP_API_KEY")
        if not self.api_key:
            raise ValueError("Missing required environment variable: OPENWEATHERMAP_API_KEY")
        self.weather_service = WeatherForecastTool(self.api_key)
        self.weather_tool_list = self._setup_tools()

    def _setup_tools(self) -> List[Any]:
        @tool
        def get_current_weather(city: str) -> str:
            """Get the current weather for a given city."""
            weather_data = self.weather_service.get_current_weather(city)
            if not weather_data:
                return f"Could not fetch current weather for {city}."
            main_data = weather_data.get("main", {})
            weather_items = weather_data.get("weather", [{}])
            temp = main_data.get("temp", "N/A")
            feels_like = main_data.get("feels_like", "N/A")
            humidity = main_data.get("humidity", "N/A")
            description = weather_items[0].get("description", "N/A")
            return f"Current weather in {city}: {temp}°C, feels like {feels_like}°C, humidity {humidity}%, condition: {description}."

        @tool
        def get_weather_forecast(city: str) -> str:
            """Get a short weather forecast for a given city."""
            forecast_data = self.weather_service.get_forecast_weather(city)
            if not forecast_data or "list" not in forecast_data:
                return f"Could not fetch forecast for {city}."
            summary_lines = []
            seen_dates = set()
            for item in forecast_data["list"]:
                dt_txt = item.get("dt_txt", "")
                if not dt_txt:
                    continue
                date = dt_txt.split(" ")[0]
                if date in seen_dates:
                    continue
                seen_dates.add(date)
                temp = item.get("main", {}).get("temp", "N/A")
                description = item.get("weather", [{}])[0].get("description", "N/A")
                summary_lines.append(f"{date}: {temp}°C, {description}")
                if len(summary_lines) >= 5:
                    break
            if not summary_lines:
                return f"Forecast data for {city} was unavailable."
            return f"5-day weather forecast for {city}:\n" + "\n".join(summary_lines)

        return [get_current_weather, get_weather_forecast]
