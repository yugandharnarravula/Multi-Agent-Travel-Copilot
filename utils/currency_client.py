from __future__ import annotations

from typing import Any, Dict

import requests


class CurrencyConverter:
    def __init__(self, api_key: str, timeout: int = 10) -> None:
        if not api_key:
            raise ValueError("Currency API key is required.")
        self.base_url = f"https://v6.exchangerate-api.com/v6/{api_key}"
        self.timeout = timeout

    def _fetch_rates(self, base_currency: str) -> Dict[str, Any]:
        url = f"{self.base_url}/latest/{base_currency.upper()}"
        try:
            response = requests.get(url, timeout=self.timeout)
            response.raise_for_status()
            data = response.json()
            if data.get("result") != "success":
                raise ValueError("Currency API returned an error.")
            return data
        except requests.RequestException as exc:
            raise ValueError("Currency API request failed.") from exc

    def convert(self, amount: float, from_currency: str, to_currency: str) -> float:
        if amount < 0:
            raise ValueError("Amount must be non-negative.")
        data = self._fetch_rates(from_currency.upper())
        rates = data.get("conversion_rates", {})
        target = to_currency.upper()
        if target not in rates:
            raise ValueError(f"{target} not found in conversion rates.")
        return float(amount * rates[target])
