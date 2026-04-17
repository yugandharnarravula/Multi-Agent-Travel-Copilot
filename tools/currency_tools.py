from __future__ import annotations

import os
from typing import Any, List

from langchain.tools import tool

from utils.currency_client import CurrencyConverter


class CurrencyConverterTool:
    def __init__(self) -> None:
        self.api_key = os.getenv("EXCHANGE_RATE_API_KEY")
        if not self.api_key:
            raise ValueError("Missing required environment variable: EXCHANGE_RATE_API_KEY")
        self.currency_service = CurrencyConverter(self.api_key)
        self.currency_converter_tool_list = self._setup_tools()

    def _setup_tools(self) -> List[Any]:
        @tool
        def convert_currency(amount: float, from_currency: str, to_currency: str) -> float:
            """Convert an amount from one currency to another."""
            return float(self.currency_service.convert(amount, from_currency.upper(), to_currency.upper()))
        return [convert_currency]
