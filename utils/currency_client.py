"""ExchangeRate-API currency converter (resilient HTTP + cache)."""

from __future__ import annotations

from typing import Any

from utils import cache
from utils.http import HTTPLayerError, get_http


class CurrencyError(ValueError):
    """Raised when a currency conversion cannot be completed."""


class CurrencyConverter:
    def __init__(self, api_key: str, timeout: int = 10) -> None:
        if not api_key:
            raise ValueError("Currency API key is required.")
        self.base_url = f"https://v6.exchangerate-api.com/v6/{api_key}"

    def _fetch_rates(self, base_currency: str) -> dict[str, Any]:
        base = base_currency.upper()
        cached = cache.get("exchangerate", {"base": base})
        if cached is not None:
            return cached

        url = f"{self.base_url}/latest/{base}"
        try:
            data = get_http().get_json(url)
        except HTTPLayerError as exc:
            raise CurrencyError(f"Currency API request failed: {exc}") from exc

        if data.get("result") != "success":
            raise CurrencyError("Currency API returned an error.")
        cache.put("exchangerate", {"base": base}, data)
        return data

    def convert(self, amount: float, from_currency: str, to_currency: str) -> float:
        if amount < 0:
            raise ValueError("Amount must be non-negative.")
        data = self._fetch_rates(from_currency.upper())
        rates = data.get("conversion_rates", {})
        target = to_currency.upper()
        if target not in rates:
            raise CurrencyError(f"{target} not found in conversion rates.")
        return float(amount * rates[target])
