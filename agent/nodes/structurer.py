from __future__ import annotations

import json
import re

from langchain_core.messages import HumanMessage, SystemMessage

from agent.state import AtlasState


SYSTEM_PROMPT = """
You extract CLEAN TRAVEL ENTITIES from messy travel search text.

Return STRICT JSON only.

Rules:
- Destination-aware: keep only places plausibly in the requested destination/metro area.
- Output ONLY actual place or venue names.
- No addresses.
- No sentences.
- No descriptions.
- No review counts, prices, ratings, cuisine blurbs, or commentary.
- No generic phrases like "best restaurants", "things to do", "famous attractions".
- Restaurant names must be just the venue name.
- Attraction names must be just the landmark/place name.
- Activity names must be REAL activity venues or entertainment locations only.
- Do not use landmarks, museums, bridges, towers, parks, memorials, temples, or other sightseeing attractions as activities.
- Good activities include: shows, clubs, bars, jazz venues, theatre, comedy clubs, nightlife spots, live music venues, cruises, entertainment centers, workshops, markets used as activity destinations.
- Deduplicate aggressively.
- Do not invent anything.

Schema:
{
  "attractions": [{"name": "", "summary": "", "best_time": "morning"}],
  "restaurants": [{"name": "", "summary": "", "meal": "lunch"}],
  "activities": [{"name": "", "summary": "", "best_time": "evening"}]
}
"""


BAD_PHRASES = [
    "some of the most",
    "known for",
    "ranges from",
    "famous for",
    "one of the best",
    "among the best",
    "among the most",
    "with",
    "offers",
    "offering",
    "experience",
    "celebrated",
    "dining spots",
    "top attractions",
    "things to do",
    "best restaurants",
    "in and around",
    "for visitors",
    "city's",
    "city’s",
    "vibrant scene",
    "include",
    "including",
    "which",
    "where",
    "while",
]

GENERIC_EXACT = {
    "new delhi",
    "delhi",
    "india",
    "new york city",
    "new york",
    "nyc",
    "tokyo",
    "paris",
    "london",
    "restaurants",
    "attractions",
    "activities",
    "museum",
    "garden",
    "gardens",
    "food",
    "culture",
    "history",
    "art",
    "music",
}

ACTIVITY_BANNED = [
    "bridge",
    "tower",
    "building",
    "museum",
    "memorial",
    "park",
    "temple",
    "cathedral",
    "church",
    "mosque",
    "fort",
    "tomb",
    "gate",
    "palace",
    "terminal",
    "station",
    "zoo",
    "aquarium",
    "gallery",
    "monument",
    "observatory",
]


def _extract_json(text: str) -> dict:
    text = text.strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return {"attractions": [], "restaurants": [], "activities": []}

    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return {"attractions": [], "restaurants": [], "activities": []}


def _clean_name(name: str) -> str:
    name = str(name or "").strip()
    name = name.replace("’", "'").replace("–", "-").replace("—", "-")
    name = re.sub(r"\s+", " ", name)

    prefixes = ["the ", "a ", "an "]
    lowered = name.lower()
    for prefix in prefixes:
        if lowered.startswith(prefix):
            name = name[len(prefix):].strip()
            lowered = name.lower()

    name = name.strip(" .,:;()[]{}-")
    return name


def _is_bad_name(name: str) -> bool:
    low = name.lower().strip()

    if not low:
        return True
    if len(low) < 3:
        return True
    if low in GENERIC_EXACT:
        return True
    if "," in name:
        return True
    if len(name.split()) > 8:
        return True
    if any(p in low for p in BAD_PHRASES):
        return True
    if re.search(r"\d{4,}", name):
        return True
    if re.search(r"[.!?]", name):
        return True

    return False


def _clean_summary(summary: str) -> str:
    summary = str(summary or "").strip()
    summary = summary.replace("’", "'").replace("–", "-").replace("—", "-")
    summary = re.sub(r"\s+", " ", summary)
    return summary[:180]


def _clean_rows(rows, kind: str):
    out = []
    seen = set()

    if not isinstance(rows, list):
        return out

    for row in rows:
        if not isinstance(row, dict):
            continue

        name = _clean_name(row.get("name", ""))
        summary = _clean_summary(row.get("summary", ""))

        if _is_bad_name(name):
            continue

        if kind == "activity":
            low = name.lower()
            if any(word in low for word in ACTIVITY_BANNED):
                continue

        key = name.lower()
        if key in seen:
            continue
        seen.add(key)

        if kind == "restaurant":
            meal = str(row.get("meal", "any")).strip().lower()
            if meal not in {"lunch", "dinner", "any"}:
                meal = "any"
            out.append({"name": name, "summary": summary, "meal": meal})

        elif kind == "activity":
            best_time = str(row.get("best_time", "evening")).strip().lower()
            if best_time not in {"evening", "afternoon", "any"}:
                best_time = "evening"
            out.append({"name": name, "summary": summary, "best_time": best_time})

        else:
            best_time = str(row.get("best_time", "any")).strip().lower()
            if best_time not in {"morning", "afternoon", "any"}:
                best_time = "any"
            out.append({"name": name, "summary": summary, "best_time": best_time})

    return out


def structurer_node_factory(llm):
    def node(state: AtlasState) -> AtlasState:
        destination = state.get("destination", "")
        user_query = state.get("user_query", "")
        attractions_raw = state.get("attractions_raw", "")
        restaurants_raw = state.get("restaurants_raw", "")
        activities_raw = state.get("activities_raw", "")

        human = f"""
Destination: {destination}
User query: {user_query}

Raw attractions text:
{attractions_raw}

Raw restaurants text:
{restaurants_raw}

Raw activities text:
{activities_raw}

Return JSON only.
"""

        response = llm.invoke(
            [
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=human),
            ]
        )

        parsed = _extract_json(response.content if hasattr(response, "content") else str(response))

        cleaned = {
            "attractions": _clean_rows(parsed.get("attractions", []), "attraction")[:20],
            "restaurants": _clean_rows(parsed.get("restaurants", []), "restaurant")[:20],
            "activities": _clean_rows(parsed.get("activities", []), "activity")[:12],
        }

        return {"structured_places_raw": cleaned}

    return node