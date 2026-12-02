"""Daily replay of a portfolio of Kraken perpetual futures, with Kraken's costs.

Signals are computed on the daily close and executed at the next open as taker
orders. Stops are filled at their level when the day's range reaches them, or
at the open when the price gaps through. Every fill pays the taker fee and the
slippage assumption; open positions pay or receive funding every day; a gap
beyond the liquidation level loses the position's whole margin.
"""

import math
from dataclasses import dataclass, field
from typing import Callable

from investment_bot.specialists import Opinion, Review, ReviewContext
from investment_bot.strategy import (
    beta,
    RiskRules,
    TrendParams,
    average_true_range,
    direction,
    position_size,
    volatility_scale,
)


@dataclass(frozen=True)
class Bar:
    day: str  # ISO date
    open: float
    high: float
    low: float
    close: float


@dataclass(frozen=True)
class MarketHistory:
    symbol: str
    bars: list[Bar]
    funding: dict[str, float]  # day -> funding rate for the whole day; positive means longs pay
    sources: dict[str, str]  # day -> where the price came from
    funding_sources: dict[str, str] = field(default_factory=dict)  # day -> where the funding came from
    open_interest: dict[str, float] = field(default_factory=dict)  # day -> open interest at the close


@dataclass(frozen=True)
class KrakenCosts:
    taker_fee: float = 0.0005  # 0.05%, lowest-volume tier for EEA derivatives clients
    slippage: float = 0.001  # 0.10% per fill, conservative assumption to check in story 2


@dataclass
class Trade:
    symbol: str
    side: int
    quantity: float
    entry_day: str
    entry_price: float
    entry_atr: float
    stop: float
    margin: float
    fees: float = 0.0
    slippage: float = 0.0
    funding: float = 0.0
    days_held: int = 0
    stop_history: list[float] = field(default_factory=list)
    exit_day: str | None = None
    exit_price: float | None = None
    exit_reason: str | None = None
    stop_at_exit: float | None = None
    pnl: float | None = None  # net of every cost
    opinions: list[Opinion] = field(default_factory=list)  # the specialists' opinions behind the size

    def unrealized(self, price: float) -> float:
        return self.side * self.quantity * (price - self.entry_price) - self.fees - self.slippage - self.funding


@dataclass
class SimulationResult:
    equity: list[tuple[str, float]]
    trades: list[Trade]

    @property
    def final_equity(self) -> float:
        return self.equity[-1][1]


Signal = Callable[[list[float], tuple[int, ...]], int]


