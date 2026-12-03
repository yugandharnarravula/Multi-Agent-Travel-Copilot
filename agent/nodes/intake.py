"""Intake node: LLM-driven request understanding with a regex fallback.

Replaces the keyword ``supervisor`` and the regex ``planner``. An LLM parses the
free-text request into a typed :class:`TripRequest` (including ``missing_info``
and a clarification question). Deterministic guards then enforce planability
(destination present, 1..14 days). If the LLM call fails, we fall back to the
old regex planner so the system degrades instead of breaking — the two paths
can be compared in the evaluation (Phase 4).
"""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage

from agent.nodes.planner import planner_node
from agent.prompts import load as load_prompt
from agent.schemas import TripRequest
from agent.state import AtlasState
from agent.structured_output import structured_invoke

logger = logging.getLogger(__name__)

MAX_DAYS = 14
_PLACEHOLDER_DEST = "the requested destination"


def _route_plan(state: AtlasState) -> dict[str, bool]:
    # Honor the caller's explicit opt-outs; always discover for a trip.
    return {
        "needs_discovery": True,
        "needs_weather": bool(state.get("include_weather", True)),
        "needs_budget": bool(state.get("include_budget", True)),
    }


def _apply_guards(destination: str | None, days: int | None) -> tuple[bool, list[str], str | None]:
    """Deterministic planability checks. Returns (needs_clarification, missing, question)."""
    missing: list[str] = []
    if not destination or destination.strip().lower() == _PLACEHOLDER_DEST:
        missing.append("no destination")
    if days is not None and days <= 0:
        missing.append("duration must be at least 1 day")
    if days is not None and days > MAX_DAYS:
        missing.append(f"duration exceeds the {MAX_DAYS}-day maximum")

    if not missing:
        return False, [], None

    if "no destination" in missing:
        question = "Where would you like to travel?"
    else:
        question = f"That duration isn't plannable ({', '.join(missing)}). How many days (1-{MAX_DAYS})?"
    return True, missing, question


def _fallback(state: AtlasState) -> AtlasState:
    logger.warning("intake: LLM parse failed, using regex planner fallback")
    planned = planner_node(state)
    days = planned.get("duration_days")
    needs_clar, missing, question = _apply_guards(planned.get("destination"), days)
    planned.update(
        {
            "route_plan": _route_plan(state),
            "needs_clarification": needs_clar,
            "missing_info": missing,
            "clarification_question": question,
            "intake_source": "regex_fallback",
        }
    )
    return planned


def intake_node_factory(llm):
    prompt = load_prompt("intake")

    def node(state: AtlasState) -> AtlasState:
        user_query = state.get("user_query", "")
        default_days = int(state.get("duration_days", 3) or 3)

        result = structured_invoke(
            llm,
            TripRequest,
            [SystemMessage(content=prompt.text), HumanMessage(content=user_query)],
        )

        prompt_versions = dict(state.get("prompt_versions", {}))
        prompt_versions["intake"] = prompt.version
        repairs = int(state.get("schema_repairs", 0)) + result.repairs

        if result.failed or result.value is None:
            out = _fallback(state)
            out["prompt_versions"] = prompt_versions
            out["schema_repairs"] = repairs
            return out

        req: TripRequest = result.value  # type: ignore[assignment]
        days = req.duration_days or default_days

        # Deterministic guards always run (missing destination, or an explicitly
        # typed duration that's out of range).
        guard_clar, guard_missing, guard_q = _apply_guards(req.destination, req.duration_days)

        # The UI's sidebar always supplies a valid duration, style and group, so
        # we never clarify about those. Only honor the LLM's clarification when
        # it's about the destination (missing or too ambiguous to geocode).
        dest = (req.destination or "").strip()
        dest_missing = not dest or dest.lower() == _PLACEHOLDER_DEST
        llm_dest_clar = bool(req.needs_clarification and dest_missing)

        needs_clar = guard_clar or llm_dest_clar
        missing = list(dict.fromkeys([*guard_missing, *(req.missing_info if llm_dest_clar else [])]))
        question = guard_q or (req.clarification_question if llm_dest_clar else None)

        # The sidebar sets style/group too. Only let the LLM override them when it
        # actually found a non-default value in the text; otherwise keep the
        # caller's selection instead of clobbering it with the schema default.
        travel_style = req.travel_style if req.travel_style != "balanced" else (state.get("travel_style") or "balanced")
        group_type = req.group_type if req.group_type != "solo" else (state.get("group_type") or "solo")

        return {
            "destination": req.destination or _PLACEHOLDER_DEST,
            "duration_days": days,
            "travel_style": travel_style,
            "group_type": group_type,
            "goals": req.goals,
            "trip_start_date": req.trip_start_date,
            "route_plan": _route_plan(state),
            "needs_clarification": needs_clar,
            "missing_info": missing,
            "clarification_question": question,
            "intake_source": "llm",
            "prompt_versions": prompt_versions,
            "schema_repairs": repairs,
        }

    return node
