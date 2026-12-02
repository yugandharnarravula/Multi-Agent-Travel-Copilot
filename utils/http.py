"""Shared resilient HTTP layer.

One pooled :class:`httpx.Client` with connect/read timeouts, retries with
exponential backoff + jitter on *transient* failures only (429 / 5xx /
timeouts), per-host rate limiting, and a per-host circuit breaker. All data
clients go through :func:`get_http` so behaviour and connection pooling are
uniform, and failures surface as typed errors instead of a silent ``None``.

Why sync (not AsyncClient): the independent work (geocoding, discovery,
enrichment) is parallelized in Phase 3 with a bounded thread pool, which gives
the same wall-clock win for I/O-bound calls while keeping the LangGraph nodes
synchronous and easy to reason about. See docs/decisions.md.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
)

logger = logging.getLogger(__name__)


# ---- typed errors ----
class HTTPLayerError(Exception):
    """Base class for all errors raised by this layer."""


class TransientHTTPError(HTTPLayerError):
    """Retryable: timeouts, 429, 5xx."""


class RateLimitedError(TransientHTTPError):
    pass


class ServerError(TransientHTTPError):
    pass


class RequestTimeoutError(TransientHTTPError):
    pass


class ClientRequestError(HTTPLayerError):
    """Non-retryable 4xx (other than 429)."""


class CircuitOpenError(HTTPLayerError):
    """The circuit breaker for this host is open; request short-circuited."""


class MalformedResponseError(HTTPLayerError):
    """Response body was not valid JSON."""


# ---- circuit breaker ----
@dataclass
class CircuitBreaker:
    """Opens after ``fail_max`` consecutive failures, half-opens after
    ``reset_timeout`` seconds to probe recovery."""

    fail_max: int = 5
    reset_timeout: float = 30.0
    _failures: int = 0
    _opened_at: float | None = None
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def allow(self) -> bool:
        with self._lock:
            if self._opened_at is None:
                return True
            # Allow a half-open probe once the cool-down has elapsed.
            return time.monotonic() - self._opened_at >= self.reset_timeout

    def record_success(self) -> None:
        with self._lock:
            self._failures = 0
            self._opened_at = None

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self.fail_max:
                self._opened_at = time.monotonic()

    @property
    def is_open(self) -> bool:
        return not self.allow()


# ---- per-host rate limiter (min interval between requests) ----
@dataclass
class RateLimiter:
    min_interval: float = 0.0
    _last: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def wait(self) -> None:
        if self.min_interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            delta = now - self._last
            if delta < self.min_interval:
                time.sleep(self.min_interval - delta)
            self._last = time.monotonic()


def _host_of(url: str) -> str:
    return urlsplit(url).netloc or url


class ResilientHTTP:
    """Sync HTTP client with retries, rate limiting and circuit breakers."""

    def __init__(
        self,
        *,
        connect_timeout: float = 5.0,
        read_timeout: float = 20.0,
        max_attempts: int = 3,
        default_min_interval: float = 0.0,
        breaker_fail_max: int = 5,
        breaker_reset: float = 30.0,
    ) -> None:
        self._client = httpx.Client(
            timeout=httpx.Timeout(read_timeout, connect=connect_timeout),
            limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
            follow_redirects=True,
        )
        self._max_attempts = max_attempts
        self._default_min_interval = default_min_interval
        self._breaker_fail_max = breaker_fail_max
        self._breaker_reset = breaker_reset
        self._breakers: dict[str, CircuitBreaker] = {}
        self._limiters: dict[str, RateLimiter] = {}
        self._host_intervals: dict[str, float] = {}
        self._lock = threading.Lock()

    def set_host_interval(self, host: str, min_interval: float) -> None:
        self._host_intervals[host] = min_interval

    def _breaker(self, host: str) -> CircuitBreaker:
        with self._lock:
            if host not in self._breakers:
                self._breakers[host] = CircuitBreaker(
                    fail_max=self._breaker_fail_max, reset_timeout=self._breaker_reset
                )
            return self._breakers[host]

    def _limiter(self, host: str) -> RateLimiter:
        with self._lock:
            if host not in self._limiters:
                interval = self._host_intervals.get(host, self._default_min_interval)
                self._limiters[host] = RateLimiter(min_interval=interval)
            return self._limiters[host]

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        """Perform a request with retries/breaker/rate-limit.

        Raises a typed :class:`HTTPLayerError` on failure: 4xx (except 429) are
        non-retryable (:class:`ClientRequestError`); 429/5xx/timeouts are retried
        then surfaced as :class:`TransientHTTPError`.
        """
        from utils.observability import TOOL_CALLS, TOOL_LATENCY, span

        # Optional SSRF guard for untrusted URLs (off by default; the built-in
        # clients target fixed public hosts). Enable with SSRF_GUARD=true.
        if os.getenv("SSRF_GUARD", "false").lower() in {"1", "true", "yes"}:
            from utils.security import assert_public_url

            assert_public_url(url)

        host = _host_of(url)
        breaker = self._breaker(host)
        if not breaker.allow():
            TOOL_CALLS.labels(host=host, outcome="circuit_open").inc()
            raise CircuitOpenError(f"circuit open for {host}")

        limiter = self._limiter(host)
        _t0 = time.monotonic()

        @retry(
            retry=retry_if_exception_type(TransientHTTPError),
            stop=stop_after_attempt(self._max_attempts),
            wait=wait_exponential_jitter(max=5.0),
            reraise=True,
        )
        def _do() -> httpx.Response:
            limiter.wait()
            try:
                resp = self._client.request(method, url, **kwargs)
            except httpx.TimeoutException as exc:
                raise RequestTimeoutError(f"timeout calling {host}: {exc}") from exc
            except httpx.HTTPError as exc:
                raise ServerError(f"network error calling {host}: {exc}") from exc

            if resp.status_code == 429:
                raise RateLimitedError(f"429 from {host}")
            if resp.status_code >= 500:
                raise ServerError(f"{resp.status_code} from {host}")
            return resp

        try:
            with span("tool.http", host=host, method=method):
                resp = _do()
        except Exception:
            breaker.record_failure()
            TOOL_CALLS.labels(host=host, outcome="error").inc()
            TOOL_LATENCY.labels(host=host).observe(time.monotonic() - _t0)
            raise

        TOOL_LATENCY.labels(host=host).observe(time.monotonic() - _t0)
        if 400 <= resp.status_code < 500:
            breaker.record_success()
            TOOL_CALLS.labels(host=host, outcome="client_error").inc()
            raise ClientRequestError(f"{resp.status_code} from {host}: {resp.text[:200]}")

        breaker.record_success()
        TOOL_CALLS.labels(host=host, outcome="ok").inc()
        return resp

    def get_json(self, url: str, **kwargs) -> dict:
        resp = self.request("GET", url, **kwargs)
        try:
            return resp.json()
        except ValueError as exc:  # includes json.JSONDecodeError
            raise MalformedResponseError(f"non-JSON body from {_host_of(url)}") from exc

    def close(self) -> None:
        self._client.close()


_http: ResilientHTTP | None = None
_http_lock = threading.Lock()


def get_http() -> ResilientHTTP:
    global _http
    with _http_lock:
        if _http is None:
            _http = ResilientHTTP()
            # Be polite to Wikimedia's public API (history of 429s in the baseline).
            _http.set_host_interval("en.wikipedia.org", 0.2)
    return _http
