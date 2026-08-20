"""
Look-ahead bias checks. Run standalone (`python validate.py`) or from main.py.

Four independent checks. Each one would fail loudly if the strategy or the
backtester peeked at the future:

  1. SIGNAL CAUSALITY - recompute the signals on a series truncated at bar k.
     If signal[k] changes when bars after k are removed, the indicator was
     reading the future. It must not.

  2. FUTURE PERTURBATION - multiply every price AFTER bar k by 1.5. Every signal
     up to and including bar k must be byte-identical, and every trade that
     closed before bar k must be identical. A backtester that leaks the future
     would produce different history here.

  3. EXECUTION TIMING (N+1) - for every trade, the bar it entered on must be the
     bar AFTER the one that produced the signal, and the fill must be that bar's
     open adjusted only by slippage. Entering on the signal bar's own close (the
     classic look-ahead bug) fails this check.

  4. FILLS INSIDE THE BAR - no fill price may sit outside the executing bar's
     [low, high] range once slippage is removed.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from backtest import run_backtest
from strategy import add_signals


def run_validation(raw: pd.DataFrame, config: dict, verbose: bool = True) -> bool:
    """Run every check. Returns True when all pass."""
    signals = add_signals(raw, config)
    checks = [
        _check_signal_causality(raw, config),
        _check_future_perturbation(raw, config),
        _check_execution_timing(signals, config),
        _check_fills_within_bars(signals, config),
    ]
    if verbose:
        print()
        print("LOOK-AHEAD VALIDATION")
        print("-" * 78)
        for name, passed, detail in checks:
            print(f"  [{'PASS' if passed else 'FAIL'}] {name}")
            print(f"         {detail}")
        print("-" * 78)
    return all(passed for _, passed, _ in checks)


# ---------------------------------------------------------------------------
def _check_signal_causality(raw: pd.DataFrame, config: dict):
    full = add_signals(raw, config)
    n = len(raw)
    cut_points = [int(n * f) for f in (0.25, 0.4, 0.55, 0.7, 0.85, 0.97)]
    mismatches = 0
    for k in cut_points:
        truncated = add_signals(raw.iloc[: k + 1].reset_index(drop=True), config)
        if int(truncated["target_position"].iloc[k]) != int(full["target_position"].iloc[k]):
            mismatches += 1
    return (
        "Signal causality: signal[N] is unchanged when bars after N are deleted",
        mismatches == 0,
        f"{len(cut_points)} cut points tested, {mismatches} mismatch(es).",
    )


def _check_future_perturbation(raw: pd.DataFrame, config: dict):
    k = int(len(raw) * 0.6)
    baseline_sig = add_signals(raw, config)
    baseline = run_backtest(baseline_sig, config, "baseline")

    tampered = raw.copy()
    future = tampered.index > k
    for col in ("open", "high", "low", "close"):
        tampered.loc[future, col] *= 1.5  # a violent, unmistakable change to the future
    tampered_sig = add_signals(tampered, config)
    tampered_run = run_backtest(tampered_sig, config, "tampered")

    signals_match = np.array_equal(
        baseline_sig["target_position"].to_numpy()[: k + 1],
        tampered_sig["target_position"].to_numpy()[: k + 1],
    )

    cutoff_time = raw["timestamp"].iloc[k]
    base_hist = [t for t in baseline.trades if t.exit_time <= cutoff_time]
    tamp_hist = [t for t in tampered_run.trades if t.exit_time <= cutoff_time]
    trades_match = len(base_hist) == len(tamp_hist) and all(
        abs(a.net_pnl - b.net_pnl) < 1e-9 and a.entry_time == b.entry_time
        for a, b in zip(base_hist, tamp_hist)
    )

    return (
        "Future perturbation: scaling all prices after bar N leaves history intact",
        signals_match and trades_match,
        f"bar {k:,} of {len(raw):,}; signals identical={signals_match}, "
        f"{len(base_hist)} prior trades identical={trades_match}.",
    )


def _check_execution_timing(signals: pd.DataFrame, config: dict):
    result = run_backtest(signals, config, "timing")
    index_of = {ts: i for i, ts in enumerate(signals["timestamp"])}
    slip = config["slippage"]
    violations = []

    for trade in result.trades:
        i = index_of[trade.entry_time]
        # The decision must come from the PREVIOUS bar's close...
        if i == 0 or int(signals["target_position"].iloc[i - 1]) != 1:
            violations.append(f"entry at bar {i} without a long signal at bar {i - 1}")
            continue
        # ...and the fill must be THIS bar's open plus slippage only.
        expected = float(signals["open"].iloc[i]) * (1.0 + slip)
        if abs(trade.entry_price - expected) > 1e-8 * max(1.0, expected):
            violations.append(f"entry fill {trade.entry_price:.6f} != next-open fill {expected:.6f}")

    return (
        "N+1 execution: entries fill at the open of the bar after the signal",
        not violations,
        f"{len(result.trades)} trades checked, {len(violations)} violation(s)."
        + (f" First: {violations[0]}" if violations else ""),
    )


def _check_fills_within_bars(signals: pd.DataFrame, config: dict):
    result = run_backtest(signals, config, "fills")
    index_of = {ts: i for i, ts in enumerate(signals["timestamp"])}
    slip = config["slippage"]
    bad = 0

    for trade in result.trades:
        i_in, i_out = index_of[trade.entry_time], index_of[trade.exit_time]
        raw_in = trade.entry_price / (1.0 + slip)
        raw_out = trade.exit_price / (1.0 - slip)
        tol = 1e-6
        if not (signals["low"].iloc[i_in] - tol <= raw_in <= signals["high"].iloc[i_in] + tol):
            bad += 1
        elif not (signals["low"].iloc[i_out] - tol <= raw_out <= signals["high"].iloc[i_out] + tol):
            bad += 1

    return (
        "Fill sanity: every fill sits inside its own bar's high/low range",
        bad == 0,
        f"{len(result.trades)} trades checked, {bad} out-of-range fill(s).",
    )


if __name__ == "__main__":
    import sys

    from config import CONFIG
    from data_loader import load_ohlcv

    data, _ = load_ohlcv(CONFIG, allow_synthetic="--allow-synthetic" in sys.argv)
    ok = run_validation(data, CONFIG)
    sys.exit(0 if ok else 1)
