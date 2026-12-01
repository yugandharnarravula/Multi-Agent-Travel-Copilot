"""Fixed set of 30 trip requests used for latency benchmarking.

The same dataset is used for the baseline ("before") and the post-parallelism
("after") runs so the comparison is apples-to-apples. Cities and durations are
varied; the list is intentionally frozen (do not shuffle or randomize) so that
numbers from different runs are directly comparable.
"""

from __future__ import annotations

from typing import TypedDict


class BenchRequest(TypedDict):
    question: str
    duration_days: int
    travel_style: str
    group_type: str
    include_budget: bool
    include_weather: bool


def _r(
    question: str,
    days: int,
    style: str = "balanced",
    group: str = "solo",
) -> BenchRequest:
    return {
        "question": question,
        "duration_days": days,
        "travel_style": style,
        "group_type": group,
        "include_budget": True,
        "include_weather": True,
    }


# 30 fixed requests: varied cities, durations (1-7), styles, groups.
REQUESTS: list[BenchRequest] = [
    _r("Plan a trip to Paris for 3 days", 3, "balanced", "couple"),
    _r("Plan a trip to Tokyo for 5 days", 5, "luxury", "solo"),
    _r("Plan a trip to Rome for 2 days", 2, "budget", "friends"),
    _r("Plan a trip to Barcelona for 4 days", 4, "balanced", "couple"),
    _r("Plan a trip to London for 3 days", 3, "luxury", "family"),
    _r("Plan a trip to Bangkok for 6 days", 6, "budget", "solo"),
    _r("Plan a trip to New York City for 4 days", 4, "balanced", "friends"),
    _r("Plan a trip to Lisbon for 2 days", 2, "balanced", "couple"),
    _r("Plan a trip to Amsterdam for 3 days", 3, "budget", "friends"),
    _r("Plan a trip to Dubai for 5 days", 5, "luxury", "family"),
    _r("Plan a trip to Singapore for 4 days", 4, "balanced", "couple"),
    _r("Plan a trip to Istanbul for 3 days", 3, "budget", "solo"),
    _r("Plan a trip to Berlin for 2 days", 2, "balanced", "friends"),
    _r("Plan a trip to Vienna for 3 days", 3, "luxury", "couple"),
    _r("Plan a trip to Prague for 4 days", 4, "budget", "friends"),
    _r("Plan a trip to Kyoto for 3 days", 3, "balanced", "solo"),
    _r("Plan a trip to Sydney for 5 days", 5, "balanced", "family"),
    _r("Plan a trip to San Francisco for 3 days", 3, "luxury", "couple"),
    _r("Plan a trip to Mumbai for 4 days", 4, "budget", "solo"),
    _r("Plan a trip to Cairo for 3 days", 3, "balanced", "friends"),
    _r("Plan a trip to Athens for 2 days", 2, "budget", "couple"),
    _r("Plan a trip to Seoul for 5 days", 5, "balanced", "solo"),
    _r("Plan a trip to Mexico City for 4 days", 4, "budget", "friends"),
    _r("Plan a trip to Edinburgh for 2 days", 2, "balanced", "couple"),
    _r("Plan a trip to Marrakech for 3 days", 3, "luxury", "family"),
    _r("Plan a trip to Vancouver for 4 days", 4, "balanced", "solo"),
    _r("Plan a trip to Budapest for 3 days", 3, "budget", "friends"),
    _r("Plan a trip to Hanoi for 5 days", 5, "budget", "couple"),
    _r("Plan a trip to Copenhagen for 2 days", 2, "luxury", "solo"),
    _r("Plan a trip to Buenos Aires for 4 days", 4, "balanced", "friends"),
]

assert len(REQUESTS) == 30, "benchmark dataset must contain exactly 30 requests"
