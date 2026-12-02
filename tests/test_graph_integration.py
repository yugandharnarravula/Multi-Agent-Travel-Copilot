"""End-to-end graph integration test with fake LLMs and fake clients (no network).

Exercises the real LangGraph wiring and state flow intake -> ... -> finalizer
without any API keys or HTTP, so a reviewer can trust the graph composes.
"""

from __future__ import annotations

import pytest

from agent.schemas import Critique, ExtractedPlace, StructuredPlaces, TripRequest
from tests.fakes import FakeLLM

_COORDS = {
    "Louvre": (48.861, 2.336),
    "Eiffel Tower": (48.858, 2.294),
    "Montmartre": (48.886, 2.343),
    "Cafe Marly": (48.863, 2.335),
    "Paris": (48.856, 2.352),
}


@pytest.fixture
def graph(monkeypatch):
    for key in [
        "GROQ_API_KEY",
        "GEOAPIFY_API_KEY",
        "OPENWEATHERMAP_API_KEY",
        "OPENROUTESERVICE_API_KEY",
        "EXCHANGE_RATE_API_KEY",
        "TAVILY_API_KEY",
    ]:
        monkeypatch.setenv(key, "test-key")

    from agent.graph_builder import GraphBuilder
    from agent.nodes.critic import critic_node_factory
    from agent.nodes.intake import intake_node_factory
    from agent.nodes.structurer import structurer_node_factory

    builder = GraphBuilder()

    builder.intake = intake_node_factory(
        FakeLLM([TripRequest(destination="Paris", duration_days=2, travel_style="balanced")])
    )
    builder.structurer = structurer_node_factory(
        FakeLLM(
            [
                StructuredPlaces(
                    attractions=[
                        ExtractedPlace(name="Louvre", best_time="morning"),
                        ExtractedPlace(name="Eiffel Tower", best_time="afternoon"),
                        ExtractedPlace(name="Montmartre", best_time="morning"),
                    ],
                    restaurants=[ExtractedPlace(name="Cafe Marly", meal="lunch")],
                    activities=[],
                )
            ]
        )
    )
    builder.critic = critic_node_factory(FakeLLM([Critique(scores={"relevance": 0.9}, needs_revision=False)]))

    def fake_geo(name, city_hint=None):
        lat, lon = _COORDS.get(name, (48.86, 2.35))
        return {
            "name": name,
            "formatted": name,
            "lat": lat,
            "lon": lon,
            "result_type": "attraction",
            "country": "France",
        }

    monkeypatch.setattr(builder.geo_client, "geocode_place", fake_geo)
    monkeypatch.setattr(builder.wiki_client, "get_summary", lambda name: None)
    monkeypatch.setattr(builder.ors_client, "get_route", lambda *a, **k: None)
    monkeypatch.setattr(builder.place_tools.tavily_client, "_run_search", lambda q: "Louvre, Eiffel Tower, Montmartre")
    monkeypatch.setattr(builder.weather_tools.weather_service, "get_current_weather", lambda *a, **k: {})
    monkeypatch.setattr(builder.weather_tools.weather_service, "get_forecast_weather", lambda *a, **k: {})
    monkeypatch.setattr(builder.currency_tools.currency_service, "convert", lambda *a, **k: 450.0)

    return builder.build_graph()


def test_graph_produces_valid_itinerary(graph) -> None:
    out = graph.invoke(
        {
            "user_query": "Plan a 2 day trip to Paris",
            "duration_days": 2,
            "include_weather": True,
            "include_budget": True,
        }
    )
    payload = out["final_payload"]
    assert payload["needs_clarification"] is False
    assert payload["destination"] == "Paris"
    assert len(payload["days"]) == 2
    items = [i for d in payload["days"] for i in d["items"]]
    assert items, "expected itinerary items"
    assert any(i.get("lat") is not None for i in items), "expected geocoded places"
    assert "prompt_versions" in payload


def test_graph_clarifies_when_destination_missing(graph, monkeypatch) -> None:
    # Re-point intake at a request with no destination; graph must clarify.
    # (Rebuild the compiled graph with the new intake.)
    from agent.graph_builder import GraphBuilder
    from agent.nodes.intake import intake_node_factory

    builder = GraphBuilder()
    builder.intake = intake_node_factory(FakeLLM([TripRequest(destination=None, duration_days=2)]))
    g = builder.build_graph()
    out = g.invoke({"user_query": "somewhere nice", "duration_days": 2})
    assert out["final_payload"]["needs_clarification"] is True
