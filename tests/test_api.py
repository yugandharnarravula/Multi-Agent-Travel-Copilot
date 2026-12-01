"""API tests with a fake graph (no network, no real model calls)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


class _FakeGraph:
    async def ainvoke(self, _inp: dict) -> dict:
        return {
            "final_payload": {
                "trip_title": "Paris Trip",
                "destination": "Paris",
                "duration_days": 3,
                "days": [],
                "warnings": [],
                "needs_clarification": False,
            }
        }


class _FakeBuilder:
    def __init__(self, *_a, **_k) -> None:
        pass

    def __call__(self):
        return _FakeGraph()


@pytest.fixture
def client(monkeypatch):
    import api.main as main

    monkeypatch.setattr(main, "GraphBuilder", _FakeBuilder)
    with TestClient(main.app) as c:
        yield c


def test_health(client) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_ready_reports_missing_keys(client, monkeypatch) -> None:
    r = client.get("/ready")
    # 200 or 503 depending on local env; body always lists missing_keys.
    assert "missing_keys" in r.json()


def test_query_returns_payload_and_request_id(client) -> None:
    r = client.post("/query", json={"question": "Plan a trip to Paris for 3 days"})
    assert r.status_code == 200
    body = r.json()
    assert body["destination"] == "Paris"
    assert "request_id" in body
    assert "X-Request-ID" in r.headers


def test_input_validation_rejects_bad_duration(client) -> None:
    r = client.post("/query", json={"question": "Plan a trip", "duration_days": 60})
    assert r.status_code == 422


def test_input_validation_rejects_short_question(client) -> None:
    r = client.post("/query", json={"question": "x"})
    assert r.status_code == 422


def test_rate_limit_returns_429(client, monkeypatch) -> None:
    import api.main as main

    monkeypatch.setattr(main, "RATE_LIMIT", 2)
    main._hits.clear()
    payload = {"question": "Plan a trip to Paris for 3 days"}
    codes = [client.post("/query", json=payload).status_code for _ in range(3)]
    assert codes.count(429) >= 1
