"""Portfolio with a target allocation and a rebalance method.

Design decisions (more detail in README.md):

* Money and share math use Decimal, never float: 0.1 + 0.2 != 0.3 is not
  acceptable when the numbers are someone's savings.
* `rebalance()` is a pure function: it returns a plan (the orders) and does
  not touch the portfolio. Deciding and executing are separate steps, so a
  plan can be reviewed, logged or simulated before anything moves.
  `apply(plan)` executes it.
* Prices are read once per rebalance (a snapshot), so every calculation in a
  plan uses the same price for a given stock.
* Sells are listed before buys, because sells fund the buys.
* Stocks held but missing from the allocation have a target of 0 -> sell all.
* Stocks in the allocation but not held start at 0 shares -> buy.
* Weights may sum to less than 1; the remainder is intentionally kept as cash.
* Fractional shares by default (it is how a fund manages positions); with
  `fractional=False` targets are rounded down to whole shares, which can leave
  some cash uninvested.
* `min_trade_value` skips tiny trades whose cost/noise outweighs the benefit.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from enum import Enum
from typing import Mapping, Union

from stock import Stock

Number = Union[Decimal, int, str]

SHARE_PRECISION = Decimal("0.000001")  # fractional shares: 6 decimals
MONEY_PRECISION = Decimal("0.01")


def _dec(value: Number) -> Decimal:
    # str() first so a float like 0.1 becomes Decimal("0.1"), not 0.1000000000000000055...
    return value if isinstance(value, Decimal) else Decimal(str(value))


class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


@dataclass(frozen=True)
class Order:
    stock: Stock
    side: Side
    shares: Decimal
    price: Decimal

    @property
    def value(self) -> Decimal:
        return (self.shares * self.price).quantize(MONEY_PRECISION)

    def __str__(self) -> str:
        return f"{self.side.value:<4} {self.shares} {self.stock.ticker} @ {self.price} (= {self.value})"


@dataclass(frozen=True)
class RebalancePlan:
    orders: tuple[Order, ...]
    prices: Mapping[Stock, Decimal]
    total_value: Decimal

    @property
    def sells(self) -> list[Order]:
        return [o for o in self.orders if o.side is Side.SELL]

    @property
    def buys(self) -> list[Order]:
        return [o for o in self.orders if o.side is Side.BUY]

    def __str__(self) -> str:
        if not self.orders:
            return "Portfolio already balanced: nothing to do."
        return "\n".join(str(o) for o in self.orders)


@dataclass
class Portfolio:
    holdings: dict[Stock, Decimal]
    allocation: dict[Stock, Decimal]
    cash: Decimal = Decimal("0")

    def __post_init__(self) -> None:
        self.holdings = {s: _dec(q) for s, q in self.holdings.items()}
        self.allocation = {s: _dec(w) for s, w in self.allocation.items()}
        self.cash = _dec(self.cash)
        self._validate()

    # ---------------------------------------------------------------- checks
    def _validate(self) -> None:
        if not self.allocation:
            raise ValueError("Allocation cannot be empty")
        for stock, weight in self.allocation.items():
            if weight < 0:
                raise ValueError(f"{stock.ticker}: weight cannot be negative ({weight})")
        total_weight = sum(self.allocation.values(), Decimal("0"))
        if total_weight > 1:
            raise ValueError(f"Allocation weights add up to {total_weight}, more than 100%")
        for stock, shares in self.holdings.items():
            if shares < 0:
                raise ValueError(f"{stock.ticker}: short positions are not supported")
        if self.cash < 0:
            raise ValueError("Cash cannot be negative")

    # ------------------------------------------------------------- valuation
    def _price_snapshot(self) -> dict[Stock, Decimal]:
        universe = set(self.holdings) | set(self.allocation)
        return {stock: stock.current_price() for stock in universe}

    def total_value(self, prices: Mapping[Stock, Decimal] | None = None) -> Decimal:
        prices = prices or self._price_snapshot()
        invested = sum((q * prices[s] for s, q in self.holdings.items()), Decimal("0"))
        return self.cash + invested

    def current_weights(self) -> dict[Stock, Decimal]:
        prices = self._price_snapshot()
        total = self.total_value(prices)
        if total == 0:
            return {s: Decimal("0") for s in prices}
        return {s: self.holdings.get(s, Decimal("0")) * prices[s] / total for s in prices}

    # ------------------------------------------------------------- rebalance
    def rebalance(self, *, fractional: bool = True, min_trade_value: Number = 0) -> RebalancePlan:
        """Return the orders needed to move the portfolio to its allocation.

        Does not modify the portfolio; call `apply(plan)` to execute.
        """
        min_trade_value = _dec(min_trade_value)
        prices = self._price_snapshot()
        total = self.total_value(prices)
        step = SHARE_PRECISION if fractional else Decimal("1")

        sells: list[Order] = []
        buys: list[Order] = []
        # sorted for deterministic output (same input -> same plan)
        for stock in sorted(prices, key=lambda s: s.ticker):
            price = prices[stock]
            current = self.holdings.get(stock, Decimal("0"))
            target_value = total * self.allocation.get(stock, Decimal("0"))
            # Round DOWN: never target more than we can pay for.
            target = (target_value / price).quantize(step, rounding=ROUND_DOWN)
            # A stock leaving the allocation is sold completely, even its fractional dust.
            if stock not in self.allocation:
                target = Decimal("0")
            delta = target - current
            if delta == 0 or abs(delta) * price < min_trade_value:
                continue
            if delta < 0:
                sells.append(Order(stock, Side.SELL, -delta, price))
            else:
                buys.append(Order(stock, Side.BUY, delta, price))

        buys = self._fit_buys_to_cash(buys, sells, step)
        return RebalancePlan(tuple(sells + buys), prices, total)

    def _fit_buys_to_cash(self, buys: list[Order], sells: list[Order], step: Decimal) -> list[Order]:
        """Guarantee the plan never spends more cash than it has.

        With no skipped trades, rounding down already guarantees this. But when
        `min_trade_value` skips a small *sell*, its proceeds are missing, so the
        buys could overshoot slightly. Trim them in that case.
        """
        available = self.cash + sum((o.shares * o.price for o in sells), Decimal("0"))
        fitted: list[Order] = []
        for order in buys:
            affordable = (available / order.price).quantize(step, rounding=ROUND_DOWN)
            shares = min(order.shares, affordable)
            if shares <= 0:
                continue
            fitted.append(Order(order.stock, Side.BUY, shares, order.price))
            available -= shares * order.price
        return fitted

    # ----------------------------------------------------------------- apply
    def apply(self, plan: RebalancePlan) -> None:
        """Execute a plan at the prices it was computed with."""
        for order in plan.orders:  # sells come first, funding the buys
            held = self.holdings.get(order.stock, Decimal("0"))
            amount = order.shares * order.price
            if order.side is Side.SELL:
                if order.shares > held:
                    raise ValueError(f"Cannot sell {order.shares} {order.stock.ticker}, only {held} held")
                self.holdings[order.stock] = held - order.shares
                self.cash += amount
            else:
                if amount > self.cash:
                    raise ValueError(f"Not enough cash to buy {order.shares} {order.stock.ticker}")
                self.holdings[order.stock] = held + order.shares
                self.cash -= amount
        self.holdings = {s: q for s, q in self.holdings.items() if q > 0}
