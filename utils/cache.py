"""Tiny on-disk TTL cache keyed by normalized arguments.

Used to memoize idempotent external lookups (geocoding, weather, wiki summaries)
so repeated requests in a session — and repeated benchmark/eval runs — don't
re-hit rate-limited APIs. Swap for Redis by setting ``REDIS_URL`` (see
docs/needs-from-owner.md); the on-disk implementation is the default fallback
and needs no services.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_CACHE_DIR = Path(os.getenv("CACHE_DIR", ".cache/http"))
_DEFAULT_TTL = float(os.getenv("CACHE_TTL_SECONDS", "86400"))  # 24h
_ENABLED = os.getenv("CACHE_ENABLED", "true").lower() not in {"0", "false", "no"}


def _key(namespace: str, payload: dict[str, Any]) -> str:
    normalized = json.dumps(payload, sort_keys=True, default=str)
    digest = hashlib.sha256(f"{namespace}:{normalized}".encode()).hexdigest()[:32]
    return digest


def _count(result: str) -> None:
    try:
        from utils.observability import CACHE_LOOKUPS

        CACHE_LOOKUPS.labels(result=result).inc()
    except Exception:  # metrics must never break a cache lookup
        pass


def get(namespace: str, payload: dict[str, Any], ttl: float = _DEFAULT_TTL) -> Any | None:
    if not _ENABLED:
        return None
    path = _CACHE_DIR / f"{_key(namespace, payload)}.json"
    if not path.is_file():
        _count("miss")
        return None
    try:
        raw = json.loads(path.read_text())
        if time.time() - raw["ts"] > ttl:
            _count("miss")
            return None
        _count("hit")
        return raw["value"]
    except (OSError, ValueError, KeyError):
        _count("miss")
        return None


def put(namespace: str, payload: dict[str, Any], value: Any) -> None:
    if not _ENABLED:
        return
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path = _CACHE_DIR / f"{_key(namespace, payload)}.json"
        path.write_text(json.dumps({"ts": time.time(), "value": value}))
    except (OSError, TypeError) as exc:
        logger.debug("cache write skipped for %s: %s", namespace, exc)
