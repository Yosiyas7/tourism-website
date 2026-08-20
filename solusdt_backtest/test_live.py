"""
Offline tests for the live engine.

No network, no exchange, no money: a StubBroker replays a scripted price path
and records every call, so the decision logic can be verified end to end. Run:

    python test_live.py

What is covered - each of these is a way real bots lose money:
  1. Entry only after a long signal on a CLOSED candle, with a resting stop.
  2. Idempotency: the same candle is never acted on twice.
  3. Restart safety: a fresh process reading the state file does not double-buy.
  4. Exit cancels the resting stop BEFORE selling.
  5. A stop that filled while the bot was down is detected by reconciliation.
  6. An unexpected balance is adopted, not bought on top of.
  7. The HALT file stops all trading.
  8. Orders below the exchange minimum are skipped, not sent.
"""

from __future__ import annotations

import os
import shutil
import tempfile

import numpy as np
import pandas as pd

from broker import BaseBroker, Fill
from config import CONFIG, LIVE_CONFIG
from live import LiveTrader


# ---------------------------------------------------------------------------
# Stub exchange
# ---------------------------------------------------------------------------
class FakeCcxt:
    """The two ccxt helpers the broker layer actually needs."""

    def parse_timeframe(self, timeframe):
        return {"1h": 3600, "1m": 60}[timeframe]

    def amount_to_precision(self, symbol, amount):
        return f"{float(amount):.4f}"          # 4 dp, like many SOL/USDT markets

    def price_to_precision(self, symbol, price):
        return f"{float(price):.4f}"


class StubBroker(BaseBroker):
    """Replays a fixed candle series and simulates a wallet in memory."""

    def __init__(self, candles: pd.DataFrame, live_cfg, strategy_cfg,
                 base=0.0, quote=10_000.0, min_amount=0.01, min_cost=5.0):
        super().__init__(live_cfg, strategy_cfg)
        self.exchange = FakeCcxt()
        self.market = {"limits": {"amount": {"min": min_amount}, "cost": {"min": min_cost}},
                       "precision": {"amount": 4}}
        self._candles = candles
        self.cursor = len(candles)
        self.base_balance = base
        self.quote_balance = quote
        self.calls = []                        # ordered log of every broker call
        self.open_stops = {}
        self._next = 0

    # -- interface ---------------------------------------------------------
    def connect(self):
        return self

    def closed_candles(self, limit=None):
        return self._candles.iloc[: self.cursor].reset_index(drop=True)

    def now(self):
        """Controlled clock: one minute after the newest candle we are serving,
        so the engine's staleness guard sees fresh data at every cursor."""
        return pd.Timestamp(self._candles["timestamp"].iloc[self.cursor - 1]) + pd.Timedelta(minutes=1)

    def balances(self):
        return self.base_balance, self.quote_balance

    def market_buy(self, amount, reference_price):
        price = reference_price * (1 + self.scfg["slippage"])
        cost = amount * price
        fee = cost * self.scfg["taker_fee"]
        self.quote_balance -= cost + fee
        self.base_balance += amount
        self.calls.append(("buy", round(amount, 6), round(price, 4)))
        return Fill("buy", amount, price, cost, fee, self._id("buy"), True)

    def market_sell(self, amount, reference_price):
        price = reference_price * (1 - self.scfg["slippage"])
        cost = amount * price
        fee = cost * self.scfg["taker_fee"]
        self.base_balance -= amount
        self.quote_balance += cost - fee
        self.calls.append(("sell", round(amount, 6), round(price, 4)))
        return Fill("sell", amount, price, cost, fee, self._id("sell"), True)

    def place_stop(self, amount, trigger_price):
        order_id = self._id("stop")
        self.open_stops[order_id] = (amount, trigger_price)
        self.calls.append(("place_stop", round(amount, 6), round(trigger_price, 4)))
        return order_id

    def cancel_order(self, order_id):
        self.open_stops.pop(order_id, None)
        self.calls.append(("cancel", order_id, None))

    def order_is_open(self, order_id):
        return order_id in self.open_stops

    def _id(self, prefix):
        self._next += 1
        return f"{prefix}-{self._next}"


