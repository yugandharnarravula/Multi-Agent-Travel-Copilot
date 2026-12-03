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
        warnings = list(state.get("warnings", []))

        current_weather = str(weather_tool.weather_tool_list[0].invoke(destination))
        forecast = _trim_forecast_text(str(weather_tool.weather_tool_list[1].invoke(destination)), days)

        if "Could not fetch" in current_weather or "unavailable" in forecast.lower():
            warnings.append(f"weather: forecast unavailable for {destination}; showing what is available")

        weather_text = (
            f"Current conditions: {current_weather}\n\n"
            f"Near-term forecast (next {days} day{'s' if days != 1 else ''}):\n{forecast}\n\n"
            "Note: this is a short-range forecast (reliable ~5 days out), not a "
            "prediction for your exact travel dates."
        )

        if trip_start_date:
            try:
                start_date = datetime.strptime(trip_start_date, "%Y-%m-%d").date()
                today = datetime.now().date()
                delta_days = (start_date - today).days

                if delta_days > 5:
                    weather_text += (
                        f"\n\nYour trip starts {trip_start_date}, which is beyond the 5-day "
                        f"forecast window - showing the nearest available outlook instead."
                    )
                elif delta_days >= 0:
                    weather_text += f"\n\nTrip start date: {trip_start_date}"
            except ValueError:
                pass

        return {"weather": weather_text, "warnings": warnings}

    return weather_node
