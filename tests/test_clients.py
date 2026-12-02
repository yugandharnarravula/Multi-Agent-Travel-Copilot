"""Client tests with respx: happy path + failure injection (429, 5xx, timeout,
malformed JSON, empty results). No network, no keys."""

from __future__ import annotations

import httpx
import pytest
import respx

import utils.cache as cache_mod
import utils.http as http_mod
from utils.currency_client import CurrencyConverter, CurrencyError
from utils.geoapify_client import GeoapifyClient
from utils.ors_client import ORSClient
from utils.weather_client import WeatherForecastTool
from utils.wikimedia_client import WikimediaClient


@pytest.fixture(autouse=True)
def _no_cache_fresh_http(monkeypatch):
    # Disable the result cache and reset the shared HTTP client (fresh breakers).
    monkeypatch.setattr(cache_mod, "get", lambda *a, **k: None)
    monkeypatch.setattr(cache_mod, "put", lambda *a, **k: None)
    monkeypatch.setattr(http_mod, "_http", None)
    yield
    monkeypatch.setattr(http_mod, "_http", None)


# ---- Geoapify ----
@respx.mock
def test_geoapify_success() -> None:
    respx.get(url__startswith="https://api.geoapify.com/v1/geocode/search").mock(
        return_value=httpx.Response(
            200, json={"results": [{"lat": 48.86, "lon": 2.35, "formatted": "Paris", "country": "France"}]}
        )
    )
    geo = GeoapifyClient("k").geocode_place("Paris")
    assert geo is not None
    assert geo["lat"] == 48.86 and geo["country"] == "France"


@respx.mock
def test_geoapify_empty_results_returns_none() -> None:
    respx.get(url__startswith="https://api.geoapify.com").mock(return_value=httpx.Response(200, json={"results": []}))
    assert GeoapifyClient("k").geocode_place("Nowhereville") is None


@respx.mock
def test_geoapify_5xx_degrades_to_none() -> None:
    respx.get(url__startswith="https://api.geoapify.com").mock(return_value=httpx.Response(503))
    assert GeoapifyClient("k").geocode_place("Paris") is None


@respx.mock
def test_geoapify_malformed_json_degrades() -> None:
    respx.get(url__startswith="https://api.geoapify.com").mock(return_value=httpx.Response(200, text="not json"))
    assert GeoapifyClient("k").geocode_place("Paris") is None


# ---- ORS ----
@respx.mock
def test_ors_success_summary() -> None:
    body = {"routes": [{"summary": {"distance": 1500.0, "duration": 600.0}}]}
    respx.post(url__startswith="https://api.heigit.org/openrouteservice/v2/directions").mock(
        return_value=httpx.Response(200, json=body)
    )
    client = ORSClient("k")
    route = client.get_route(2.3, 48.86, 2.35, 48.85, profile="driving-car")
    summary = client.extract_summary(route)
    assert summary["distance_km"] == 1.5 and summary["duration_min"] == 10.0


@respx.mock
def test_ors_timeout_degrades_to_none() -> None:
    respx.post(url__startswith="https://api.heigit.org").mock(side_effect=httpx.ConnectTimeout("slow"))
    assert ORSClient("k").get_route(2.3, 48.86, 2.35, 48.85, profile="foot-walking") is None


# ---- Weather ----
@respx.mock
def test_weather_success() -> None:
    respx.get(url__startswith="https://api.openweathermap.org/data/2.5/weather").mock(
        return_value=httpx.Response(200, json={"main": {"temp": 20}, "weather": [{"description": "clear"}]})
    )
    data = WeatherForecastTool("k").get_current_weather("Paris")
    assert data["main"]["temp"] == 20


@respx.mock
def test_weather_failure_returns_empty() -> None:
    respx.get(url__startswith="https://api.openweathermap.org").mock(return_value=httpx.Response(500))
    assert WeatherForecastTool("k").get_current_weather("Paris") == {}


# ---- Currency ----
@respx.mock
def test_currency_success() -> None:
    respx.get(url__startswith="https://v6.exchangerate-api.com").mock(
        return_value=httpx.Response(200, json={"result": "success", "conversion_rates": {"EUR": 0.9}})
    )
    assert CurrencyConverter("k").convert(100, "USD", "EUR") == pytest.approx(90.0)


@respx.mock
def test_currency_failure_raises() -> None:
    respx.get(url__startswith="https://v6.exchangerate-api.com").mock(return_value=httpx.Response(500))
    with pytest.raises(CurrencyError):
        CurrencyConverter("k").convert(100, "USD", "EUR")


def test_currency_rejects_negative_amount() -> None:
    with pytest.raises(ValueError):
        CurrencyConverter("k").convert(-5, "USD", "EUR")


# ---- Wikimedia ----
@respx.mock
def test_wikimedia_success() -> None:
    respx.get(url__startswith="https://en.wikipedia.org/w/api.php").mock(
        return_value=httpx.Response(200, json={"query": {"search": [{"title": "Louvre"}]}})
    )
    respx.get(url__startswith="https://en.wikipedia.org/api/rest_v1/page/summary").mock(
        return_value=httpx.Response(
            200,
            json={"title": "Louvre", "extract": "A museum.", "content_urls": {"desktop": {"page": "http://w/Louvre"}}},
        )
    )
    summary = WikimediaClient().get_summary("Louvre")
    assert summary is not None
    assert summary["extract"] == "A museum."


def test_wikimedia_skips_bad_title() -> None:
    # "museum" is a known-bad generic candidate -> no HTTP call, returns None.
    assert WikimediaClient().get_summary("museum") is None
