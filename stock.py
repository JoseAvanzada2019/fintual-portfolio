"""Stock: a ticker plus a way to get its latest price.

The challenge says "assume each Stock has a current_price method". Instead of
hardcoding where prices come from, a Stock receives a *price provider*
(any callable ticker -> Decimal). This keeps Stock trivial, lets tests inject
fixed prices, and lets production plug in a real market-data source without
touching Portfolio.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable

PriceProvider = Callable[[str], Decimal]


@dataclass(frozen=True)
class Stock:
    ticker: str
    _price_provider: PriceProvider = field(repr=False, compare=False)

    def current_price(self) -> Decimal:
        """Last available price. Must be strictly positive."""
        price = Decimal(self._price_provider(self.ticker))
        if price <= 0:
            raise ValueError(f"{self.ticker}: invalid price {price}")
        return price


def static_prices(prices: dict[str, Decimal | str | int | float]) -> PriceProvider:
    """Price provider backed by a fixed dict (handy for tests and demos)."""
    table = {t: Decimal(str(p)) for t, p in prices.items()}

    def provider(ticker: str) -> Decimal:
        try:
            return table[ticker]
        except KeyError:
            raise LookupError(f"No price available for {ticker}") from None

    return provider
