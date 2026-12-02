from __future__ import annotations

from typing import Any, TypedDict


class AtlasState(TypedDict, total=False):
    user_query: str
    messages: list[Any]

    route_plan: dict[str, bool]

    destination: str
    duration_days: int
    travel_style: str
    group_type: str
    goals: list[str]
    trip_start_date: str | None

    include_budget: bool
    include_weather: bool

    # Phase 1: intake / structured-output metadata (added, nothing renamed).
    needs_clarification: bool
    missing_info: list[str]
    clarification_question: str | None
    intake_source: str
    schema_repairs: int
    warnings: list[str]
    prompt_versions: dict[str, str]

    attractions_raw: str
    restaurants_raw: str
    activities_raw: str
    transportation: str
    weather: str
    budget: str

    structured_places_raw: dict
    structured_places: dict
    day_plans: list[dict]
    attraction_details: dict[str, dict]

    critique: str
    approved: bool
    final_payload: dict

    # Phase 3: critic revision loop.
    needs_revision: bool
    revision: int
    revision_issues: list[str]
    critique_scores: dict[str, float]
