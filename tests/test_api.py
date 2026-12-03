"""API tests with a fake graph (no network, no real model calls)."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

_PAYLOAD = {
    "trip_title": "Paris Trip",
    "destination": "Paris",
    "duration_days": 3,
    "days": [],
    "warnings": [],
    "needs_clarification": False,
}


class _FakeGraph:
    async def ainvoke(self, _inp: dict) -> dict:
        return {"final_payload": dict(_PAYLOAD)}

    async def astream(self, _inp: dict, stream_mode: str = "updates"):
        yield {"intake": {"destination": "Paris"}}
        yield {"finalizer": {"final_payload": dict(_PAYLOAD)}}


class _FakeBuilder:
    def __init__(self, *_a, **_k) -> None:
        pass

    def __call__(self):
        return _FakeGraph()


@pytest.fixture
def client(monkeypatch, tmp_path):
    import api.main as main
    from tools import store

    monkeypatch.setattr(main, "GraphBuilder", _FakeBuilder)
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "atlas.sqlite3")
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


def test_metrics_endpoint(client) -> None:
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "atlas_requests_total" in r.text


def test_metrics_requires_token_when_set(client, monkeypatch) -> None:
    import api.main as main

    monkeypatch.setattr(main, "METRICS_AUTH_TOKEN", "secret-token")
    assert client.get("/metrics").status_code == 401
    assert client.get("/metrics", headers={"Authorization": "Bearer wrong"}).status_code == 401
    ok = client.get("/metrics", headers={"Authorization": "Bearer secret-token"})
    assert ok.status_code == 200
    assert "atlas_requests_total" in ok.text


def test_query_returns_trace_id_and_feedback_roundtrip(client) -> None:
    r = client.post("/query", json={"question": "Plan a trip to Paris for 3 days"})
    trace_id = r.json()["trace_id"]
    assert trace_id
    fb = client.post("/feedback", json={"trace_id": trace_id, "rating": -1, "issue_type": "quality"})
    assert fb.status_code == 200
    assert fb.json()["ok"] is True


def test_stream_emits_nodes_and_trace_id(client) -> None:
    # The streaming path (used by the Streamlit UI) must attach a trace_id so
    # feedback/replay work — regression guard for the real-flow bug.
    with client.stream("POST", "/query/stream", json={"question": "Plan a trip to Paris for 3 days"}) as r:
        assert r.status_code == 200
        body = "".join(r.iter_text())
    assert "event: node" in body
    assert "event: result" in body
    assert '"trace_id"' in body


def test_rate_limit_returns_429(client, monkeypatch) -> None:
    import api.main as main

    monkeypatch.setattr(main, "RATE_LIMIT", 2)
    main._hits.clear()
    payload = {"question": "Plan a trip to Paris for 3 days"}
    codes = [client.post("/query", json=payload).status_code for _ in range(3)]
    assert codes.count(429) >= 1
