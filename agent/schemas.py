"""Typed contracts for the travel-planning graph (Pydantic v2).

LLM nodes emit the request/extraction models via provider-native structured
output; the public API (``/query``) serializes :class:`Itinerary`. Field names
are part of the contract — add fields, don't rename.
"""

from typing import Literal

from pydantic import BaseModel, Field

# ---- enums expressed as Literals (JSON-schema friendly) ----
TravelStyle = Literal["budget", "balanced", "luxury", "adventure", "family"]
GroupType = Literal["solo", "couple", "family", "friends", "business"]
BestTime = Literal["morning", "afternoon", "evening", "any"]
Meal = Literal["lunch", "dinner", "any"]


# ---- intake ----
class TripRequest(BaseModel):
    """Structured interpretation of the user's free-text request.

    Produced by the intake agent. When the request is unusable as-is
    (no destination, impossible duration, contradictory dates) the agent sets
    ``needs_clarification`` and fills ``missing_info`` / ``clarification_question``
    instead of guessing.
    """

    destination: str | None = Field(
        default=None, description="City or place name only, e.g. 'Paris' or 'Paris, Texas'. Null if absent."
    )
    duration_days: int | None = Field(default=None, description="Number of days requested. Null if not stated.")
    trip_start_date: str | None = Field(
        default=None, description="ISO date YYYY-MM-DD if a concrete start date is given, else null."
    )
    travel_style: TravelStyle = Field(default="balanced")
    group_type: GroupType = Field(default="solo")
    goals: list[str] = Field(
        default_factory=list,
        description="Stated interests, e.g. ['food', 'nightlife', 'museums'].",
    )
    needs_clarification: bool = Field(
        default=False, description="True if the request cannot be planned without more info."
    )
    missing_info: list[str] = Field(
        default_factory=list,
        description="What is missing or contradictory, e.g. ['no destination', 'duration is 0'].",
    )
    clarification_question: str | None = Field(
        default=None, description="A single question to ask the user when needs_clarification is true."
    )


# ---- discovery / structuring ----
class ExtractedPlace(BaseModel):
    name: str = Field(description="Just the venue/landmark name, no address or commentary.")
    summary: str = Field(default="", description="One short phrase, <=180 chars.")
    best_time: BestTime = Field(default="any")
    meal: Meal = Field(default="any", description="Only meaningful for restaurants.")


class StructuredPlaces(BaseModel):
    """Schema the structurer LLM must return."""

    attractions: list[ExtractedPlace] = Field(
        default_factory=list,
        description=(
            "Sightseeing landmarks and places of interest: monuments, museums, "
            "squares, fountains, parks, ruins, churches, towers, viewpoints. "
            "Populate this from the raw attractions text — it should rarely be empty."
        ),
    )
    restaurants: list[ExtractedPlace] = Field(
        default_factory=list, description="Named restaurants, cafes, bars and food venues."
    )
    activities: list[ExtractedPlace] = Field(
        default_factory=list,
        description=(
            "Things to DO (not sights to see): shows, nightlife, live music, "
            "cruises, workshops, classes, tours. Never put landmarks/museums here."
        ),
    )


# ---- critique ----
class Critique(BaseModel):
    """Output of the critic (LLM-as-judge + deterministic validators)."""

    scores: dict[str, float] = Field(
        default_factory=dict,
        description="Named 0-1 quality scores, e.g. {'relevance': 0.8, 'coherence': 0.9}.",
    )
    issues: list[str] = Field(default_factory=list)
    needs_revision: bool = False


# ---- final ----
class Itinerary(BaseModel):
    """The public /query response body."""

    trip_title: str
    destination: str
    duration_days: int
    weather: str = ""
    budget: str = ""
    days: list[dict] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    needs_clarification: bool = False
    clarification_question: str | None = None
    prompt_versions: dict[str, str] = Field(default_factory=dict)
