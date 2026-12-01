"""Tests for the on-disk TTL cache."""

from __future__ import annotations

import importlib


def _fresh_cache(tmp_path, monkeypatch):
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("CACHE_ENABLED", "true")
    monkeypatch.setenv("CACHE_TTL_SECONDS", "86400")
    import utils.cache as cache_mod

    return importlib.reload(cache_mod)


def test_put_get_roundtrip(tmp_path, monkeypatch) -> None:
    cache = _fresh_cache(tmp_path, monkeypatch)
    assert cache.get("ns", {"a": 1}) is None
    cache.put("ns", {"a": 1}, {"value": 42})
    assert cache.get("ns", {"a": 1}) == {"value": 42}


def test_ttl_expiry(tmp_path, monkeypatch) -> None:
    cache = _fresh_cache(tmp_path, monkeypatch)
    cache.put("ns", {"a": 1}, "x")
    assert cache.get("ns", {"a": 1}, ttl=0) is None  # already older than 0s


def test_disabled_cache_is_noop(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("CACHE_ENABLED", "false")
    import utils.cache as cache_mod

    cache = importlib.reload(cache_mod)
    cache.put("ns", {"a": 1}, "x")
    assert cache.get("ns", {"a": 1}) is None
