"""
Trend-following signal generation: fast/slow EMA crossover, long-only.

LOOK-AHEAD SAFETY
-----------------
Every column produced here is causal: the value at row N is a function of rows
0..N only.

  * `ema_fast` / `ema_slow` use pandas `ewm(..., adjust=False)`, which is the
    recursive form  ema[N] = a*close[N] + (1-a)*ema[N-1].  Nothing after N
    touches it. (The `adjust=True` default is also backward-looking, but the
    recursive form is what a live bot would actually compute, so we use it.)

  * `target_position` at row N is the exposure we WANT, decided at the close of
    bar N. The backtester deliberately does not act on it until bar N+1's open —
    see backtest.py.

The crossover rule "long when fast crosses above slow, flat when it crosses
below" is stateless: between an up-cross and the next down-cross, fast > slow.
So `target_position = (ema_fast > ema_slow)` is exactly equivalent to tracking
crossings, and cannot drift out of sync with the state machine.
"""

from __future__ import annotations

import pandas as pd


def add_signals(df: pd.DataFrame, config: dict) -> pd.DataFrame:
    """Attach ema_fast, ema_slow, target_position and cross markers.

    Returns a copy; the input frame is left untouched.
    """
    out = df.copy()
    fast, slow = config["ema_fast"], config["ema_slow"]

    # Recursive EMAs on the CLOSE of each bar -> known only at that bar's close.
    out["ema_fast"] = out["close"].ewm(span=fast, adjust=False).mean()
    out["ema_slow"] = out["close"].ewm(span=slow, adjust=False).mean()

    # Warm-up: an EMA seeded on bar 0 is meaningless until it has seen enough
    # bars. We stay flat for the first `slow` bars rather than trading noise.
    warm = out.index >= slow
    long_now = (out["ema_fast"] > out["ema_slow"]) & warm

    out["target_position"] = long_now.astype(int)

    # Explicit cross markers - not used for execution (target_position drives
    # that), kept for inspection/plotting and for the look-ahead tests.
    prev_long = out["target_position"].shift(1).fillna(0).astype(int)
    out["cross_up"] = (out["target_position"] == 1) & (prev_long == 0)
    out["cross_down"] = (out["target_position"] == 0) & (prev_long == 1)

    return out
