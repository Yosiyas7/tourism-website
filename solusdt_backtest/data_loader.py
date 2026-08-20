"""
Data acquisition for SOLUSDT 1h candles.

Primary path
------------
Pull OHLCV from Binance spot via ccxt. Binance returns at most `fetch_limit`
(1000) candles per request, so we paginate forward in time: each page starts one
timeframe after the last candle of the previous page.

Caching
-------
The result is written to `data/solusdt_1h.csv`. If that file already exists we
load it and skip the network entirely.

Offline fallback
----------------
Some sandboxed networks block Binance outright. `--allow-synthetic` generates a
deterministic pseudo-SOL series so the rest of the pipeline can be exercised. It
is written to a *differently named* file and every downstream report is stamped
"SYNTHETIC" so synthetic results can never be mistaken for real ones.
"""

from __future__ import annotations

import os
import time

import numpy as np
import pandas as pd

OHLCV_COLUMNS = ["timestamp", "open", "high", "low", "close", "volume"]


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
def load_ohlcv(config: dict, allow_synthetic: bool = False) -> tuple[pd.DataFrame, bool]:
    """Return (dataframe, is_synthetic).

    Order of preference:
      1. the real cached CSV, if present
      2. a live paginated download from Binance
      3. a synthetic series, only when explicitly allowed
    """
    csv_path = config["csv_path"]

    if os.path.exists(csv_path):
        print(f"[data] Cache hit: loading {csv_path} (no download).")
        return _read_csv(csv_path), False

    synthetic_path = _synthetic_path(csv_path)
    if allow_synthetic and os.path.exists(synthetic_path):
        print(f"[data] Cache hit: loading SYNTHETIC {synthetic_path}.")
        return _read_csv(synthetic_path), True

    try:
        df = download_ohlcv(config)
    except Exception as exc:  # network blocked, geo-restriction, ccxt error...
        if not allow_synthetic:
            raise RuntimeError(
                f"Could not download {config['symbol']} from {config['exchange_id']}: {exc}\n"
                "Re-run with --allow-synthetic to generate an offline demo dataset."
            ) from exc
        print(f"[data] Download failed ({type(exc).__name__}: {exc}).")
        print("[data] Falling back to SYNTHETIC data — results are NOT real market results.")
        df = generate_synthetic_ohlcv(config)
        _write_csv(df, synthetic_path)
        return df, True

    _write_csv(df, csv_path)
    return df, False


# ---------------------------------------------------------------------------
# Live download
# ---------------------------------------------------------------------------
def download_ohlcv(config: dict) -> pd.DataFrame:
    """Paginated OHLCV download from Binance spot via ccxt."""
    import ccxt  # imported lazily so the offline path does not require it

    exchange_cls = getattr(ccxt, config["exchange_id"])
    exchange = exchange_cls(
        {
            "enableRateLimit": True,  # ccxt sleeps between calls to respect rate limits
            "options": {"defaultType": config["market_type"]},
        }
    )

    symbol = config["symbol"]
    timeframe = config["timeframe"]
    limit = config["fetch_limit"]

    timeframe_ms = exchange.parse_timeframe(timeframe) * 1000
    now_ms = exchange.milliseconds()
    since = now_ms - int(config["history_years"] * 365 * 24 * 60 * 60 * 1000)

    print(f"[data] Downloading {symbol} {timeframe} from {config['exchange_id']} spot...")

    rows: list[list[float]] = []
    while since < now_ms:
        batch = _fetch_page(exchange, symbol, timeframe, since, limit, config)
        if not batch:
            break
        rows.extend(batch)

        # Advance the cursor past the last candle we received. Binance is
        # inclusive on `since`, so stepping one full timeframe avoids duplicates.
        next_since = batch[-1][0] + timeframe_ms
        if next_since <= since:  # defensive: never loop forever
            break
        since = next_since

        print(f"[data]   {len(rows):>6} candles, cursor at {pd.to_datetime(since, unit='ms')}")

        if len(batch) < limit:  # exchange had nothing more to give
            break

    if not rows:
        raise RuntimeError("Exchange returned no candles.")

    df = pd.DataFrame(rows, columns=OHLCV_COLUMNS)
    df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms", utc=True)

    # De-duplicate (pages can overlap), sort, and drop the still-forming candle:
    # its OHLC is incomplete and using it would be a subtle look-ahead bug.
    df = df.drop_duplicates(subset="timestamp").sort_values("timestamp")
    complete_before = pd.to_datetime(now_ms, unit="ms", utc=True) - pd.Timedelta(milliseconds=timeframe_ms)
    df = df[df["timestamp"] <= complete_before]

    return df.reset_index(drop=True)


