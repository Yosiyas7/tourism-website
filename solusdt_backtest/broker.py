"""
Exchange abstraction for live and paper trading.

Three classes, one interface:

  BaseBroker   - shared sizing, precision and exchange-limit logic.
  CcxtBroker   - sends real orders to a real exchange through ccxt.
  PaperBroker  - reads REAL market data, but simulates fills against a JSON
                 wallet using the same fee and slippage numbers as the
                 backtest. This is the rehearsal mode; MEXC has no testnet, so
                 this is the only way to dry-run against it.

Everything the engine (live.py) needs is defined here, so the engine never
touches ccxt directly and can be tested against a stub.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, asdict

import pandas as pd

from data_loader import OHLCV_COLUMNS


class BrokerError(RuntimeError):
    """Anything that should stop the bot rather than be retried blindly."""


@dataclass
class Fill:
    """The outcome of one order. `price` is the average fill price actually paid."""
    side: str            # "buy" | "sell"
    amount: float        # base units filled
    price: float         # average fill price
    cost: float          # quote spent/received, before fee
    fee: float           # quote fee charged by the exchange
    order_id: str
    simulated: bool

    def as_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Base
# ---------------------------------------------------------------------------
class BaseBroker:
    def __init__(self, live_cfg: dict, strategy_cfg: dict):
        self.cfg = live_cfg
        self.scfg = strategy_cfg
        self.symbol = live_cfg["symbol"]
        self.timeframe = live_cfg["timeframe"]
        self.exchange = None
        self.market = None

    # -- market metadata ---------------------------------------------------
    @property
    def base(self) -> str:
        return self.symbol.split("/")[0]

    @property
    def quote(self) -> str:
        return self.symbol.split("/")[1]

    def timeframe_seconds(self) -> int:
        return self.exchange.parse_timeframe(self.timeframe)

    def now(self) -> pd.Timestamp:
        """Current time as the broker sees it.

        Injectable so the staleness guard can be tested against a controlled
        clock instead of the wall clock.
        """
        return pd.Timestamp.now(tz="UTC")

    def amount_to_precision(self, amount: float) -> float:
        """Round an amount down to what the exchange will accept."""
        return float(self.exchange.amount_to_precision(self.symbol, amount))

    def check_order_size(self, amount: float, price: float) -> tuple[bool, str]:
        """Validate an intended order against the exchange's own limits.

        Returns (ok, reason). Skipping a trade is always safer than sending one
        the exchange will reject halfway through a position change.
        """
        limits = (self.market or {}).get("limits", {})
        min_amount = (limits.get("amount") or {}).get("min")
        min_cost = (limits.get("cost") or {}).get("min")
        cost = amount * price

        if amount <= 0:
            return False, "computed size is zero"
        if min_amount is not None and amount < min_amount:
            return False, f"size {amount:.8f} below exchange minimum {min_amount}"
        if min_cost is not None and cost < min_cost:
            return False, f"notional {cost:.2f} below exchange minimum {min_cost}"
        if cost > self.cfg["max_order_notional"]:
            return False, (f"notional {cost:.2f} exceeds the configured safety cap "
                           f"{self.cfg['max_order_notional']:.2f}")
        return True, "ok"

    # -- interface ---------------------------------------------------------
    def connect(self):
        raise NotImplementedError

    def closed_candles(self, limit: int | None = None) -> pd.DataFrame:
        raise NotImplementedError

    def balances(self) -> tuple[float, float]:
        """(free base, free quote)."""
        raise NotImplementedError

    def market_buy(self, amount: float, reference_price: float) -> Fill:
        raise NotImplementedError

    def market_sell(self, amount: float, reference_price: float) -> Fill:
        raise NotImplementedError

    def place_stop(self, amount: float, trigger_price: float) -> str | None:
        raise NotImplementedError

    def cancel_order(self, order_id: str) -> None:
        raise NotImplementedError

    def order_is_open(self, order_id: str) -> bool:
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Real exchange
# ---------------------------------------------------------------------------
class CcxtBroker(BaseBroker):
    """Live orders. Nothing here runs unless main() was given --live."""

    def connect(self):
        import ccxt

        exchange_id = self.cfg["exchange_id"]
        if exchange_id not in ccxt.exchanges:
            raise BrokerError(f"'{exchange_id}' is not a ccxt exchange")

        credentials = {
            "apiKey": os.environ.get(self.cfg["api_key_env"]),
            "secret": os.environ.get(self.cfg["api_secret_env"]),
            "enableRateLimit": True,      # ccxt throttles for us
            "options": {"defaultType": "spot"},
        }
        password = os.environ.get(self.cfg["api_password_env"])
        if password:
            credentials["password"] = password

        self.exchange = getattr(ccxt, exchange_id)(credentials)

        if self.cfg["use_testnet"]:
            if not self.exchange.urls.get("test"):
                raise BrokerError(f"{exchange_id} has no testnet in ccxt; use paper mode instead")
            self.exchange.set_sandbox_mode(True)

        self.exchange.load_markets()
        self.market = self.exchange.market(self.symbol)
        return self

    def requires_credentials(self) -> bool:
        return True

    def closed_candles(self, limit: int | None = None) -> pd.DataFrame:
        return _fetch_closed_candles(self.exchange, self.symbol, self.timeframe,
                                     limit or self.cfg["candles_to_fetch"])

    def balances(self) -> tuple[float, float]:
        balance = self.exchange.fetch_balance()
        free = balance.get("free", {})
        return float(free.get(self.base, 0.0) or 0.0), float(free.get(self.quote, 0.0) or 0.0)

    def market_buy(self, amount: float, reference_price: float) -> Fill:
        order = self.exchange.create_order(self.symbol, "market", "buy", amount)
        return self._to_fill(order, "buy", amount, reference_price)

    def market_sell(self, amount: float, reference_price: float) -> Fill:
        order = self.exchange.create_order(self.symbol, "market", "sell", amount)
        return self._to_fill(order, "sell", amount, reference_price)

    def place_stop(self, amount: float, trigger_price: float) -> str | None:
        """A resting stop-market sell, so the stop works while the bot is asleep.

        Without this the stop is only checked once an hour when the loop wakes -
        a materially different (and worse) strategy than the backtested one.
        """
        trigger = float(self.exchange.price_to_precision(self.symbol, trigger_price))
        try:
            if self.exchange.has.get("createStopMarketOrder"):
                order = self.exchange.create_stop_market_order(self.symbol, "sell", amount, trigger)
            else:
                order = self.exchange.create_order(
                    self.symbol, "market", "sell", amount, None, {"triggerPrice": trigger}
                )
        except Exception as exc:  # noqa: BLE001 - surfaced to the caller, position stays open
            raise BrokerError(f"stop order rejected: {type(exc).__name__}: {exc}") from exc
        return str(order.get("id")) if order else None

    def cancel_order(self, order_id: str) -> None:
        try:
            self.exchange.cancel_order(order_id, self.symbol)
        except Exception as exc:  # noqa: BLE001 - already filled/cancelled is fine
            print(f"[broker] cancel_order({order_id}) ignored: {type(exc).__name__}: {exc}")

    def order_is_open(self, order_id: str) -> bool:
        try:
            order = self.exchange.fetch_order(order_id, self.symbol)
            return order.get("status") in ("open", "pending", None)
        except Exception:  # noqa: BLE001 - unknown order id means it is gone
            return False

    def _to_fill(self, order: dict, side: str, requested: float, reference_price: float) -> Fill:
        """Normalise a ccxt order into a Fill, guarding against a bad fill price."""
        filled = float(order.get("filled") or order.get("amount") or requested)
        price = order.get("average") or order.get("price")
        price = float(price) if price else reference_price
        cost = float(order.get("cost") or filled * price)
        fee = 0.0
        if order.get("fee") and order["fee"].get("cost") is not None:
            fee = float(order["fee"]["cost"])
        else:
            fee = cost * self.scfg["taker_fee"]  # estimate when the exchange omits it

        # Slippage guard: a fill far from the reference price means the book was
        # thin or the market gapped. Raise so the caller can halt rather than
        # silently building a position at a price the strategy never modelled.
        drift = abs(price - reference_price) / reference_price if reference_price else 0.0
        if drift > self.cfg["max_slippage_guard"]:
            raise BrokerError(
                f"{side} filled at {price:.6f}, {drift:.2%} from reference {reference_price:.6f} "
                f"(guard is {self.cfg['max_slippage_guard']:.2%}) - halting"
            )

        return Fill(side=side, amount=filled, price=price, cost=cost, fee=fee,
                    order_id=str(order.get("id", "")), simulated=False)


# ---------------------------------------------------------------------------
# Paper trading
# ---------------------------------------------------------------------------
class PaperBroker(BaseBroker):
    """Real prices, simulated money.

    Fills are modelled exactly as the backtest models them: the reference price
    moved adversely by `slippage`, then `taker_fee` on the notional. If paper
    results and backtest results disagree over the same window, the live logic
    has a bug - which is the entire point of running this first.
    """

    def connect(self):
        import ccxt

        exchange_id = self.cfg["exchange_id"]
        # Public market data needs no credentials.
        self.exchange = getattr(ccxt, exchange_id)({
            "enableRateLimit": True,
            "options": {"defaultType": "spot"},
        })
        self.exchange.load_markets()
        self.market = self.exchange.market(self.symbol)
        self.wallet = self._load_wallet()
        return self

    def requires_credentials(self) -> bool:
        return False

    # -- simulated wallet --------------------------------------------------
    def _load_wallet(self) -> dict:
        path = self.cfg["paper_wallet_path"]
        if os.path.exists(path):
            with open(path) as handle:
                return json.load(handle)
        return {"base": 0.0, "quote": float(self.cfg["paper_starting_quote"]),
                "orders": {}, "next_id": 1}

    def _save_wallet(self) -> None:
        path = self.cfg["paper_wallet_path"]
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w") as handle:
            json.dump(self.wallet, handle, indent=2)

    def closed_candles(self, limit: int | None = None) -> pd.DataFrame:
        return _fetch_closed_candles(self.exchange, self.symbol, self.timeframe,
                                     limit or self.cfg["candles_to_fetch"])

    def balances(self) -> tuple[float, float]:
        return float(self.wallet["base"]), float(self.wallet["quote"])

    def market_buy(self, amount: float, reference_price: float) -> Fill:
        price = reference_price * (1.0 + self.scfg["slippage"])   # adverse, as in the backtest
        cost = amount * price
        fee = cost * self.scfg["taker_fee"]
        if cost + fee > self.wallet["quote"] + 1e-9:
            raise BrokerError(f"paper wallet short: need {cost + fee:.2f} {self.quote}, "
                              f"have {self.wallet['quote']:.2f}")
        self.wallet["quote"] -= cost + fee
        self.wallet["base"] += amount
        self._save_wallet()
        return Fill("buy", amount, price, cost, fee, f"paper-{self._next_id()}", True)

    def market_sell(self, amount: float, reference_price: float) -> Fill:
        price = reference_price * (1.0 - self.scfg["slippage"])   # adverse, as in the backtest
        amount = min(amount, self.wallet["base"])
        cost = amount * price
        fee = cost * self.scfg["taker_fee"]
        self.wallet["base"] -= amount
        self.wallet["quote"] += cost - fee
        self._save_wallet()
        return Fill("sell", amount, price, cost, fee, f"paper-{self._next_id()}", True)

    def place_stop(self, amount: float, trigger_price: float) -> str | None:
        """Recorded, not resting: a paper stop is evaluated by check_paper_stop()
        against each new candle's low, mirroring the backtest's intrabar check."""
        order_id = f"paper-stop-{self._next_id()}"
        self.wallet["orders"][order_id] = {"amount": amount, "trigger": trigger_price}
        self._save_wallet()
        return order_id

    def cancel_order(self, order_id: str) -> None:
        self.wallet["orders"].pop(order_id, None)
        self._save_wallet()

    def order_is_open(self, order_id: str) -> bool:
        return order_id in self.wallet["orders"]

    def check_paper_stop(self, order_id: str, candle_low: float) -> Fill | None:
        """Fill a paper stop if the candle traded through it."""
        order = self.wallet["orders"].get(order_id)
        if not order or candle_low > order["trigger"]:
            return None
        self.cancel_order(order_id)
        return self.market_sell(order["amount"], order["trigger"])

    def _next_id(self) -> int:
        self.wallet["next_id"] = int(self.wallet.get("next_id", 1)) + 1
        self._save_wallet()
        return self.wallet["next_id"]


# ---------------------------------------------------------------------------
# Shared candle fetch
# ---------------------------------------------------------------------------
def _fetch_closed_candles(exchange, symbol: str, timeframe: str, limit: int) -> pd.DataFrame:
    """Fetch OHLCV and DROP the still-forming candle.

    This is the live equivalent of the backtest's N+1 rule. The last element ccxt
    returns is the candle currently being built; its close moves every second.
    Computing a signal on it means trading a partial bar, and live behaviour
    would not match the backtest at all. We keep only closed candles and act on
    the newest one.
    """
    raw = exchange.fetch_ohlcv(symbol, timeframe=timeframe, limit=limit)
    if not raw:
        raise BrokerError("exchange returned no candles")

    df = pd.DataFrame(raw, columns=OHLCV_COLUMNS)
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)

    timeframe_ms = exchange.parse_timeframe(timeframe) * 1000
    now_ms = exchange.milliseconds()
    # A candle is closed only once its opening time + one timeframe is in the past.
    closed_before = pd.to_datetime(now_ms - timeframe_ms, unit="ms", utc=True)
    df = df[df["timestamp"] <= closed_before]

    if df.empty:
        raise BrokerError("no closed candles available")
    return df.sort_values("timestamp").reset_index(drop=True)


def retry(func, attempts: int = 4, base_delay: float = 2.0):
    """Exponential-backoff wrapper for network calls. BrokerError is never
    retried - it means the situation needs a human, not another attempt."""
    delay = base_delay
    for attempt in range(attempts):
        try:
            return func()
        except BrokerError:
            raise
        except Exception as exc:  # noqa: BLE001 - transient network/exchange errors
            if attempt == attempts - 1:
                raise
            print(f"[broker] retry {attempt + 1}/{attempts - 1} after {type(exc).__name__}: {exc}")
            time.sleep(delay)
            delay *= 2
