"""Unit tests for the deterministic budget math."""

from __future__ import annotations

import pytest

from utils.budget_calculator import Calculator


def test_multiply() -> None:
    assert Calculator.multiply(100.0, 3) == 300.0


def test_multiply_rejects_negative() -> None:
    with pytest.raises(ValueError):
        Calculator.multiply(-1.0, 3)


def test_total_from_list() -> None:
    assert Calculator.calculate_total_from_list([10.0, 20.5, 4.5]) == 35.0


def test_total_from_list_rejects_negative() -> None:
    with pytest.raises(ValueError):
        Calculator.calculate_total_from_list([10.0, -1.0])


def test_daily_budget() -> None:
    assert Calculator.calculate_daily_budget(300.0, 3) == 100.0


def test_daily_budget_rejects_zero_days() -> None:
    with pytest.raises(ValueError):
        Calculator.calculate_daily_budget(300.0, 0)


def test_daily_budget_rejects_negative_total() -> None:
    with pytest.raises(ValueError):
        Calculator.calculate_daily_budget(-1.0, 3)