# ---------------------------------------------------------------------------
# Scripted market
# ---------------------------------------------------------------------------
def make_candles() -> pd.DataFrame:
    """A downtrend, then a clean uptrend, then a collapse.

    Long enough to warm EMA50, and shaped so the crossover fires in a place we
    can point at.
    """
    down = np.linspace(40.0, 22.0, 140)     # EMA20 below EMA50
    up = np.linspace(22.0, 60.0, 120)       # crosses up partway through
    collapse = np.linspace(60.0, 34.0, 90)  # crosses back down
    close = np.concatenate([down, up, collapse])

    n = len(close)
    end = pd.Timestamp.now(tz="UTC").floor("h")
    timestamps = pd.date_range(end=end, periods=n, freq="h", tz="UTC")
    open_ = np.concatenate([[close[0]], close[:-1]])

    return pd.DataFrame({
        "timestamp": timestamps,
        "open": open_,
        "high": np.maximum(open_, close) * 1.002,
        "low": np.minimum(open_, close) * 0.998,
        "close": close,
        "volume": np.full(n, 1000.0),
    })


def first_index_where_signal(candles, target, start=60):
    """First bar index whose signal equals `target` - so tests aim at real crossings."""
    from strategy import add_signals
    signals = add_signals(candles, CONFIG)
    for i in range(start, len(candles)):
        if int(signals["target_position"].iloc[i]) == target:
            return i
    raise AssertionError(f"no bar with signal {target}")


# ---------------------------------------------------------------------------
# Harness
# ---------------------------------------------------------------------------
RESULTS = []


def check(name, condition, detail=""):
    RESULTS.append((name, bool(condition), detail))
    print(f"  [{'PASS' if condition else 'FAIL'}] {name}" + (f"  — {detail}" if detail else ""))


def make_trader(candles, cursor, tmpdir, **broker_kwargs):
    live_cfg = dict(LIVE_CONFIG)
    live_cfg["state_path"] = os.path.join(tmpdir, "state.json")
    live_cfg["log_path"] = os.path.join(tmpdir, "log.jsonl")
    live_cfg["halt_file"] = os.path.join(tmpdir, "HALT")
    live_cfg["max_order_notional"] = broker_kwargs.pop("max_notional", 100_000.0)

    broker = StubBroker(candles, live_cfg, CONFIG, **broker_kwargs)
    broker.cursor = cursor
    return LiveTrader(broker, live_cfg, CONFIG), broker, live_cfg


