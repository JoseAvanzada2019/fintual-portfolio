"""Run with: python example.py"""

from portfolio import Portfolio
from stock import Stock, static_prices

prices = static_prices({"META": "612.40", "AAPL": "229.10", "TSLA": "345.00"})
meta, aapl, tsla = (Stock(t, prices) for t in ("META", "AAPL", "TSLA"))

portfolio = Portfolio(
    holdings={meta: 10, tsla: 4},          # TSLA is no longer in the strategy
    allocation={meta: "0.4", aapl: "0.6"},  # target: 40% META, 60% AAPL
    cash=500,
)

plan = portfolio.rebalance(min_trade_value=10)
print(f"Total value: {plan.total_value:.2f}\n")
print(plan)

portfolio.apply(plan)
print("\nWeights after rebalance:")
for stock, weight in portfolio.current_weights().items():
    print(f"  {stock.ticker}: {weight:.2%}")
print(f"  cash left: {portfolio.cash:.2f}")
