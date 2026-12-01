from __future__ import annotations

from collections.abc import Iterable


class Calculator:
    @staticmethod
    def multiply(a: float, b: float) -> float:
        if a < 0 or b < 0:
            raise ValueError("Inputs for multiply must be non-negative.")
        return float(a * b)

    @staticmethod
    def calculate_total_from_list(values: Iterable[float]) -> float:
        values = list(values)
        if any(value < 0 for value in values):
            raise ValueError("All values must be non-negative.")
        return float(sum(values))

    @staticmethod
    def calculate_daily_budget(total: float, days: int) -> float:
        if total < 0:
            raise ValueError("Total must be non-negative.")
        if days <= 0:
            raise ValueError("Days must be greater than 0.")
        return float(total / days)
