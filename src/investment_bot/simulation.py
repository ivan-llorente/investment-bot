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
from investment_bot.triggers import IntradayBar
from investment_bot.strategy import (
    beta,
    RiskRules,
    TrendParams,
    average_true_range,
    direction,
    position_size,
    volatility_room,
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
    maker_fee: float = 0.0002  # 0.02% for an order that rests in the book first; no slippage then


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
    entry_time: str | None = None  # the candle it was entered on, when an entry trigger was used
    size_limited_by: str | None = None  # which risk rule set the size: risk per trade, leverage, volatility, BTC exposure

    def unrealized(self, price: float) -> float:
        return self.side * self.quantity * (price - self.entry_price) - self.fees - self.slippage - self.funding


@dataclass(frozen=True)
class Veto:
    """A setup the specialists did not let in, recorded on the day the veto starts."""
    day: str
    symbol: str
    side: int
    opinions: list[Opinion]


@dataclass
class SimulationResult:
    equity: list[tuple[str, float]]
    trades: list[Trade]
    vetoes: list["Veto"] = field(default_factory=list)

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
    intraday: dict[str, dict[str, list[IntradayBar]]] | None = None,
    structural_stop: bool = False,
    trade_from: str = "",
    entry_order: str = "market",
    limit_candles: int = 1,
    halt_from: str = "",
    halt_policy: str = "close",
) -> SimulationResult:
    """Replay the markets day by day.

    Without `intraday`, a trade enters at the next daily open once the daily signal wants it. With `intraday`
    (symbol -> day -> 4-hour bars with trigger flags), the daily signal only arms a setup, and the trade enters
    at the open of the 4-hour candle after the first trigger. `structural_stop` puts the initial stop behind
    the recent swing low (or high) instead of at k times the ATR, never closer than half an ATR.
    `trade_from` lets a live simulation use earlier history only to warm up: no position opens before that day.
    `halt_from` is the day a stop takes effect (story 5): from then on nothing opens, and with `halt_policy="close"`
    the open positions close at that day's open ("freeze" keeps them, with their stops, until they exit).
    `entry_order="limit"` enters a triggered trade with a limit order at the trigger candle's close, working for
    `limit_candles` candles: it pays the maker fee without slippage when the price trades through it, fills at once
    as a taker if the next candle already opens beyond it, and is cancelled if the price never reaches it.
    """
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

    def returns_before(symbol: str, today: str, window: int | None = None) -> dict[str, float]:
        """Daily returns by day, closed before today (markets are processed one after another each day)."""
        h = history[symbol]
        days_, closes = h["day"], h["close"]
        end = len(days_) - (1 if days_ and days_[-1] == today else 0)
        start = max(1, end - (window or rules.beta_window))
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

    def vol_room(symbol: str, side: int, price: float, today: str) -> float:
        """Room left by the portfolio's volatility target, forecast from the last days' returns."""
        held = [s_ for s_ in open_trades if s_ != symbol]
        series = {s_: returns_before(s_, today, rules.volatility_window) for s_ in held + [symbol]}
        common = sorted(set.intersection(*(set(r) for r in series.values())))
        if len(common) < 20:
            return math.inf
        aligned = {s_: [r[d] for d in common] for s_, r in series.items()}

        def price_before(s_: str) -> float:
            h = history[s_]
            return h["close"][-2] if h["day"] and h["day"][-1] == today else h["close"][-1]

        existing = {s_: open_trades[s_].side * open_trades[s_].quantity * price_before(s_) / equity for s_ in held}
        return volatility_room(existing, aligned, symbol, side * price / equity, rules)

    armed: dict[str, tuple] = {}  # symbol -> (side, atr, opinions): daily setup waiting for its trigger
    vetoes: list[Veto] = []
    vetoed: dict[str, int] = {}  # symbol -> side of the veto in force, so a veto is recorded once

    working: dict[str, dict] = {}  # symbol -> limit entry order waiting in the book

    def open_position(symbol, side, atr, opinions, price, day, time, swing, maker=False):
        if day < trade_from:  # the history before the start only warms up the indicators
            return None
        if halt_from and day >= halt_from:  # stopped: nothing new opens
            return None
        multiplier = math.prod(o.multiplier for o in opinions)
        stop = price - side * params.stop_atr * atr
        if structural_stop and swing is not None:
            stop = min(swing, price - 0.5 * atr) if side > 0 else max(swing, price + 0.5 * atr)
        gross = sum(t.quantity * t.entry_price for t in open_trades.values())
        room = max(0.0, equity * rules.max_leverage - gross) / price
        limits = {"risk per trade": position_size(equity, price, stop, rules) * multiplier,
                  "leverage cap": room, "volatility target": vol_room(symbol, side, price, day)}
        if rules.btc_exposure_limit is not None:
            limits["BTC exposure limit"] = btc_room(symbol, side, price, day)
        limited_by, qty = min(limits.items(), key=lambda kv: kv[1])
        if qty <= 0:
            return None
        trade = Trade(symbol, side, qty, day, price, atr, stop, qty * price / rules.max_leverage)
        trade.opinions = opinions
        trade.entry_time = time
        trade.size_limited_by = limited_by
        trade.stop_history.append(stop)
        if maker:
            trade.fees += qty * price * costs.maker_fee
        else:
            charge(trade, price)
        open_trades[symbol] = trade
        return trade

    def exit_on(trade, o, high, low, day) -> bool:
        """Liquidation or stop within a candle; True when the trade was closed."""
        liquidation = trade.entry_price * (1 - trade.side / rules.max_leverage)
        trigger = max(trade.stop, liquidation) if trade.side > 0 else min(trade.stop, liquidation)
        gapped = (o <= trigger) if trade.side > 0 else (o >= trigger)
        touched = (low <= trigger) if trade.side > 0 else (high >= trigger)
        liquidated_first = (liquidation >= trade.stop) if trade.side > 0 else (liquidation <= trade.stop)
        beyond_liquidation = (o <= liquidation) if trade.side > 0 else (o >= liquidation)
        if beyond_liquidation or (touched and liquidated_first):
            close(trade, day, liquidation, "liquidation")
        elif gapped:
            close(trade, day, o, "stop")
        elif touched:
            close(trade, day, trade.stop, "stop")
        else:
            return False
        return True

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
            if trade and halt_from and day >= halt_from and halt_policy == "close":
                close(trade, day, bar.open, "stopped")
                trade = None
            if order and order[0] == "enter" and not trade and equity > 0:
                # a trigger on the day's last candle fills at the next day's open, which is a candle open too
                time = f"{day}T00:00:00Z" if order[4] is not None else None
                trade = open_position(symbol, order[1], order[2], order[3], bar.open, day, time, order[4])

            entered_intraday = False
            if intraday is not None and symbol in intraday and symbol in armed and not trade and equity > 0:
                side, atr_armed, opinions_armed = armed[symbol]
                fire = None
                for ib in intraday[symbol].get(day, []):
                    c = ib.candle
                    order_ = working.get(symbol)
                    if trade is None and order_ is not None:
                        limit = order_["limit"]
                        crossed = c.open <= limit if side > 0 else c.open >= limit
                        reached = c.low < limit if side > 0 else c.high > limit
                        if crossed:
                            trade = open_position(symbol, side, atr_armed, opinions_armed, c.open, day, c.time, order_["swing"])
                        elif reached:
                            trade = open_position(symbol, side, atr_armed, opinions_armed, limit, day, c.time,
                                                  order_["swing"], maker=True)
                        if trade is not None or crossed or reached:
                            working.pop(symbol, None)
                            entered_intraday = trade is not None
                        else:
                            order_["candles_left"] -= 1
                            if order_["candles_left"] <= 0:
                                working.pop(symbol, None)
                    if trade is None and fire is not None:
                        trade = open_position(symbol, side, atr_armed, opinions_armed, c.open, day, c.time, fire)
                        entered_intraday = trade is not None
                        fire = None
                    if trade is not None:
                        if exit_on(trade, trade.entry_price if trade.entry_time == c.time and entered_intraday else c.open,
                                   c.high, c.low, day):
                            trade = None
                            break
                        continue
                    if (ib.long_trigger if side > 0 else ib.short_trigger) and symbol not in working:
                        swing = ib.swing_low if side > 0 else ib.swing_high
                        if entry_order == "limit":
                            working[symbol] = {"limit": c.close, "swing": swing, "candles_left": limit_candles}
                        else:
                            fire = swing
                if trade is None and fire is not None:
                    pending[symbol] = ("enter", side, atr_armed, opinions_armed, fire)

            if trade and not entered_intraday and exit_on(trade, bar.open, bar.high, bar.low, day):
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
                if not all(o.multiplier > 0 for o in opinions):
                    armed.pop(symbol, None)
                    if day >= trade_from and vetoed.get(symbol) != wanted:
                        vetoes.append(Veto(day, symbol, wanted, opinions))
                        vetoed[symbol] = wanted
                elif intraday is not None and symbol in intraday:
                    armed[symbol] = (wanted, atr, opinions)
                    vetoed.pop(symbol, None)
                else:
                    pending[symbol] = ("enter", wanted, atr, opinions, None)
                    vetoed.pop(symbol, None)
            if trade or wanted == 0:
                vetoed.pop(symbol, None)
            if trade or wanted == 0 or (symbol in armed and armed[symbol][0] != wanted):
                armed.pop(symbol, None)
                working.pop(symbol, None)

        last_close = {s: history[s]["close"][-1] for s in markets if history[s]["close"]}
        equity = cash + sum(t.unrealized(last_close[s]) for s, t in open_trades.items())
        equity_curve.append((day, equity))

    for symbol, trade in list(open_trades.items()):
        close(trade, days[-1], history[symbol]["close"][-1], "end of history")
    if equity_curve:
        equity_curve[-1] = (days[-1], cash)
    return SimulationResult(equity_curve, closed, vetoes)