def _fetch_page(exchange, symbol, timeframe, since, limit, config):
    """One page of candles, with exponential-backoff retries on transient errors."""
    delay = 2.0
    last_exc = None
    for attempt in range(config["max_fetch_retries"]):
        try:
            return exchange.fetch_ohlcv(symbol, timeframe=timeframe, since=since, limit=limit)
        except Exception as exc:  # noqa: BLE001 - ccxt raises a wide family of errors
            last_exc = exc
            if attempt == config["max_fetch_retries"] - 1:
                break
            print(f"[data]   retry {attempt + 1} after {type(exc).__name__}: {exc}")
            time.sleep(delay)
            delay *= 2
    raise last_exc


# ---------------------------------------------------------------------------
# Synthetic fallback
# ---------------------------------------------------------------------------
def generate_synthetic_ohlcv(config: dict) -> pd.DataFrame:
    """Deterministic pseudo-SOL hourly candles for offline runs.

    A regime-switching geometric random walk: trending stretches (which a
    trend-follower should profit from) alternate with choppy, mean-reverting
    stretches (which should whipsaw it). This is a *plumbing test*, not a market.
    """
    rng = np.random.default_rng(config["synthetic_seed"])
    n_bars = int(config["history_years"] * 365 * 24)

    # Regime blocks of 200-900 hours, each with its own drift and volatility.
    drifts, vols = [], []
    while len(drifts) < n_bars:
        block = int(rng.integers(200, 900))
        trending = rng.random() < 0.45
        drift = rng.normal(0.0, 0.0009) if trending else rng.normal(0.0, 0.00012)
        vol = rng.uniform(0.006, 0.011) if trending else rng.uniform(0.003, 0.006)
        drifts.extend([drift] * block)
        vols.extend([vol] * block)
    drifts = np.array(drifts[:n_bars])
    vols = np.array(vols[:n_bars])

    log_returns = drifts + rng.normal(0.0, 1.0, n_bars) * vols
    close = config["synthetic_start_price"] * np.exp(np.cumsum(log_returns))

    open_ = np.empty(n_bars)
    open_[0] = config["synthetic_start_price"]
    open_[1:] = close[:-1]  # each bar opens at the prior close

    # Wicks: high/low extend beyond the body by a random fraction of the bar's vol.
    body_hi = np.maximum(open_, close)
    body_lo = np.minimum(open_, close)
    high = body_hi * (1.0 + np.abs(rng.normal(0.0, 1.0, n_bars)) * vols * 0.6)
    low = body_lo * (1.0 - np.abs(rng.normal(0.0, 1.0, n_bars)) * vols * 0.6)

    volume = rng.lognormal(mean=10.5, sigma=0.5, size=n_bars)

    end = pd.Timestamp.utcnow().floor("h")
    timestamps = pd.date_range(end=end, periods=n_bars, freq="h", tz="UTC")

    return pd.DataFrame(
        {
            "timestamp": timestamps,
            "open": open_,
            "high": high,
            "low": low,
            "close": close,
            "volume": volume,
        }
    )


# ---------------------------------------------------------------------------
# CSV helpers
# ---------------------------------------------------------------------------
def _synthetic_path(csv_path: str) -> str:
    root, ext = os.path.splitext(csv_path)
    return f"{root}_synthetic{ext}"


def _read_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["timestamp"])
    if df["timestamp"].dt.tz is None:
        df["timestamp"] = df["timestamp"].dt.tz_localize("UTC")
    return df[OHLCV_COLUMNS].sort_values("timestamp").reset_index(drop=True)


def _write_csv(df: pd.DataFrame, path: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    df[OHLCV_COLUMNS].to_csv(path, index=False)
    print(f"[data] Wrote {len(df):,} candles to {path}")
