"""Characterization tests for the structurer's hand-written cleanup.

Phase 1 moves BAD_PHRASES / GENERIC_EXACT / ACTIVITY_BANNED logic into a tested
``validators.py``. These tests pin the current filtering so the move is a pure
refactor.
"""

from __future__ import annotations

from agent.nodes.structurer import _clean_name, _clean_rows, _is_bad_name


def test_clean_name_strips_leading_article() -> None:
    assert _clean_name("The Louvre") == "Louvre"
    assert _clean_name("  a Montmartre  ") == "Montmartre"


def test_is_bad_name_rejects_generic_and_phrases() -> None:
    assert _is_bad_name("nyc") is True
    assert _is_bad_name("best restaurants") is True
    assert _is_bad_name("Paris, France") is True  # comma
    assert _is_bad_name("ab") is True  # too short
    assert _is_bad_name("Great museum!") is True  # punctuation


def test_is_bad_name_accepts_real_place() -> None:
    assert _is_bad_name("Eiffel Tower") is False
    assert _is_bad_name("Musee d'Orsay") is False


def test_clean_rows_activity_bans_sightseeing() -> None:
    rows = [
        {"name": "Eiffel Tower", "summary": "", "best_time": "evening"},
        {"name": "Moulin Rouge", "summary": "", "best_time": "evening"},
    ]
    out = _clean_rows(rows, "activity")
    names = {r["name"] for r in out}
    assert "Eiffel Tower" not in names  # 'tower' is banned for activities
    assert "Moulin Rouge" in names


def test_clean_rows_deduplicates() -> None:
    rows = [
        {"name": "Louvre", "summary": "a", "best_time": "morning"},
        {"name": "louvre", "summary": "b", "best_time": "morning"},
    ]
    out = _clean_rows(rows, "attraction")
    assert len(out) == 1


def test_clean_rows_normalizes_meal_field() -> None:
    rows = [{"name": "Cafe de Flore", "summary": "", "meal": "brunch"}]
    out = _clean_rows(rows, "restaurant")
    assert out[0]["meal"] == "any"  # invalid meal normalized
