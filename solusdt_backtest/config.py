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


# ===========================================================================
# LIVE / PAPER TRADING
# ===========================================================================
# Used by broker.py and live.py only. The strategy and risk numbers above are
# NOT duplicated here — live trading reads them from CONFIG so the bot and the
# backtest can never drift apart.
LIVE_CONFIG = {
    # ------------------------------------------------------------ exchange --
    "exchange_id": "mexc",             # any ccxt spot exchange: mexc, binance, okx, bybit...
    "symbol": "SOL/USDT",
    "timeframe": "1h",                 # must match the backtested timeframe
    "use_testnet": False,              # MEXC has none; binance/okx/bybit do
    # API credentials are read from these environment variables. Never hard-code
    # keys here — this file is in git.
    "api_key_env": "EXCHANGE_API_KEY",
    "api_secret_env": "EXCHANGE_API_SECRET",
    "api_password_env": "EXCHANGE_API_PASSWORD",  # only some exchanges (okx) need this

    # ------------------------------------------------------------- schedule --
    "close_buffer_seconds": 20,        # wait this long after a candle closes before acting
    "poll_interval_seconds": 30,       # how often the loop re-checks the clock
    "candles_to_fetch": 500,           # enough history to warm the EMAs every tick

    # --------------------------------------------------------------- safety --
    "require_live_flag": True,         # real orders only with an explicit --live
    "max_order_notional": 1_000.0,     # hard ceiling per order, in quote currency
    "halt_file": "HALT",               # if this file exists, the bot refuses to trade
    "max_slippage_guard": 0.02,        # abort if the fill is >2% away from the reference price
    "stale_candle_multiplier": 3.0,    # refuse to act on data older than 3 timeframes

    # ----------------------------------------------------------------- state --
    "state_path": "state/live_state.json",
    "log_path": "state/live_log.jsonl",
    "paper_wallet_path": "state/paper_wallet.json",
    "paper_starting_quote": 10_000.0,  # starting balance for paper mode
}
