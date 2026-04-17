from __future__ import annotations

import re
from datetime import datetime

from agent.state import AtlasState


def _trim_forecast_text(forecast_text: str, days: int) -> str:
    """
    Tries to keep only the first N dated forecast entries if the tool returns more.
    Works with lines like:
    2026-04-10: 26.72°C, broken clouds
    """
    if not forecast_text:
        return forecast_text

    lines = [line.strip() for line in forecast_text.splitlines() if line.strip()]
    dated_lines = [line for line in lines if re.match(r"^\d{4}-\d{2}-\d{2}:", line)]

    if dated_lines:
        kept = dated_lines[:days]
        return "\n".join(kept)

    # fallback if tool returns inline forecast text
    matches = re.findall(r"\d{4}-\d{2}-\d{2}:[^0-9]*(?:.*?)(?=(?:\d{4}-\d{2}-\d{2}:)|$)", forecast_text)
    if matches:
        return " ".join(m.strip() for m in matches[:days])

    return forecast_text


def weather_node_factory(weather_tool):
    def weather_node(state: AtlasState) -> AtlasState:
        destination = state.get("destination", "the destination")
        trip_start_date = state.get("trip_start_date")
        days = max(1, int(state.get("duration_days", 3)))

        current_weather = weather_tool.weather_tool_list[0].invoke(destination)

        # Try dict input first for duration-aware tools
        try:
            forecast = weather_tool.weather_tool_list[1].invoke(
                {"location": destination, "days": days}
            )
        except Exception:
            try:
                forecast = weather_tool.weather_tool_list[1].invoke(destination)
            except Exception:
                forecast = f"Could not fetch forecast for {destination}."

        forecast = _trim_forecast_text(str(forecast), days)

        weather_text = f"{current_weather}\n\nForecast for {days} day(s):\n{forecast}"

        if trip_start_date:
            try:
                start_date = datetime.strptime(trip_start_date, "%Y-%m-%d").date()
                today = datetime.now().date()
                delta_days = (start_date - today).days

                if delta_days > 5:
                    weather_text += (
                        f"\n\nDetailed forecast for {trip_start_date} is not available yet. "
                        f"Showing the nearest available forecast window instead."
                    )
                elif delta_days >= 0:
                    weather_text += f"\n\nTrip start date: {trip_start_date}"
            except ValueError:
                pass

        return {"weather": weather_text}

    return weather_node