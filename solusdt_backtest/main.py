"""
Entry point: fetch/load data -> signals -> train/test backtests -> metrics + chart.

Usage
-----
    python main.py                      # download (or reuse) real Binance data
    python main.py --refresh            # ignore the CSV cache and re-download
    python main.py --allow-synthetic    # offline demo data if Binance is unreachable

TRAIN / TEST SPLIT
------------------
The signal columns are computed once, on the full series, because every one of
them is backward-looking (see strategy.py). The frame is then cut at
`train_fraction`: the first 70% is in-sample, the last 30% is strictly
out-of-sample. The test run never sees a bar from the train period other than
through the EMA state that a live bot would also have had at that moment, and
each split starts from the same fresh `starting_equity` so the two are
comparable.
"""

from __future__ import annotations

import argparse
import os
import sys

from backtest import buy_and_hold_curve, run_backtest
from config import CONFIG
from data_loader import load_ohlcv
from metrics import compute_metrics, print_metrics_table
from plotting import plot_equity
from strategy import add_signals
from validate import run_validation


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="SOLUSDT 1h EMA trend-following backtest")
    parser.add_argument("--refresh", action="store_true",
                        help="ignore the cached CSV and re-download from Binance")
    parser.add_argument("--allow-synthetic", action="store_true",
                        help="fall back to deterministic offline data if the exchange is unreachable")
    parser.add_argument("--fast", type=int, help="override the fast EMA period")
    parser.add_argument("--slow", type=int, help="override the slow EMA period")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)

    # Run relative to this file so data/ and output/ land next to the code.
    os.chdir(os.path.dirname(os.path.abspath(__file__)))

    config = dict(CONFIG)
    if args.fast:
        config["ema_fast"] = args.fast
    if args.slow:
        config["ema_slow"] = args.slow
    if config["ema_fast"] >= config["ema_slow"]:
        raise SystemExit("ema_fast must be shorter than ema_slow")

    if args.refresh and os.path.exists(config["csv_path"]):
        os.remove(config["csv_path"])
        print(f"[data] --refresh: removed {config['csv_path']}")

    # ---------------------------------------------------------------- data --
    raw, is_synthetic = load_ohlcv(config, allow_synthetic=args.allow_synthetic)
    print(f"[data] {len(raw):,} candles  {raw['timestamp'].iloc[0]:%Y-%m-%d %H:%M} "
          f"-> {raw['timestamp'].iloc[-1]:%Y-%m-%d %H:%M} UTC")

    min_bars = config["ema_slow"] * 10
    if len(raw) < min_bars:
        raise SystemExit(f"Only {len(raw)} candles; need at least {min_bars}.")

    _print_header(config, raw, is_synthetic)

    # ------------------------------------------------------------- signals --
    signals = add_signals(raw, config)

    # --------------------------------------------------------- validation --
    if not run_validation(raw, config):
        print("\n!! Look-ahead validation FAILED - metrics below are not trustworthy.\n")

    # ---------------------------------------------------------------- split --
    split_at = int(len(signals) * config["train_fraction"])
    train = signals.iloc[:split_at].reset_index(drop=True)
    test = signals.iloc[split_at:].reset_index(drop=True)
    print(f"\n[split] train = bars 0..{split_at - 1:,} ({len(train):,} bars, "
          f"{train['timestamp'].iloc[0]:%Y-%m-%d} -> {train['timestamp'].iloc[-1]:%Y-%m-%d})")
    print(f"[split] test  = bars {split_at:,}..{len(signals) - 1:,} ({len(test):,} bars, "
          f"{test['timestamp'].iloc[0]:%Y-%m-%d} -> {test['timestamp'].iloc[-1]:%Y-%m-%d})  <- out-of-sample")

    # ------------------------------------------------------------ backtests --
    results = [
        run_backtest(train, config, "TRAIN (70%)"),
        run_backtest(test, config, "TEST (30%, OOS)"),
    ]
    benchmarks = [buy_and_hold_curve(train, config), buy_and_hold_curve(test, config)]

    metrics = [compute_metrics(r) for r in results]
    title = "PERFORMANCE (net of 0.10% taker fee per side + 0.05% slippage per fill)"
    if is_synthetic:
        title = "*** SYNTHETIC DATA *** " + title
    print_metrics_table(metrics, title)

    for m, bench in zip(metrics, benchmarks):
        bh = 100.0 * (bench.iloc[-1] / config["starting_equity"] - 1.0)
        print(f"  {m['label']}: strategy {m['total_return_pct']:+.2f}%  vs  buy & hold {bh:+.2f}%")

    # --------------------------------------------------------------- output --
    subtitle = (f"EMA {config['ema_fast']}/{config['ema_slow']} · long only · "
                f"{config['risk_per_trade']:.0%} risk per trade · "
                f"{config['stop_loss_pct']:.0%} stop · "
                f"{config['taker_fee']:.2%} fee/side · {config['slippage']:.2%} slippage")
    if is_synthetic:
        subtitle = "SYNTHETIC DATA (exchange unreachable) — " + subtitle
    plot_equity(results, benchmarks, config, subtitle)

    os.makedirs(os.path.dirname(config["trades_csv_path"]) or ".", exist_ok=True)
    all_trades = []
    for r in results:
        frame = r.trades_frame
        if not frame.empty:
            frame.insert(0, "split", r.label)
            all_trades.append(frame)
    if all_trades:
        import pandas as pd
        pd.concat(all_trades).to_csv(config["trades_csv_path"], index=False)
        print(f"[out]  Wrote trade log to {config['trades_csv_path']}")

    if is_synthetic:
        print("\nNOTE: these numbers come from SYNTHETIC data, not from Binance. "
              "Re-run without --allow-synthetic on a network that can reach the exchange.")
    return 0


def _print_header(config, raw, is_synthetic) -> None:
    print()
    print("=" * 78)
    print("SOLUSDT 1h — EMA trend-following backtest")
    print("=" * 78)
    source = "SYNTHETIC (offline fallback)" if is_synthetic else f"{config['exchange_id']} {config['market_type']}"
    print(f"  Data source     : {source}")
    print(f"  Strategy        : long when EMA{config['ema_fast']} > EMA{config['ema_slow']}, flat otherwise (long only)")
    print(f"  Execution       : signal at close of bar N, fill at OPEN of bar N+1")
    print(f"  Sizing          : risk {config['risk_per_trade']:.1%} of equity per trade, "
          f"stop {config['stop_loss_pct']:.1%} below entry")
    print(f"  Costs           : {config['taker_fee']:.3%} taker fee per side, "
          f"{config['slippage']:.3%} slippage per fill")
    print(f"  Starting equity : {config['starting_equity']:,.0f} USDT per split")
    print("=" * 78)


if __name__ == "__main__":
    sys.exit(main())
