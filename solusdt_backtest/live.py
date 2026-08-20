"""
Live / paper trading engine for the EMA trend-following strategy.

    python live.py --check                 # connectivity + market info, no trading
    python live.py --once                  # one tick, paper mode (safe default)
    python live.py                         # loop forever, paper mode
    python live.py --live --once           # ONE REAL ORDER DECISION on real money
    python live.py --live                  # loop forever, real money

HOW THIS RELATES TO THE BACKTEST
--------------------------------
The signal comes from `strategy.add_signals` - the exact function the backtest
uses. There is no second copy of the strategy to drift out of sync.

The backtest's N+1 rule (decide at the close of bar N, fill at the open of bar
N+1) becomes, live: wait until a candle CLOSES, drop the still-forming candle,
compute the signal on the newest closed bar, and send a market order right then.
That order fills at the start of the next bar, which is exactly what the
backtest assumed.

WHAT THIS BOT WILL NOT DO
-------------------------
  * It will not send a real order without --live.
  * It will not trade if a file named HALT exists next to it.
  * It will not act twice on the same candle, even across restarts.
  * It will not trust its own memory of the position - it reconciles against
    the exchange balance every tick.
  * It will not size an order above `max_order_notional`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone

import pandas as pd

from broker import BrokerError, CcxtBroker, Fill, PaperBroker, retry
from config import CONFIG, LIVE_CONFIG
from strategy import add_signals


# ---------------------------------------------------------------------------
# Persistent state - survives restarts, crashes and redeploys
# ---------------------------------------------------------------------------
class State:
    """What the bot believes about itself, on disk.

    `last_candle` is the guard against double-acting: if the bot restarts twice
    inside one hour it must not buy twice.
    """

    FIELDS = ("last_candle", "in_position", "entry_price", "entry_time",
              "qty", "stop_price", "stop_order_id")

    def __init__(self, path: str):
        self.path = path
        self.last_candle = None
        self.in_position = False
        self.entry_price = 0.0
        self.entry_time = None
        self.qty = 0.0
        self.stop_price = 0.0
        self.stop_order_id = None
        self.load()

    def load(self):
        if not os.path.exists(self.path):
            return
        with open(self.path) as handle:
            data = json.load(handle)
        for field in self.FIELDS:
            if field in data:
                setattr(self, field, data[field])

    def save(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "w") as handle:
            json.dump({field: getattr(self, field) for field in self.FIELDS}, handle, indent=2)

    def clear_position(self):
        self.in_position = False
        self.entry_price = 0.0
        self.entry_time = None
        self.qty = 0.0
        self.stop_price = 0.0
        self.stop_order_id = None


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
class LiveTrader:
    def __init__(self, broker, live_cfg: dict, strategy_cfg: dict):
        self.broker = broker
        self.cfg = live_cfg
        self.scfg = strategy_cfg
        self.state = State(live_cfg["state_path"])

    # -- logging -----------------------------------------------------------
    def log(self, event: str, **fields):
        record = {"ts": datetime.now(timezone.utc).isoformat(), "event": event, **fields}
        path = self.cfg["log_path"]
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "a") as handle:
            handle.write(json.dumps(record, default=str) + "\n")
        detail = " ".join(f"{k}={v}" for k, v in fields.items())
        print(f"[{record['ts'][:19]}] {event:<16} {detail}")

    # -- safety ------------------------------------------------------------
    def halted(self) -> bool:
        if os.path.exists(self.cfg["halt_file"]):
            self.log("halted", reason=f"{self.cfg['halt_file']} exists")
            return True
        return False

    # -- one iteration -----------------------------------------------------
    def tick(self) -> str:
        """Process the newest closed candle. Returns a short outcome string."""
        if self.halted():
            return "halted"

        candles = retry(lambda: self.broker.closed_candles())
        last = candles.iloc[-1]
        candle_ts = pd.Timestamp(last["timestamp"])

        # Guard 1: staleness. If the newest closed candle is far older than one
        # timeframe, the feed is broken - do not trade on stale prices.
        age = (self.broker.now() - candle_ts).total_seconds()
        max_age = self.broker.timeframe_seconds() * self.cfg["stale_candle_multiplier"]
        if age > max_age:
            self.log("stale_data", candle=candle_ts, age_seconds=int(age))
            return "stale"

        # Guard 2: never act twice on the same candle, even after a restart.
        if self.state.last_candle == candle_ts.isoformat():
            return "already_processed"

        # Paper mode evaluates its stop against this candle's low, mirroring the
        # backtest's intrabar check. (Live, the stop rests on the exchange.)
        if self.state.in_position and self.state.stop_order_id and hasattr(self.broker, "check_paper_stop"):
            fill = self.broker.check_paper_stop(self.state.stop_order_id, float(last["low"]))
            if fill:
                self._record_exit(fill, "stop")

        self._reconcile()

        signals = add_signals(candles, self.scfg)
        desired = int(signals["target_position"].iloc[-1])
        reference_price = float(last["close"])

        outcome = "hold"
        try:
            if not self.state.in_position and desired == 1:
                outcome = self._enter(reference_price, candle_ts)
            elif self.state.in_position and desired == 0:
                outcome = self._exit(reference_price, "signal")
        except BrokerError as exc:
            # A broker-level error means the situation needs a human. Record the
            # candle anyway so a restart does not immediately retry the same
            # failing order in a loop.
            self.log("broker_error", error=str(exc))
            outcome = "error"

        self.state.last_candle = candle_ts.isoformat()
        self.state.save()

        base_free, quote_free = self.broker.balances()
        self.log("tick", candle=candle_ts, close=f"{reference_price:.4f}",
                 signal=desired, position="long" if self.state.in_position else "flat",
                 action=outcome, base=f"{base_free:.6f}", quote=f"{quote_free:.2f}")
        return outcome

    # -- position management ----------------------------------------------
    def _reconcile(self):
        """Trust the exchange, not our own memory.

        After a crash, a partial fill, or a stop that triggered while the bot was
        down, the state file can disagree with reality. The exchange balance is
        the truth. This is the check that stops a restarted bot double-buying.
        """
        base_free, _ = self.broker.balances()
        dust = self._dust_threshold()

        if self.state.in_position and base_free < dust:
            # We think we are long, but the coins are gone -> the stop filled
            # while we were not looking.
            self.log("reconcile", detail="position gone on exchange, assuming stop filled",
                     expected_qty=self.state.qty, actual=base_free)
            if self.state.stop_order_id:
                self.broker.cancel_order(self.state.stop_order_id)
            self.state.clear_position()
            self.state.save()

        elif not self.state.in_position and base_free >= dust:
            # Unexpected balance: a manual trade, or a fill we never recorded.
            # Adopt it rather than buying more on top.
            self.log("reconcile", detail="unexpected balance found, adopting as current position",
                     qty=base_free)
            self.state.in_position = True
            self.state.qty = base_free
            if not self.state.entry_price:
                self.state.entry_price = float(self.broker.closed_candles(limit=2)["close"].iloc[-1])
                self.state.stop_price = self.state.entry_price * (1 - self.scfg["stop_loss_pct"])
            self.state.save()

        elif self.state.in_position:
            # Keep our qty honest about partial fills / fee-in-kind deductions.
            self.state.qty = min(self.state.qty, base_free) or base_free

    def _dust_threshold(self) -> float:
        """Below this much base currency we are effectively flat."""
        limits = (self.broker.market or {}).get("limits", {})
        min_amount = (limits.get("amount") or {}).get("min") or 0.0
        return max(min_amount, 1e-8)

    def _enter(self, price: float, candle_ts) -> str:
        base_free, quote_free = self.broker.balances()
        equity = quote_free + base_free * price

        # Same fixed-fractional sizing as the backtest: risk 1% of equity against
        # a stop `stop_loss_pct` below entry.
        stop_price = price * (1.0 - self.scfg["stop_loss_pct"])
        risk_cash = equity * self.scfg["risk_per_trade"]
        amount = risk_cash / (price - stop_price)
        amount = min(amount,
                     equity * self.scfg["max_position_pct"] / price,
                     quote_free / (price * (1.0 + self.scfg["taker_fee"])))
        amount = self.broker.amount_to_precision(amount)

        ok, reason = self.broker.check_order_size(amount, price)
        if not ok:
            self.log("entry_skipped", reason=reason, amount=amount, price=f"{price:.4f}")
            return "skipped"

        fill = retry(lambda: self.broker.market_buy(amount, price))
        self.log("entry", **fill.as_dict())

        # The stop is derived from the ACTUAL fill, not the reference price.
        stop_price = fill.price * (1.0 - self.scfg["stop_loss_pct"])
        self.state.in_position = True
        self.state.entry_price = fill.price
        self.state.entry_time = str(candle_ts)
        self.state.qty = fill.amount
        self.state.stop_price = stop_price
        self.state.save()

        # Place the resting stop immediately. If it is rejected we still hold a
        # position, so this is logged loudly rather than swallowed.
        try:
            stop_amount = self.broker.amount_to_precision(fill.amount)
            self.state.stop_order_id = self.broker.place_stop(stop_amount, stop_price)
            self.state.save()
            self.log("stop_placed", order_id=self.state.stop_order_id,
                     trigger=f"{stop_price:.4f}", amount=stop_amount)
        except BrokerError as exc:
            self.log("stop_failed", error=str(exc),
                     detail="POSITION IS OPEN WITHOUT A RESTING STOP - intervene")
        return "entered"

    def _exit(self, price: float, reason: str) -> str:
        # Cancel the resting stop FIRST: on most exchanges it reserves the base
        # balance, and the sell would fail or partially fill without this.
        if self.state.stop_order_id:
            self.broker.cancel_order(self.state.stop_order_id)
            self.log("stop_cancelled", order_id=self.state.stop_order_id)
            self.state.stop_order_id = None

        base_free, _ = self.broker.balances()
        amount = self.broker.amount_to_precision(min(self.state.qty or base_free, base_free))
        if amount <= 0:
            self.log("exit_skipped", reason="nothing to sell", base_free=base_free)
            self.state.clear_position()
            self.state.save()
            return "flat"

        fill = retry(lambda: self.broker.market_sell(amount, price))
        self._record_exit(fill, reason)
        return "exited"

    def _record_exit(self, fill: Fill, reason: str):
        entry = self.state.entry_price
        gross = (fill.price - entry) * fill.amount if entry else 0.0
        self.log("exit", reason=reason, **fill.as_dict(), entry_price=entry,
                 gross_pnl=round(gross, 4))
        if self.state.stop_order_id:
            self.broker.cancel_order(self.state.stop_order_id)
        self.state.clear_position()
        self.state.save()

    # -- scheduling --------------------------------------------------------
    def seconds_until_next_candle(self) -> float:
        """Time until the next candle closes, plus the configured buffer.

        The buffer matters: exchanges publish the closing candle a beat late, and
        acting at the exact boundary can read the previous candle or a candle
        that is not finalised.
        """
        period = self.broker.timeframe_seconds()
        now = time.time()
        return (period - (now % period)) + self.cfg["close_buffer_seconds"]

    def run_forever(self):
        self.log("started", mode="paper" if self.broker.__class__.__name__ == "PaperBroker" else "LIVE",
                 exchange=self.cfg["exchange_id"], symbol=self.cfg["symbol"],
                 timeframe=self.cfg["timeframe"])
        self.tick()  # act on the current candle immediately, then fall into the schedule
        while True:
            wait = self.seconds_until_next_candle()
            print(f"[live] sleeping {wait / 60:.1f} min until the next {self.cfg['timeframe']} close")
            while wait > 0:
                nap = min(wait, self.cfg["poll_interval_seconds"])
                time.sleep(nap)
                wait -= nap
                if os.path.exists(self.cfg["halt_file"]):
                    self.log("halted", reason="HALT file appeared")
                    return
            try:
                self.tick()
            except Exception as exc:  # noqa: BLE001 - keep the loop alive, log loudly
                self.log("tick_error", error=f"{type(exc).__name__}: {exc}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def build_broker(live_cfg: dict, strategy_cfg: dict, use_live: bool):
    broker_cls = CcxtBroker if use_live else PaperBroker
    return broker_cls(live_cfg, strategy_cfg).connect()


def check(broker, live_cfg) -> int:
    """Connectivity and market metadata, without placing anything."""
    candles = broker.closed_candles(limit=5)
    market = broker.market
    limits = market.get("limits", {})
    print()
    print("=" * 70)
    print(f"CONNECTION CHECK — {live_cfg['exchange_id']} {live_cfg['symbol']}")
    print("=" * 70)
    print(f"  Newest closed candle : {candles['timestamp'].iloc[-1]}  close={candles['close'].iloc[-1]}")
    print(f"  Amount precision     : {market.get('precision', {}).get('amount')}")
    print(f"  Min amount           : {(limits.get('amount') or {}).get('min')}")
    print(f"  Min notional         : {(limits.get('cost') or {}).get('min')}")
    print(f"  Taker fee (exchange) : {market.get('taker')}  "
          f"(backtest assumes {CONFIG['taker_fee']:.4%})")
    try:
        base_free, quote_free = broker.balances()
        print(f"  Balance              : {base_free:.6f} {broker.base} / {quote_free:.2f} {broker.quote}")
    except Exception as exc:  # noqa: BLE001 - no credentials in paper mode is normal
        print(f"  Balance              : unavailable ({type(exc).__name__})")

    exchange_taker = market.get("taker")
    if exchange_taker and abs(exchange_taker - CONFIG["taker_fee"]) > 1e-6:
        print()
        print(f"  !! This exchange charges {exchange_taker:.4%} per side but the backtest "
              f"assumed {CONFIG['taker_fee']:.4%}.")
        print("     Set CONFIG['taker_fee'] to the real number and re-run the backtest "
              "before trading.")
    print("=" * 70)
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Live/paper trader for the EMA trend strategy")
    parser.add_argument("--live", action="store_true",
                        help="send REAL orders with REAL money (default is paper trading)")
    parser.add_argument("--once", action="store_true", help="process one candle and exit (for cron)")
    parser.add_argument("--check", action="store_true", help="verify connectivity, then exit")
    parser.add_argument("--exchange", help="override the exchange id (default: %(default)s)",
                        default=LIVE_CONFIG["exchange_id"])
    parser.add_argument("--symbol", help="override the symbol", default=LIVE_CONFIG["symbol"])
    parser.add_argument("--testnet", action="store_true", help="use the exchange's testnet if it has one")
    args = parser.parse_args(argv)

    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    live_cfg = dict(LIVE_CONFIG)
    live_cfg["exchange_id"] = args.exchange
    live_cfg["symbol"] = args.symbol
    live_cfg["use_testnet"] = args.testnet or live_cfg["use_testnet"]

    if args.live:
        missing = [env for env in (live_cfg["api_key_env"], live_cfg["api_secret_env"])
                   if not os.environ.get(env)]
        if missing:
            print(f"Refusing to run live: missing environment variable(s) {', '.join(missing)}")
            return 2

    try:
        broker = build_broker(live_cfg, CONFIG, args.live)
    except Exception as exc:  # noqa: BLE001 - a failed connection needs a readable message
        print(f"\nCould not connect to {live_cfg['exchange_id']}: {type(exc).__name__}: {exc}")
        print("  - check the machine has outbound HTTPS to the exchange (some regions/hosts block it)")
        print("  - check the exchange id is right (any ccxt spot exchange works)")
        if args.live:
            print("  - check the API key is valid, has SPOT TRADING enabled, and this IP is whitelisted")
        return 2

    if args.check:
        return check(broker, live_cfg)

    mode = "LIVE (real money)" if args.live else "PAPER (simulated fills)"
    print(f"\n  Mode      : {mode}")
    print(f"  Exchange  : {live_cfg['exchange_id']}{' TESTNET' if live_cfg['use_testnet'] else ''}")
    print(f"  Symbol    : {live_cfg['symbol']}  {live_cfg['timeframe']}")
    print(f"  Strategy  : EMA{CONFIG['ema_fast']}/{CONFIG['ema_slow']}, long only, "
          f"{CONFIG['risk_per_trade']:.0%} risk, {CONFIG['stop_loss_pct']:.0%} stop")
    print(f"  Halt file : ./{live_cfg['halt_file']} (create it to stop trading)\n")

    trader = LiveTrader(broker, live_cfg, CONFIG)
    if args.once:
        trader.tick()
        return 0
    try:
        trader.run_forever()
    except KeyboardInterrupt:
        trader.log("stopped", reason="keyboard interrupt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
