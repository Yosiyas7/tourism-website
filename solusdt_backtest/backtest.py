"""
Event-driven backtester: long-only EMA crossover, fixed-fractional sizing,
hard stop-loss, taker fees and slippage on every fill.

THE TWO THINGS THAT MAKE OR BREAK A BACKTEST
--------------------------------------------
1. N+1 EXECUTION (no look-ahead).
   The loop below is indexed by the bar we are *executing in*, `i`. The only
   signal it is allowed to read is `target_position[i - 1]` — the decision made
   at the close of the PREVIOUS bar. The fill price is `open[i]`, a price that
   did not exist when the decision was made. At no point does bar i's close (or
   anything later) influence an action taken at bar i. Search this file for
   "N+1" to see the three places this matters.

2. COSTS ON EVERY SIDE.
   Both are applied in `_fill_price` / `_fee`, which every entry and every exit
   goes through — signal exits, stop-loss exits, and the forced close at the end
   of the sample:
     * slippage: you buy `slippage` ABOVE the quoted open, sell `slippage` BELOW
       it. Always adverse.
     * taker fee: `taker_fee` of the traded notional, charged on entry AND exit
       (so a round trip costs 2 x fee + 2 x slippage before the market moves at
       all — roughly 0.30% with the defaults).

POSITION SIZING
---------------
Fixed-fractional: risk `risk_per_trade` (1%) of *current* equity per trade. With
a stop `stop_loss_pct` (5%) below the entry fill, the distance to the stop is
`entry_fill * stop_loss_pct` per unit, so

    qty = (equity * risk_per_trade) / (entry_fill * stop_loss_pct)

which puts ~20% of equity of notional on the book and loses ~1% of equity if the
stop is hit (a little more once exit costs are counted). Notional is capped at
`max_position_pct` of equity so the book can never lever up.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import pandas as pd


@dataclass
class Trade:
    """One completed round trip, net of all costs."""
    entry_time: pd.Timestamp
    exit_time: pd.Timestamp
    entry_price: float      # fill price, slippage included
    exit_price: float       # fill price, slippage included
    qty: float
    stop_price: float
    exit_reason: str        # "signal" | "stop" | "end_of_data"
    gross_pnl: float        # (exit - entry) * qty, before fees
    fees: float             # entry fee + exit fee
    net_pnl: float          # gross_pnl - fees  (slippage already in the prices)
    return_pct: float       # net pnl as % of the equity at entry
    bars_held: int


class BacktestResult:
    """Everything one run produced."""

    def __init__(self, label, equity_curve, trades, config, price_frame):
        self.label = label
        self.equity_curve = equity_curve          # pd.Series indexed by timestamp
        self.trades = trades                      # list[Trade]
        self.config = config
        self.price_frame = price_frame            # the bars this run saw

    @property
    def trades_frame(self) -> pd.DataFrame:
        if not self.trades:
            return pd.DataFrame(columns=[f.name for f in Trade.__dataclass_fields__.values()])
        return pd.DataFrame([asdict(t) for t in self.trades])


# ---------------------------------------------------------------------------
# Cost model - the single place fees and slippage are applied
# ---------------------------------------------------------------------------
def _fill_price(quoted: float, side: str, config: dict) -> float:
    """Apply slippage to a quoted price. Always adverse to us."""
    slip = config["slippage"]
    return quoted * (1.0 + slip) if side == "buy" else quoted * (1.0 - slip)


def _fee(notional: float, config: dict) -> float:
    """Taker fee on the traded notional. Charged on entry AND on exit."""
    return abs(notional) * config["taker_fee"]


# ---------------------------------------------------------------------------
# The backtest loop
# ---------------------------------------------------------------------------
def run_backtest(df: pd.DataFrame, config: dict, label: str = "run") -> BacktestResult:
    """Run the strategy over `df` (which must already carry `target_position`).

    `df` is expected to be a contiguous slice of the signal frame with a reset
    index. Equity starts fresh at `starting_equity` for each slice so train and
    test are directly comparable.
    """
    required = {"timestamp", "open", "high", "low", "close", "target_position"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")

    cash = float(config["starting_equity"])
    qty = 0.0                 # units of SOL held (0 = flat; long-only, never < 0)
    entry_price = 0.0         # fill price of the open position
    entry_time = None
    entry_index = 0
    entry_equity = cash       # equity at the moment of entry (for return_pct)
    stop_price = 0.0

    trades: list[Trade] = []
    equity_points: list[float] = []

    timestamps = df["timestamp"].to_numpy()
    opens = df["open"].to_numpy(dtype=float)
    lows = df["low"].to_numpy(dtype=float)
    closes = df["close"].to_numpy(dtype=float)
    targets = df["target_position"].to_numpy(dtype=int)
    n = len(df)

    # Bar 0 can never be traded: its signal would have to come from bar -1.
    equity_points.append(cash)

    for i in range(1, n):
        # ---- N+1 EXECUTION (1/3): read the signal from the PREVIOUS bar's close.
        desired = targets[i - 1]
        bar_open = opens[i]

        # ---- N+1 EXECUTION (2/3): act at THIS bar's open, a price unknown when
        #      the decision was made.
        if qty == 0.0 and desired == 1:
            equity_now = cash
            fill = _fill_price(bar_open, "buy", config)            # slippage in
            stop = fill * (1.0 - config["stop_loss_pct"])
            risk_cash = equity_now * config["risk_per_trade"]      # 1% of equity
            size = risk_cash / (fill - stop)                       # units to risk exactly that
            # No leverage, and never spend cash we do not have (fee included).
            size = min(size,
                       equity_now * config["max_position_pct"] / fill,
                       cash / (fill * (1.0 + config["taker_fee"])))
            if size > 0:
                notional = size * fill
                cash -= notional + _fee(notional, config)          # entry fee out
                qty, entry_price, stop_price = size, fill, stop
                entry_time, entry_index, entry_equity = timestamps[i], i, equity_now

        elif qty > 0.0 and desired == 0:
            fill = _fill_price(bar_open, "sell", config)           # slippage out
            cash = _close_position(cash, qty, fill, config)
            trades.append(_make_trade(entry_time, timestamps[i], entry_price, fill,
                                      qty, stop_price, "signal", entry_equity,
                                      i - entry_index, config))
            qty = 0.0

        # ---- Intrabar stop-loss. Checked against this bar's LOW, which is
        #      legitimate: the stop order is already resting on the exchange
        #      before the bar starts, so the bar's own range may fill it. This is
        #      not look-ahead - we are not choosing to act on the low, the
        #      pre-placed order is.
        if qty > 0.0 and lows[i] <= stop_price:
            fill = _fill_price(stop_price, "sell", config)         # slippage on the stop fill
            cash = _close_position(cash, qty, fill, config)
            trades.append(_make_trade(entry_time, timestamps[i], entry_price, fill,
                                      qty, stop_price, "stop", entry_equity,
                                      i - entry_index, config))
            qty = 0.0

        # ---- N+1 EXECUTION (3/3): mark to market on this bar's close AFTER all
        #      actions. The close is used for reporting only, never for a decision
        #      taken on this bar.
        equity_points.append(cash + qty * closes[i])

    # Force-close anything still open at the last close, with full costs, so the
    # reported return is realised rather than paper.
    if qty > 0.0:
        fill = _fill_price(closes[-1], "sell", config)
        cash = _close_position(cash, qty, fill, config)
        trades.append(_make_trade(entry_time, timestamps[-1], entry_price, fill,
                                  qty, stop_price, "end_of_data", entry_equity,
                                  (n - 1) - entry_index, config))
        qty = 0.0
        equity_points[-1] = cash

    equity_curve = pd.Series(equity_points, index=pd.DatetimeIndex(timestamps), name="equity")
    return BacktestResult(label, equity_curve, trades, config, df)


def _close_position(cash: float, qty: float, fill: float, config: dict) -> float:
    """Sell `qty` at `fill`, paying the exit taker fee."""
    proceeds = qty * fill
    return cash + proceeds - _fee(proceeds, config)


def _make_trade(entry_time, exit_time, entry_price, exit_price, qty, stop_price,
                reason, entry_equity, bars_held, config) -> Trade:
    gross = (exit_price - entry_price) * qty
    fees = _fee(entry_price * qty, config) + _fee(exit_price * qty, config)
    net = gross - fees
    return Trade(
        entry_time=pd.Timestamp(entry_time),
        exit_time=pd.Timestamp(exit_time),
        entry_price=entry_price,
        exit_price=exit_price,
        qty=qty,
        stop_price=stop_price,
        exit_reason=reason,
        gross_pnl=gross,
        fees=fees,
        net_pnl=net,
        return_pct=100.0 * net / entry_equity if entry_equity else 0.0,
        bars_held=bars_held,
    )


# ---------------------------------------------------------------------------
# Benchmark
# ---------------------------------------------------------------------------
def buy_and_hold_curve(df: pd.DataFrame, config: dict) -> pd.Series:
    """Buy at the first executable open, hold to the last close.

    Uses the same N+1 convention (entry at bar 1's open) and the same costs, so
    the comparison against the strategy is apples to apples.
    """
    start_equity = float(config["starting_equity"])
    entry = _fill_price(float(df["open"].iloc[1]), "buy", config)
    qty = start_equity / (entry * (1.0 + config["taker_fee"]))
    cash = start_equity - qty * entry - _fee(qty * entry, config)

    values = [start_equity] + [cash + qty * c for c in df["close"].to_numpy(dtype=float)[1:]]
    # Exit costs on the final mark, so the benchmark is realised too.
    final_fill = _fill_price(float(df["close"].iloc[-1]), "sell", config)
    values[-1] = cash + qty * final_fill - _fee(qty * final_fill, config)

    return pd.Series(values, index=pd.DatetimeIndex(df["timestamp"]), name="buy_hold")
