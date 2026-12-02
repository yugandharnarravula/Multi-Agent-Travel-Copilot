"""Property-style tests for the budget/currency math (seeded randomization)."""

from __future__ import annotations

import random

import pytest

from utils.budget_calculator import Calculator


def test_total_equals_sum_property() -> None:
    rng = random.Random(7)
    for _ in range(500):
        values = [round(rng.uniform(0, 1000), 2) for _ in range(rng.randint(0, 10))]
        assert Calculator.calculate_total_from_list(values) == pytest.approx(sum(values))


def test_daily_times_days_recovers_total_property() -> None:
    rng = random.Random(11)
    for _ in range(500):
        total = round(rng.uniform(0, 100000), 2)
        days = rng.randint(1, 60)
        daily = Calculator.calculate_daily_budget(total, days)
        assert daily * days == pytest.approx(total)


def test_multiply_matches_product_property() -> None:
    rng = random.Random(13)
    for _ in range(500):
        a = round(rng.uniform(0, 5000), 2)
        b = rng.randint(0, 365)
        assert Calculator.multiply(a, b) == pytest.approx(a * b)


def test_negative_inputs_always_rejected() -> None:
    rng = random.Random(17)
    for _ in range(200):
        neg = -round(rng.uniform(0.01, 1000), 2)
        with pytest.raises(ValueError):
            Calculator.multiply(neg, 2)
        with pytest.raises(ValueError):
            Calculator.calculate_total_from_list([1.0, neg])
        with pytest.raises(ValueError):
            Calculator.calculate_daily_budget(neg, 3)
