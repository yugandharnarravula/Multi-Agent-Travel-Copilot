from __future__ import annotations

import re
from datetime import datetime

from agent.state import AtlasState

MONTH_PATTERN = r"(?:jan|january|feb|february|mar|march|apr|april|may|jun|june|jul|july|aug|august|sep|sept|september|oct|october|nov|november|dec|december)"
DATE_PATTERNS = [
    r"\b\d{4}-\d{2}-\d{2}\b",
    rf"\b{MONTH_PATTERN}\s+\d{{1,2}}(?:,\s*\d{{4}})?\b",
    rf"\b\d{{1,2}}\s+{MONTH_PATTERN}(?:\s+\d{{4}})?\b",
]


def _extract_start_date(user_query: str) -> str | None:
    for pattern in DATE_PATTERNS:
        match = re.search(pattern, user_query, re.IGNORECASE)
        if not match:
            continue

        raw = match.group(0).strip()
        for fmt in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%B %d", "%b %d", "%d %B %Y", "%d %b %Y", "%d %B", "%d %b"):
            try:
                parsed = datetime.strptime(raw, fmt)
                if "%Y" not in fmt:
                    parsed = parsed.replace(year=datetime.now().year)
                return parsed.strftime("%Y-%m-%d")
            except ValueError:
                continue
    return None


def _cleanup_destination(text: str) -> str:
    text = text.strip()

    text = re.sub(r"\bfor\s+\d+\s*days?\b.*$", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"\bstarting\s+from\b.*$", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"\bfrom\b\s+\d{4}-\d{2}-\d{2}.*$", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(rf"\bfrom\b\s+{MONTH_PATTERN}\s+\d{{1,2}}(?:,\s*\d{{4}})?.*$", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"\bwith\b.*$", "", text, flags=re.IGNORECASE).strip()
    text = re.sub(r"\bfor\b.*$", "", text, flags=re.IGNORECASE).strip()

    text = re.sub(
        r"\b(luxury|budget|balanced|adventure|family|solo|couple|friends|business)\b", "", text, flags=re.IGNORECASE
    )
    text = re.sub(r"\s+", " ", text).strip(" ,.-")
    return text


def _extract_destination(user_query: str) -> str | None:
    patterns = [
        r"trip to (.+)",
        r"travel to (.+)",
        r"visit (.+)",
        r"go to (.+)",
        r"plan (?:a )?trip to (.+)",
        r"itinerary for (.+)",
        r"in (.+?) for \d+\s*days?",
    ]

    for pattern in patterns:
        match = re.search(pattern, user_query, re.IGNORECASE)
        if match:
            return _cleanup_destination(match.group(1))

    return None


def _extract_days(user_query: str) -> int | None:
    match = re.search(r"(\d+)\s*(day|days)", user_query, re.IGNORECASE)
    if match:
        return int(match.group(1))
    return None


def planner_node(state: AtlasState) -> AtlasState:
    user_query = state.get("user_query", "")
    query_lower = user_query.lower()

    destination = _extract_destination(user_query) or state.get("destination") or "the requested destination"
    duration_days = state.get("duration_days") or _extract_days(user_query) or 3
    trip_start_date = _extract_start_date(user_query)

    if "luxury" in query_lower:
        travel_style = "luxury"
    elif "budget" in query_lower or "cheap" in query_lower:
        travel_style = "budget"
    elif "adventure" in query_lower:
        travel_style = "adventure"
    elif "family" in query_lower:
        travel_style = "family"
    else:
        travel_style = state.get("travel_style", "balanced")

    group_type = state.get("group_type", "solo")
    if "couple" in query_lower:
        group_type = "couple"
    elif "family" in query_lower:
        group_type = "family"
    elif "friends" in query_lower:
        group_type = "friends"
    elif "business" in query_lower:
        group_type = "business"

    goals = [
        k
        for k in ["food", "nightlife", "beaches", "culture", "adventure", "shopping", "relaxation"]
        if k in query_lower
    ]

    return {
        "destination": destination,
        "duration_days": duration_days,
        "travel_style": travel_style,
        "group_type": group_type,
        "goals": goals,
        "trip_start_date": trip_start_date,
    }
