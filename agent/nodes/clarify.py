"""Clarify node: terminal node that asks the user a question instead of guessing.

Reached when intake decides the request is not plannable as-is. Produces a valid
(but clarification-only) payload so the API contract is preserved: callers see
``needs_clarification=True`` and a question rather than a fabricated itinerary.
"""

from __future__ import annotations

from agent.state import AtlasState


def clarify_node(state: AtlasState) -> AtlasState:
    question = state.get("clarification_question") or "Could you share more details about your trip?"
    destination = state.get("destination") or ""

    payload = {
        "trip_title": "More information needed",
        "destination": destination,
        "duration_days": int(state.get("duration_days", 0) or 0),
        "weather": "",
        "budget": "",
        "days": [],
        "warnings": list(state.get("warnings", [])),
        "needs_clarification": True,
        "clarification_question": question,
        "missing_info": list(state.get("missing_info", [])),
        "prompt_versions": dict(state.get("prompt_versions", {})),
        "schema_repairs": int(state.get("schema_repairs", 0)),
    }
    return {"final_payload": payload}