def main():
    candles = make_candles()
    long_bar = first_index_where_signal(candles, 1)
    flat_bar = first_index_where_signal(candles, 0, start=long_bar + 5)
    print(f"\nScripted market: {len(candles)} bars; long signal from bar {long_bar}, "
          f"flat again from bar {flat_bar}\n")

    tmp = tempfile.mkdtemp(prefix="livetest-")
    try:
        # -- 1. no entry before the signal ---------------------------------
        trader, broker, _ = make_trader(candles, long_bar - 5, tmp + "/a")
        outcome = trader.tick()
        check("No trade while the signal is flat", outcome == "hold" and not broker.calls,
              f"outcome={outcome}, calls={broker.calls}")

        # -- 2. entry on the long signal, with a resting stop ---------------
        trader, broker, cfg_b = make_trader(candles, long_bar + 1, tmp + "/b")
        outcome = trader.tick()
        kinds = [c[0] for c in broker.calls]
        entry_price = trader.state.entry_price
        expected_stop = entry_price * (1 - CONFIG["stop_loss_pct"])
        check("Enters long on the crossover", outcome == "entered" and "buy" in kinds,
              f"calls={kinds}")
        check("Places a resting stop right after entry", "place_stop" in kinds
              and abs(broker.open_stops[trader.state.stop_order_id][1] - expected_stop) < 1e-6,
              f"stop trigger={expected_stop:.4f} (5% below fill {entry_price:.4f})")

        # Sizing must match the backtest: 1% risk / 5% stop = 20% of equity.
        notional = trader.state.qty * entry_price
        check("Sizes to 1% risk against the 5% stop", abs(notional / 10_000 - 0.20) < 0.01,
              f"notional={notional:.2f} = {100 * notional / 10_000:.1f}% of equity")

        # -- 3. idempotency on the same candle ------------------------------
        before = len(broker.calls)
        outcome = trader.tick()
        check("Never acts twice on the same candle",
              outcome == "already_processed" and len(broker.calls) == before,
              f"outcome={outcome}")

        # -- 4. restart safety ----------------------------------------------
        trader2 = LiveTrader(broker, cfg_b, CONFIG)   # fresh engine, same state file
        outcome = trader2.tick()
        buys = [c for c in broker.calls if c[0] == "buy"]
        check("A restart does not double-buy", len(buys) == 1,
              f"buy calls={len(buys)}, outcome={outcome}")

        # -- 5. exit cancels the stop BEFORE selling -------------------------
        broker.cursor = flat_bar + 1
        outcome = trader2.tick()
        kinds = [c[0] for c in broker.calls]
        cancel_at = kinds.index("cancel") if "cancel" in kinds else -1
        sell_at = kinds.index("sell") if "sell" in kinds else -1
        check("Exits on the down-cross", outcome == "exited" and sell_at >= 0, f"calls={kinds}")
        check("Cancels the resting stop before selling",
              cancel_at >= 0 and sell_at >= 0 and cancel_at < sell_at,
              f"cancel at {cancel_at}, sell at {sell_at}")
        check("Position state cleared after exit",
              not trader2.state.in_position and trader2.state.stop_order_id is None)

        # -- 6. a stop that filled while the bot was down --------------------
        # The bot must notice the coins are gone and forget the stale position.
        # It then re-enters, because the trend signal is still long - which is
        # exactly what backtest.py does after a stop-out (see its loop: qty == 0
        # and desired == 1 on the next bar re-enters). Parity with the backtest
        # is the requirement here, so the test asserts parity, not "stays flat".
        trader3, broker3, _ = make_trader(candles, long_bar + 1, tmp + "/c")
        trader3.tick()                                  # opens a position
        stale_qty = trader3.state.qty
        broker3.base_balance = 0.0                      # exchange says: coins gone
        broker3.cursor = long_bar + 2
        trader3.tick()
        sells = [c for c in broker3.calls if c[0] == "sell"]
        check("Detects a stop filled while offline (no phantom sell)", not sells,
              "never tried to sell coins the exchange no longer holds")
        check("Re-sizes from post-stop equity, not the stale position",
              trader3.state.qty != stale_qty and trader3.state.qty > 0,
              f"stale qty={stale_qty:.4f}, new qty={trader3.state.qty:.4f}")

        # -- 7. an unexpected balance is adopted, not stacked on -------------
        trader4, broker4, _ = make_trader(candles, long_bar + 1, tmp + "/d", base=5.0)
        outcome = trader4.tick()
        buys = [c for c in broker4.calls if c[0] == "buy"]
        check("Adopts an unexpected balance instead of buying more",
              not buys and trader4.state.in_position,
              f"adopted qty={trader4.state.qty}, buys={len(buys)}")

        # -- 8. HALT file ----------------------------------------------------
        trader5, broker5, cfg_e = make_trader(candles, long_bar + 1, tmp + "/e")
        os.makedirs(tmp + "/e", exist_ok=True)
        open(cfg_e["halt_file"], "w").close()
        outcome = trader5.tick()
        check("HALT file stops all trading", outcome == "halted" and not broker5.calls,
              f"outcome={outcome}")

        # -- 9. below-minimum orders are skipped ------------------------------
        trader6, broker6, _ = make_trader(candles, long_bar + 1, tmp + "/f",
                                          quote=20.0, min_cost=50.0)
        outcome = trader6.tick()
        check("Skips orders below the exchange minimum",
              outcome == "skipped" and not broker6.calls, f"outcome={outcome}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    passed = sum(1 for _, ok, _ in RESULTS if ok)
    print(f"\n{passed}/{len(RESULTS)} checks passed\n")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
