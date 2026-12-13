from decimal import Decimal as D

import pytest

from portfolio import Portfolio, Side
from stock import Stock, static_prices

PRICES = static_prices({"META": 500, "AAPL": 200, "TSLA": 250, "NVDA": 100})
META, AAPL, TSLA, NVDA = (Stock(t, PRICES) for t in ("META", "AAPL", "TSLA", "NVDA"))


def by_ticker(plan):
    return {o.stock.ticker: (o.side, o.shares) for o in plan.orders}


def test_already_balanced_portfolio_has_no_orders():
    # 4 META = 2000, 15 AAPL = 3000 -> 40/60
    p = Portfolio({META: 4, AAPL: 15}, {META: "0.4", AAPL: "0.6"})
    assert p.rebalance().orders == ()


def test_sells_overweight_and_buys_underweight():
    # 10 META = 5000, 0 AAPL. Total 5000 -> 2000 META, 3000 AAPL
    p = Portfolio({META: 10}, {META: "0.4", AAPL: "0.6"})
    plan = p.rebalance()
    assert by_ticker(plan) == {"META": (Side.SELL, D(6)), "AAPL": (Side.BUY, D(15))}
    assert plan.orders[0].side is Side.SELL  # sells first: they fund the buys


def test_stock_not_in_allocation_is_sold_completely():
    p = Portfolio({META: 4, AAPL: 15, TSLA: D("2.5")}, {META: "0.4", AAPL: "0.6"})
    assert by_ticker(p.rebalance())["TSLA"] == (Side.SELL, D("2.5"))


def test_cash_only_portfolio_gets_invested():
    p = Portfolio({}, {META: "0.5", NVDA: "0.5"}, cash=1000)
    assert by_ticker(p.rebalance()) == {"META": (Side.BUY, D(1)), "NVDA": (Side.BUY, D(5))}


def test_fractional_shares_by_default():
    p = Portfolio({}, {META: 1}, cash=750)
    assert by_ticker(p.rebalance())["META"] == (Side.BUY, D("1.5"))


def test_whole_shares_rounds_down_and_never_overspends():
    p = Portfolio({}, {META: 1}, cash=750)
    plan = p.rebalance(fractional=False)
    assert by_ticker(plan)["META"] == (Side.BUY, D(1))
    p.apply(plan)
    assert p.cash == D(250)


def test_weights_below_one_keep_the_rest_in_cash():
    p = Portfolio({}, {NVDA: "0.8"}, cash=1000)
    p.apply(p.rebalance())
    assert p.holdings[NVDA] == D(8)
    assert p.cash == D(200)


def test_apply_reaches_target_weights():
    p = Portfolio({META: 3, TSLA: 7}, {META: "0.25", AAPL: "0.25", NVDA: "0.5"}, cash=123)
    total_before = p.total_value()
    p.apply(p.rebalance())
    assert p.total_value() == total_before  # rebalancing moves money, never creates or destroys it
    weights = p.current_weights()
    assert weights[META] == pytest.approx(D("0.25"), abs=D("0.0001"))
    assert weights[NVDA] == pytest.approx(D("0.5"), abs=D("0.0001"))
    assert TSLA not in p.holdings
    assert p.cash >= 0


def test_rebalance_does_not_modify_portfolio():
    p = Portfolio({META: 10}, {META: "0.4", AAPL: "0.6"})
    p.rebalance()
    assert p.holdings == {META: D(10)} and p.cash == 0


def test_min_trade_value_skips_tiny_trades_and_still_never_overspends():
    # Total 5000: META 2005 (sell 5 to reach 2000), AAPL 2980 (buy 20 to reach 3000), cash 15
    p = Portfolio({META: D("4.01"), AAPL: D("14.9")}, {META: "0.4", AAPL: "0.6"}, cash=15)
    assert p.rebalance(min_trade_value=25).orders == ()
    # min 10: the META sell is skipped, so its 5 of proceeds never arrive.
    # The AAPL buy (20) must be trimmed to the 15 of cash actually available.
    plan = p.rebalance(min_trade_value=10)
    assert by_ticker(plan) == {"AAPL": (Side.BUY, D("0.075"))}
    p.apply(plan)
    assert p.cash == 0


def test_float_inputs_are_handled_exactly():
    p = Portfolio({}, {META: 0.1, AAPL: 0.2, NVDA: 0.7}, cash=1000)
    assert sum(p.allocation.values()) == D(1)


@pytest.mark.parametrize(
    "allocation, message",
    [
        ({}, "empty"),
        ({META: "-0.1", AAPL: "1"}, "negative"),
        ({META: "0.7", AAPL: "0.6"}, "more than 100%"),
    ],
)
def test_invalid_allocation_is_rejected(allocation, message):
    with pytest.raises(ValueError, match=message):
        Portfolio({}, allocation)


def test_missing_price_fails_loudly():
    ghost = Stock("GHOST", PRICES)
    p = Portfolio({}, {ghost: 1}, cash=100)
    with pytest.raises(LookupError):
        p.rebalance()