def simulate(
    markets: dict[str, MarketHistory],
    params: TrendParams,
    rules: RiskRules,
    costs: KrakenCosts,
    initial_equity: float,
    signal: Signal = direction,
    review: Review | None = None,
) -> SimulationResult:
    days = sorted({b.day for m in markets.values() for b in m.bars})
    bars = {s: {b.day: b for b in m.bars} for s, m in markets.items()}
    history = {s: {"day": [], "high": [], "low": [], "close": [], "funding": [], "oi": []} for s in markets}
    open_trades: dict[str, Trade] = {}
    pending: dict[str, tuple] = {}
    closed: list[Trade] = []
    cash = initial_equity
    equity_curve = []
    equity = initial_equity

    def charge(trade: Trade, price: float) -> None:
        trade.fees += trade.quantity * price * costs.taker_fee
        trade.slippage += trade.quantity * price * costs.slippage

    def close(trade: Trade, day: str, price: float, reason: str) -> None:
        nonlocal cash
        trade.exit_day, trade.exit_price, trade.exit_reason, trade.stop_at_exit = day, price, reason, trade.stop
        if reason == "liquidation":
            trade.pnl = -trade.margin - trade.fees - trade.slippage - trade.funding
        else:
            charge(trade, price)
            trade.pnl = trade.unrealized(price)
        cash += trade.pnl
        closed.append(trade)
        del open_trades[trade.symbol]

    def returns_before(symbol: str, today: str) -> dict[str, float]:
        """Daily returns by day, closed before today (markets are processed one after another each day)."""
        h = history[symbol]
        days_, closes = h["day"], h["close"]
        end = len(days_) - (1 if days_ and days_[-1] == today else 0)
        start = max(1, end - rules.beta_window)
        return {days_[i]: closes[i] / closes[i - 1] - 1 for i in range(start, end)}

    def beta_to_btc(symbol: str, today: str) -> float:
        if symbol == rules.btc_symbol or rules.btc_symbol not in history:
            return 1.0
        own, btc = returns_before(symbol, today), returns_before(rules.btc_symbol, today)
        common = sorted(d for d in own if d in btc)
        return beta([own[d] for d in common], [btc[d] for d in common])

    def btc_room(symbol: str, side: int, price: float, today: str) -> float:
        """Largest quantity that keeps the portfolio's exposure to BTC within the limit."""
        def last_close_before(s: str) -> float:
            h = history[s]
            return h["close"][-2] if h["day"][-1] == today else h["close"][-1]

        net = sum(
            t.side * t.quantity * last_close_before(s) * beta_to_btc(s, today)
            for s, t in open_trades.items() if len(history[s]["close"]) > 1
        )
        per_unit = side * price * beta_to_btc(symbol, today)
        if per_unit == 0:
            return math.inf
        direction_ = 1 if per_unit > 0 else -1
        return max(0.0, (rules.btc_exposure_limit * equity - direction_ * net) / abs(per_unit))

    for day in days:
        for symbol in markets:
            bar = bars[symbol].get(day)
            if bar is None:
                continue
            order = pending.pop(symbol, None)
            trade = open_trades.get(symbol)

            if order and order[0] == "exit" and trade:
                close(trade, day, bar.open, order[1])
                trade = None
            if order and order[0] == "enter" and not trade and equity > 0:
                side, atr, opinions = order[1], order[2], order[3]
                multiplier = math.prod(o.multiplier for o in opinions)
                stop = bar.open - side * params.stop_atr * atr
                gross = sum(t.quantity * t.entry_price for t in open_trades.values())
                room = max(0.0, equity * rules.max_leverage - gross) / bar.open
                scale = volatility_scale([e for _, e in equity_curve], rules)
                qty = min(position_size(equity, bar.open, stop, rules) * scale * multiplier, room)
                if rules.btc_exposure_limit is not None:
                    qty = min(qty, btc_room(symbol, side, bar.open, day))
                if qty > 0:
                    trade = Trade(symbol, side, qty, day, bar.open, atr, stop, qty * bar.open / rules.max_leverage)
                    trade.opinions = opinions
                    trade.stop_history.append(stop)
                    charge(trade, bar.open)
                    open_trades[symbol] = trade

            if trade:
                liquidation = trade.entry_price * (1 - trade.side / rules.max_leverage)
                trigger = max(trade.stop, liquidation) if trade.side > 0 else min(trade.stop, liquidation)
                gapped = (bar.open <= trigger) if trade.side > 0 else (bar.open >= trigger)
                touched = (bar.low <= trigger) if trade.side > 0 else (bar.high >= trigger)
                liquidated_first = (liquidation >= trade.stop) if trade.side > 0 else (liquidation <= trade.stop)
                beyond_liquidation = (bar.open <= liquidation) if trade.side > 0 else (bar.open >= liquidation)
                if beyond_liquidation or (touched and liquidated_first):
                    close(trade, day, liquidation, "liquidation")
                    trade = None
                elif gapped:
                    close(trade, day, bar.open, "stop")
                    trade = None
                elif touched:
                    close(trade, day, trade.stop, "stop")
                    trade = None

            h = history[symbol]
            h["day"].append(day)
            h["high"].append(bar.high)
            h["low"].append(bar.low)
            h["close"].append(bar.close)
            h["funding"].append(markets[symbol].funding.get(day, 0.0))
            h["oi"].append(markets[symbol].open_interest.get(day))
            atr = average_true_range(h["high"], h["low"], h["close"], params.atr_period)
            wanted = signal(h["close"], params.horizons)

            if trade:
                trade.funding += trade.side * trade.quantity * bar.close * markets[symbol].funding.get(day, 0.0)
                trade.days_held += 1
                if atr:
                    trailed = bar.close - trade.side * params.trail_atr * atr
                    trade.stop = max(trade.stop, trailed) if trade.side > 0 else min(trade.stop, trailed)
                trade.stop_history.append(trade.stop)
                stalled = trade.days_held >= params.time_exit_days and trade.side * (bar.close - trade.entry_price) < trade.entry_atr
                if wanted != trade.side:
                    pending[symbol] = ("exit", "signal")
                elif stalled:
                    pending[symbol] = ("exit", "time")
            elif wanted != 0 and atr:
                opinions = []
                if review:
                    opinions = review(
                        ReviewContext(symbol, wanted, h["high"], h["low"], h["close"], h["funding"], day, h["oi"])
                    )
                if all(o.multiplier > 0 for o in opinions):
                    pending[symbol] = ("enter", wanted, atr, opinions)

        last_close = {s: history[s]["close"][-1] for s in markets if history[s]["close"]}
        equity = cash + sum(t.unrealized(last_close[s]) for s, t in open_trades.items())
        equity_curve.append((day, equity))

    for symbol, trade in list(open_trades.items()):
        close(trade, days[-1], history[symbol]["close"][-1], "end of history")
    if equity_curve:
        equity_curve[-1] = (days[-1], cash)
    return SimulationResult(equity_curve, closed)
