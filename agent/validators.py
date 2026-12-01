"""Deterministic post-filters for LLM-extracted place entities.

This is the hand-written cleanup that used to live inline in
``structurer_node``: reject generic/garbage names, keep activities free of
sightseeing landmarks, and deduplicate. It is pure and unit-tested so the LLM's
structured output can be trusted-but-verified without another model call.
"""

from __future__ import annotations

import re

# Phrases that signal the "name" is actually prose, not a venue name.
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

# Exact strings that are too generic to be a real venue.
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

# Words that disqualify something from being an "activity" (these are sights).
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


def clean_name(name: str) -> str:
    name = str(name or "").strip()
    name = name.replace("’", "'").replace("–", "-").replace("—", "-")
    name = re.sub(r"\s+", " ", name)

    prefixes = ["the ", "a ", "an "]
    lowered = name.lower()
    for prefix in prefixes:
        if lowered.startswith(prefix):
            name = name[len(prefix) :].strip()
            lowered = name.lower()

    name = name.strip(" .,:;()[]{}-")
    return name


def is_bad_name(name: str) -> bool:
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
    return bool(re.search(r"[.!?]", name))


def clean_summary(summary: str) -> str:
    summary = str(summary or "").strip()
    summary = summary.replace("’", "'").replace("–", "-").replace("—", "-")
    summary = re.sub(r"\s+", " ", summary)
    return summary[:180]


def clean_rows(rows, kind: str) -> list[dict]:
    """Filter and normalize a list of ``{name, summary, best_time|meal}`` dicts.

    ``kind`` is one of ``attraction`` / ``restaurant`` / ``activity``.
    """
    out: list[dict] = []
    seen: set[str] = set()

    if not isinstance(rows, list):
        return out

    for row in rows:
        if not isinstance(row, dict):
            continue

        name = clean_name(row.get("name", ""))
        summary = clean_summary(row.get("summary", ""))

        if is_bad_name(name):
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
