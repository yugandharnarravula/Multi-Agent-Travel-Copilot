"""Tests for the semantic-dedup fallback (CI runs without the HF model)."""

from __future__ import annotations

from utils import embeddings


def test_disabled_uses_exact_dedupe(monkeypatch) -> None:
    monkeypatch.delenv("SEMANTIC_DEDUPE", raising=False)
    names = ["Louvre", "louvre", "Eiffel Tower", "The Louvre Museum"]
    kept = embeddings.dedupe(names)
    # Exact (case-insensitive) dedup drops "louvre"; keeps the distinct strings.
    assert kept == ["Louvre", "Eiffel Tower", "The Louvre Museum"]


def test_exact_dedupe_indices() -> None:
    assert embeddings._exact_dedupe(["A", "a", "B"]) == [0, 2]


def test_single_item_is_passthrough() -> None:
    assert embeddings.dedupe(["Only One"]) == ["Only One"]


def test_empty() -> None:
    assert embeddings.dedupe([]) == []
