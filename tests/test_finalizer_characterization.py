"""Characterization tests for the finalizer payload shape.

The /query endpoint returns finalizer output verbatim, so this shape is the
public API contract. Phase 1+ must ADD fields, never rename these.
"""

from __future__ import annotations

from agent.nodes.finalizer import finalizer_node


def _state() -> dict:
    return {
        "destination": "paris",
        "duration_days": 2,
        "weather": "mild",
        "budget": "500 USD",
        "attraction_details": {
            "Louvre": {
                "extract": "A famous museum.",
                "thumbnail": "http://img/louvre.jpg",
                "wikipedia_url": "http://wiki/Louvre",
            }
        },
        "day_plans": [
            {
                "day": 1,
                "title": "Louvre day",
                "items": [
                    {
                        "type": "attraction",
                        "slot": "Morning",
                        "name": "Louvre",
                        "address": "Rue de Rivoli",
                        "summary": "art",
                        "google_maps_url": "http://maps/louvre",
                        "lat": 48.86,
                        "lon": 2.33,
                    },
                    {
                        "type": "restaurant",
                        "slot": "Lunch",
                        "name": "Cafe de Flore",
                        "lat": 48.85,
                        "lon": 2.33,
                    },
                ],
                "route_segments": [{"from": "Louvre", "to": "Cafe de Flore"}],
            }
        ],
    }


def test_payload_top_level_keys() -> None:
    payload = finalizer_node(_state())["final_payload"]
    # Contract: these original keys must always be present (never renamed/removed).
    original = {"trip_title", "destination", "duration_days", "weather", "budget", "days"}
    assert original <= set(payload)
    # Phase 1 additive keys (new fields are allowed, renames are not).
    added = {"warnings", "needs_clarification", "clarification_question", "prompt_versions"}
    assert added <= set(payload)
    assert payload["trip_title"] == "Paris Trip"
    assert payload["destination"] == "paris"
    assert payload["duration_days"] == 2
    assert payload["needs_clarification"] is False


def test_attraction_enriched_with_details() -> None:
    payload = finalizer_node(_state())["final_payload"]
    louvre = payload["days"][0]["items"][0]
    assert louvre["type"] == "attraction"
    assert louvre["about"] == "A famous museum."
    assert louvre["thumbnail"] == "http://img/louvre.jpg"
    assert louvre["wikipedia_url"] == "http://wiki/Louvre"
    assert louvre["display_name"] == "Louvre"


def test_restaurant_item_has_no_attraction_fields() -> None:
    payload = finalizer_node(_state())["final_payload"]
    cafe = payload["days"][0]["items"][1]
    assert cafe["type"] == "restaurant"
    assert "about" not in cafe
    assert cafe["address"] is None


def test_route_segments_passed_through() -> None:
    payload = finalizer_node(_state())["final_payload"]
    assert payload["days"][0]["route_segments"] == [{"from": "Louvre", "to": "Cafe de Flore"}]
