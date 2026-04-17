from __future__ import annotations

from typing import Any, List

from langchain.tools import tool

from utils.budget_calculator import Calculator


class CalculatorTool:
    def __init__(self) -> None:
        self.calculator = Calculator()
        self.calculator_tool_list = self._setup_tools()

    def _setup_tools(self) -> List[Any]:
        @tool
        def estimate_total_hotel_cost(price_per_night: float, total_days: int) -> float:
            """Estimate total hotel cost based on nightly rate and number of days."""
            return float(self.calculator.multiply(price_per_night, total_days))

        @tool
        def calculate_total_expense(costs: List[float]) -> float:
            """Calculate the total expense from a list of individual costs."""
            return float(self.calculator.calculate_total_from_list(costs))

        @tool
        def calculate_daily_expense_budget(total_cost: float, days: int) -> float:
            """Calculate the average daily expense budget."""
            return float(self.calculator.calculate_daily_budget(total_cost, days))

        return [estimate_total_hotel_cost, calculate_total_expense, calculate_daily_expense_budget]
