"""Typed contracts for the travel-planning graph (Pydantic v2).

These models are the single source of truth for the shapes that flow between
nodes and out of the API. LLM nodes emit the ``*Extracted*`` / request models via
provider-native structured output; deterministic nodes enrich them into
``Place`` / ``DayPlan`` / ``Itinerary``.

The public API (``/query``) serializes :class:`Itinerary`. Fields may be ADDED
over time but existing field names are part of the contract and must not be
renamed.
"""

from typing import Literal

from pydantic import BaseModel, Field

# ---- enums expressed as Literals (JSON-schema friendly) ----
TravelStyle = Literal["budget", "balanced", "luxury", "adventure", "family"]
GroupType = Literal["solo", "couple", "family", "friends", "business"]
PlaceKind = Literal["attraction", "restaurant", "activity"]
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

    attractions: list[ExtractedPlace] = Field(default_factory=list)
    restaurants: list[ExtractedPlace] = Field(default_factory=list)
    activities: list[ExtractedPlace] = Field(default_factory=list)


class Place(BaseModel):
    """A geocoded, enriched place ready for day planning."""

    name: str
    kind: PlaceKind
    summary: str = ""
    best_time: BestTime = "any"
    meal: Meal = "any"
    lat: float | None = None
    lon: float | None = None
    address: str | None = None
    google_maps_url: str | None = None
    source: str = Field(default="unknown", description="Where the geo/record came from, e.g. 'geoapify'.")
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    resolved: bool = False


# ---- planning ----
class RouteSegment(BaseModel):
    from_name: str = Field(alias="from")
    to: str
    duration_min: float | None = None
    distance_miles: float | None = None
    mode: str | None = None

    model_config = {"populate_by_name": True}


class DayItem(BaseModel):
    type: PlaceKind
    slot: str
    name: str
    display_name: str | None = None
    summary: str | None = None
    address: str | None = None
    google_maps_url: str | None = None
    lat: float | None = None
    lon: float | None = None
    about: str | None = None
    thumbnail: str | None = None
    wikipedia_url: str | None = None


class DayPlan(BaseModel):
    day: int
    title: str
    items: list[DayItem] = Field(default_factory=list)
    route_segments: list[dict] = Field(default_factory=list)


# ---- weather / budget ----
class WeatherSummary(BaseModel):
    text: str = ""
    available: bool = True
    source: str = "openweathermap"


class BudgetLine(BaseModel):
    label: str
    amount_usd: float


class BudgetBreakdown(BaseModel):
    currency: str = "USD"
    lines: list[BudgetLine] = Field(default_factory=list)
    total_usd: float = 0.0
    daily_usd: float = 0.0
    converted_total: float | None = None
    converted_currency: str | None = None
    text: str = ""


# ---- critique ----
class Critique(BaseModel):
    """Output of the critic (LLM-as-judge + deterministic validators)."""

    scores: dict[str, float] = Field(
        default_factory=dict,
        description="Named 0-1 quality scores, e.g. {'relevance': 0.8, 'coherence': 0.9}.",
    )
    issues: list[str] = Field(default_factory=list)
    needs_revision: bool = False


# ---- errors / final ----
class ToolError(BaseModel):
    tool: str
    message: str
    recoverable: bool = True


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
