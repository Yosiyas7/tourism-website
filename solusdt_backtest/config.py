"""
Central configuration for the SOLUSDT trend-following backtest.

Every tunable number in the project lives in the CONFIG dict below. Nothing else
in the codebase hard-codes a parameter, so a full experiment can be re-run by
editing this file alone.
"""

CONFIG = {
    # ------------------------------------------------------------------ data --
    "exchange_id": "binance",          # ccxt exchange id
    "market_type": "spot",             # Binance *spot* (not futures)
    "symbol": "SOL/USDT",              # ccxt unified symbol -> SOLUSDT
    "timeframe": "1h",                 # 1-hour candles
    "history_years": 2.0,              # ~2 years of history
    "csv_path": "data/solusdt_1h.csv", # cache; if it exists we load instead of refetching
    "fetch_limit": 1000,               # Binance caps OHLCV at 1000 candles/request
    "max_fetch_retries": 4,            # network retries per page (exponential backoff)

    # -------------------------------------------------------------- strategy --
    "ema_fast": 20,                    # fast EMA period (on close)
    "ema_slow": 50,                    # slow EMA period (on close)
    # Long-only: flat or long, never short.

    # ---------------------------------------------------------- risk / sizing --
    "starting_equity": 10_000.0,       # account equity at the start of each split
    "risk_per_trade": 0.01,            # fixed-fractional: risk 1% of equity per trade
    "stop_loss_pct": 0.05,             # hard stop 5% below entry fill
    "max_position_pct": 1.00,          # cap notional at 100% of equity (no leverage)

    # ------------------------------------------------------------------ costs --
    "taker_fee": 0.001,                # 0.10% taker fee, charged on EVERY side
    "slippage": 0.0005,                # 0.05% adverse slippage on EVERY fill

    # ------------------------------------------------------------- validation --
    "train_fraction": 0.70,            # first 70% = in-sample, last 30% = out-of-sample

    # ----------------------------------------------------------------- output --
    "equity_chart_path": "output/equity.png",
    "trades_csv_path": "output/trades.csv",
    "chart_dpi": 160,

    # ------------------------------------- offline fallback (see data_loader) --
    # Binance is unreachable from some sandboxed/CI networks. When --allow-synthetic
    # is passed and no CSV exists, a deterministic synthetic series is generated so
    # the pipeline stays runnable. Synthetic data is ALWAYS labelled as such.
    "synthetic_seed": 7,
    "synthetic_start_price": 20.0,
}
