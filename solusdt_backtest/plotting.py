"""
Equity-curve chart -> output/equity.png

Design notes (kept deliberately plain):
  * Train and test are separate panels because each split restarts at the same
    starting equity; drawing them on one continuous axis would imply the test
    run inherited the train run's capital, which it does not.
  * Two series per panel (strategy vs. buy & hold), both net of the same fees and
    slippage, so the comparison is honest.
  * Drawdown sits under each equity panel on its own axis. No dual y-axes.
  * Colours: categorical slots 1 (blue) and 2 (orange); grid, axes and all text
    use neutral ink so identity is carried by the marks, not by coloured text.
"""

from __future__ import annotations

import os

import matplotlib
matplotlib.use("Agg")  # headless rendering
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

# --- palette (light surface) ------------------------------------------------
SURFACE = "#fcfcfb"
INK_PRIMARY = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"
SERIES_STRATEGY = "#2a78d6"   # categorical slot 1
SERIES_BENCHMARK = "#eb6834"  # categorical slot 2


def plot_equity(results, benchmarks, config, subtitle: str = "") -> str:
    """Render the equity + drawdown chart.

    `results`    : list[BacktestResult]  (one per split)
    `benchmarks` : list[pd.Series]       (buy & hold, same order as `results`)
    """
    path = config["equity_chart_path"]
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)

    n = len(results)
    fig, axes = plt.subplots(
        2, n, figsize=(7.0 * n, 8.2), sharex="col",
        gridspec_kw={"height_ratios": [2.6, 1.0], "hspace": 0.14, "wspace": 0.16},
    )
    fig.patch.set_facecolor(SURFACE)
    if n == 1:
        axes = axes.reshape(2, 1)

    money = FuncFormatter(lambda v, _: f"{v:,.0f}")

    for col, (result, bench) in enumerate(zip(results, benchmarks)):
        ax_eq, ax_dd = axes[0, col], axes[1, col]
        equity = result.equity_curve

        # -- equity panel --
        _style(ax_eq)
        ax_eq.plot(equity.index, equity.values, color=SERIES_STRATEGY,
                   linewidth=1.8, label="Strategy", zorder=3)
        ax_eq.plot(bench.index, bench.values, color=SERIES_BENCHMARK,
                   linewidth=1.5, label="Buy & hold", zorder=2)
        ax_eq.axhline(config["starting_equity"], color=AXIS, linewidth=1.0,
                      linestyle=(0, (4, 4)), zorder=1)
        ax_eq.yaxis.set_major_formatter(money)
        ax_eq.set_title(f"{result.label}  ·  {equity.index[0]:%b %Y} – {equity.index[-1]:%b %Y}",
                        color=INK_PRIMARY, fontsize=12, fontweight="bold", loc="left", pad=10)
        if col == 0:
            ax_eq.set_ylabel("Account equity (USDT)", color=INK_SECONDARY, fontsize=10)

        # Direct labels: value in neutral ink, a coloured dot carries identity.
        _end_label(ax_eq, equity, SERIES_STRATEGY)
        _end_label(ax_eq, bench, SERIES_BENCHMARK)

        # -- drawdown panel --
        _style(ax_dd)
        dd = 100.0 * (equity / equity.cummax() - 1.0)
        ax_dd.fill_between(dd.index, dd.values, 0, color=SERIES_STRATEGY,
                           alpha=0.16, linewidth=0, zorder=2)
        ax_dd.plot(dd.index, dd.values, color=SERIES_STRATEGY, linewidth=1.2, zorder=3)
        ax_dd.set_ylim(min(dd.min() * 1.15, -1.0), 0.5)
        ax_dd.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}%"))
        if col == 0:
            ax_dd.set_ylabel("Drawdown", color=INK_SECONDARY, fontsize=10)
        ax_dd.annotate(f"max {dd.min():.1f}%", xy=(0.99, 0.08), xycoords="axes fraction",
                       ha="right", va="bottom", fontsize=9, color=INK_SECONDARY)

        for label in ax_dd.get_xticklabels():
            label.set_rotation(0)

    handles, labels = axes[0, 0].get_legend_handles_labels()
    legend = fig.legend(handles, labels, loc="upper right", bbox_to_anchor=(0.99, 0.985),
                        frameon=False, ncols=2, fontsize=10)
    for text in legend.get_texts():
        text.set_color(INK_SECONDARY)

    fig.suptitle("SOL/USDT 1h — EMA trend following, net of fees and slippage",
                 color=INK_PRIMARY, fontsize=14, fontweight="bold", x=0.012, ha="left", y=0.985)
    if subtitle:
        fig.text(0.012, 0.952, subtitle, color=INK_MUTED, fontsize=9.5, ha="left")

    # Explicit margins rather than tight_layout: the gridspec already fixes the
    # panel spacing, and tight_layout would fight the figure-level title/legend.
    fig.subplots_adjust(left=0.075, right=0.955, top=0.90, bottom=0.06)
    fig.savefig(path, dpi=config["chart_dpi"], facecolor=SURFACE)
    plt.close(fig)
    print(f"[plot] Saved equity chart to {path}")
    return path


def _style(ax) -> None:
    ax.set_facecolor(SURFACE)
    ax.grid(True, color=GRID, linewidth=0.8, alpha=1.0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(AXIS)
        ax.spines[side].set_linewidth(1.0)
    ax.tick_params(colors=INK_MUTED, labelsize=9, length=0)


def _end_label(ax, series, color) -> None:
    """Dot + value at the right end of a line, value in neutral ink."""
    x, y = series.index[-1], float(series.iloc[-1])
    ax.plot([x], [y], marker="o", markersize=5, color=color,
            markeredgecolor=SURFACE, markeredgewidth=1.5, zorder=4)
    ax.annotate(f"{y:,.0f}", xy=(x, y), xytext=(6, 0), textcoords="offset points",
                va="center", ha="left", fontsize=9.5, color=INK_SECONDARY, zorder=4)
