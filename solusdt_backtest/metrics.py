"""
Performance metrics, computed from the realised trade list and the equity curve.

All trade P&L is NET: slippage is baked into the fill prices and both taker fees
are subtracted before a trade ever reaches this module.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from backtest import BacktestResult


def compute_metrics(result: BacktestResult) -> dict:
    cfg = result.config
    equity = result.equity_curve
    start_equity = float(cfg["starting_equity"])
    final_equity = float(equity.iloc[-1])

    pnl = np.array([t.net_pnl for t in result.trades], dtype=float)
    wins = pnl[pnl > 0]
    losses = pnl[pnl <= 0]

    gross_profit = float(wins.sum())
    gross_loss = float(-losses.sum())  # positive number

    if gross_loss > 0:
        profit_factor = gross_profit / gross_loss
    elif gross_profit > 0:
        profit_factor = float("inf")
    else:
        profit_factor = float("nan")

    return {
        "label": result.label,
        "bars": len(equity),
        "start": equity.index[0],
        "end": equity.index[-1],
        "start_equity": start_equity,
        "final_equity": final_equity,
        "total_return_pct": 100.0 * (final_equity / start_equity - 1.0),
        "num_trades": len(pnl),
        "win_rate_pct": 100.0 * len(wins) / len(pnl) if len(pnl) else float("nan"),
        "avg_win": float(wins.mean()) if len(wins) else 0.0,
        "avg_loss": float(losses.mean()) if len(losses) else 0.0,   # negative
        # Expectancy = mean net P&L per trade
        #            = win_rate * avg_win + loss_rate * avg_loss
        "expectancy": float(pnl.mean()) if len(pnl) else float("nan"),
        "expectancy_pct_of_start": 100.0 * float(pnl.mean()) / start_equity if len(pnl) else float("nan"),
        "profit_factor": profit_factor,
        "max_drawdown_pct": max_drawdown_pct(equity),
        "total_fees": float(sum(t.fees for t in result.trades)),
        "stop_exits": sum(1 for t in result.trades if t.exit_reason == "stop"),
        "avg_bars_held": float(np.mean([t.bars_held for t in result.trades])) if result.trades else float("nan"),
        "exposure_pct": _exposure_pct(result),
    }


def max_drawdown_pct(equity: pd.Series) -> float:
    """Largest peak-to-trough decline of the equity curve, in percent."""
    running_peak = equity.cummax()
    drawdown = equity / running_peak - 1.0
    return float(-100.0 * drawdown.min())


def _exposure_pct(result: BacktestResult) -> float:
    """Share of bars spent holding a position."""
    total_bars = len(result.equity_curve)
    held = sum(t.bars_held for t in result.trades)
    return 100.0 * held / total_bars if total_bars else float("nan")


# ---------------------------------------------------------------------------
# Printing
# ---------------------------------------------------------------------------
_ROWS = [
    ("Period start",            lambda m: m["start"].strftime("%Y-%m-%d")),
    ("Period end",              lambda m: m["end"].strftime("%Y-%m-%d")),
    ("Bars (1h candles)",       lambda m: f"{m['bars']:,}"),
    ("Starting equity",         lambda m: f"{m['start_equity']:,.2f}"),
    ("Final equity",            lambda m: f"{m['final_equity']:,.2f}"),
    ("Total return %",          lambda m: f"{m['total_return_pct']:+.2f}%"),
    ("Number of trades",        lambda m: f"{m['num_trades']:,}"),
    ("Win rate %",              lambda m: _fmt(m["win_rate_pct"], "{:.2f}%")),
    ("Average win",             lambda m: f"{m['avg_win']:+,.2f}"),
    ("Average loss",            lambda m: f"{m['avg_loss']:+,.2f}"),
    ("Expectancy / trade",      lambda m: _fmt(m["expectancy"], "{:+,.2f}")),
    ("Expectancy % of equity",  lambda m: _fmt(m["expectancy_pct_of_start"], "{:+.3f}%")),
    ("Profit factor",           lambda m: _fmt(m["profit_factor"], "{:.2f}")),
    ("Max drawdown %",          lambda m: f"{m['max_drawdown_pct']:.2f}%"),
    ("Stop-loss exits",         lambda m: f"{m['stop_exits']:,}"),
    ("Avg bars held",           lambda m: _fmt(m["avg_bars_held"], "{:.1f}")),
    ("Time in market %",        lambda m: f"{m['exposure_pct']:.1f}%"),
    ("Total fees paid",         lambda m: f"{m['total_fees']:,.2f}"),
]


def _fmt(value: float, spec: str) -> str:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return "n/a"
    if isinstance(value, float) and np.isinf(value):
        return "inf"
    return spec.format(value)


def print_metrics_table(metrics_list: list[dict], title: str = "") -> None:
    """Side-by-side metrics table, one column per split."""
    label_w = max(len(name) for name, _ in _ROWS) + 2
    col_w = max(16, max(len(m["label"]) for m in metrics_list) + 2)

    width = label_w + col_w * len(metrics_list)
    if title:
        print()
        print(title)
    print("=" * width)
    print("Metric".ljust(label_w) + "".join(m["label"].rjust(col_w) for m in metrics_list))
    print("-" * width)
    for name, getter in _ROWS:
        print(name.ljust(label_w) + "".join(getter(m).rjust(col_w) for m in metrics_list))
    print("=" * width)
