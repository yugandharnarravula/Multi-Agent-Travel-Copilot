"""Tests for the resilient HTTP layer: breaker, rate limiter, retries, errors."""

from __future__ import annotations

import time

import httpx
import pytest
import respx

from utils.http import (
    CircuitBreaker,
    ClientRequestError,
    RateLimiter,
    ResilientHTTP,
    ServerError,
)


def test_circuit_breaker_opens_and_half_opens() -> None:
    cb = CircuitBreaker(fail_max=2, reset_timeout=0.05)
    assert cb.allow() is True
    cb.record_failure()
    assert cb.allow() is True  # 1 failure < fail_max
    cb.record_failure()
    assert cb.allow() is False  # open
    time.sleep(0.06)
    assert cb.allow() is True  # half-open probe allowed
    cb.record_success()
    assert cb.allow() is True


def test_rate_limiter_spaces_calls() -> None:
    rl = RateLimiter(min_interval=0.05)
    start = time.monotonic()
    rl.wait()
    rl.wait()
    assert time.monotonic() - start >= 0.05


@respx.mock
def test_retries_then_succeeds_on_500() -> None:
    route = respx.get("https://example.test/data").mock(
        side_effect=[httpx.Response(500), httpx.Response(200, json={"ok": True})]
    )
    http = ResilientHTTP(max_attempts=3)
    data = http.get_json("https://example.test/data")
    assert data == {"ok": True}
    assert route.call_count == 2
    http.close()


@respx.mock
def test_5xx_exhausts_and_raises_server_error() -> None:
    respx.get("https://example.test/down").mock(return_value=httpx.Response(503))
    http = ResilientHTTP(max_attempts=2)
    with pytest.raises(ServerError):
        http.get_json("https://example.test/down")
    http.close()


@respx.mock
def test_4xx_is_not_retried() -> None:
    route = respx.get("https://example.test/missing").mock(return_value=httpx.Response(404, text="nope"))
    http = ResilientHTTP(max_attempts=3)
    with pytest.raises(ClientRequestError):
        http.get_json("https://example.test/missing")
    assert route.call_count == 1  # 404 is terminal, not retried
    http.close()


@respx.mock
def test_breaker_short_circuits_after_repeated_failures() -> None:
    respx.get("https://flaky.test/x").mock(return_value=httpx.Response(500))
    http = ResilientHTTP(max_attempts=1, breaker_fail_max=2, breaker_reset=5.0)
    for _ in range(2):
        with pytest.raises(ServerError):
            http.get_json("https://flaky.test/x")
    # Breaker now open -> next call short-circuits (CircuitOpenError subclasses HTTPLayerError)
    from utils.http import CircuitOpenError

    with pytest.raises(CircuitOpenError):
        http.get_json("https://flaky.test/x")
    http.close()
