# SOLUSDT 1h — EMA trend-following backtest

A small, honest backtester: EMA crossover on SOL/USDT hourly candles from Binance
spot, long-only, fixed-fractional sizing with a hard stop, and realistic costs on
every fill. Train/test split with explicit look-ahead checks.

## Install & run

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

python main.py                    # download (or reuse) real Binance data, then backtest
python main.py --refresh          # ignore the CSV cache and re-download
python main.py --fast 10 --slow 40
python validate.py                # run the look-ahead checks on their own
```

If the exchange is unreachable (sandboxed CI, geo-block, firewall), add
`--allow-synthetic` to generate a deterministic offline series so the pipeline
still runs. Synthetic output is labelled `SYNTHETIC` everywhere and must not be
read as a market result.

## Files

| File | Role |
|---|---|
| `config.py` | Every tunable parameter. Nothing else hard-codes a number. |
| `data_loader.py` | Paginated ccxt download, CSV cache, offline fallback. |
| `strategy.py` | Fast/slow EMA signals. All columns causal. |
| `backtest.py` | Event loop, sizing, stops, fees, slippage, equity curve. |
| `metrics.py` | Performance stats and the printed table. |
| `plotting.py` | `output/equity.png` — equity + drawdown, train and test. |
| `validate.py` | Four look-ahead checks (see below). |
| `main.py` | Wires it together; prints the metrics table. |

## Strategy

Long when `EMA(20) > EMA(50)` on the close, flat otherwise. Long-only — no
shorting. Because the position is held between an up-cross and the next
down-cross, `target_position = ema_fast > ema_slow` is exactly the crossover
rule, with no state machine to fall out of sync.

The first `ema_slow` bars are treated as warm-up and stay flat.

## Sizing and risk

Fixed-fractional. Risk 1% of *current* equity per trade against a stop 5% below
the entry fill:

```
qty = (equity × 0.01) / (entry_fill × 0.05)
```

That puts ~20% of equity of notional on the book and loses ~1% of equity if the
stop is hit (~1.05% once exit costs are counted). Notional is capped at 100% of
equity, so the book can never lever up. Each split starts from a fresh 10,000.

The stop is checked against each bar's low: the order rests on the exchange
before the bar opens, so the bar's own range can fill it. That is not look-ahead
— we are not choosing to act on the low, the pre-placed order is.

## Costs — applied to every entry and every exit

Both live in `backtest.py`, in `_fill_price()` and `_fee()`, which every fill
passes through (signal exits, stop exits, and the forced close at the end of the
sample):

* **Slippage 0.05%** — you buy above the quoted price and sell below it. Always
  adverse.
* **Taker fee 0.10%** — charged on the notional of each side.

A round trip therefore costs about **0.30%** before the market moves at all. The
buy & hold benchmark pays the same costs, so the comparison is fair.

## No look-ahead bias

The decision at bar `N` uses only data available at the close of bar `N`; the
trade fills at bar `N+1`'s **open**. The backtest loop is indexed by the bar being
executed in and reads `target_position[i-1]` only — grep `backtest.py` for `N+1`.

`validate.py` proves it four ways, and `main.py` runs them on every backtest:

1. **Signal causality** — recompute signals on the series truncated at bar `k`;
   `signal[k]` must be unchanged. An indicator reading the future fails here.
2. **Future perturbation** — multiply every price after bar `k` by 1.5. Signals
   up to `k` and all trades closed before `k` must be byte-identical.
3. **N+1 execution** — every trade's entry bar must be the bar *after* a long
   signal, and the fill must equal that bar's open plus slippage. Filling on the
   signal bar's close (the classic bug) fails here.
4. **Fill sanity** — no fill price sits outside its own bar's high/low once
   slippage is removed.

## Train / test

Signals are computed once on the full series (every column is backward-looking,
so this leaks nothing), then the frame is cut at 70%. The last 30% is strictly
out-of-sample and is reported separately. The test run begins with warm EMA
state, exactly as a bot running live at that moment would have.

## Output

* Metrics table for train and test: total return %, win rate %, trade count,
  average win, average loss, expectancy per trade, profit factor, max drawdown %,
  plus stop-exit count, exposure and total fees.
* `output/equity.png` — equity curve and drawdown for each split, against buy &
  hold.
* `output/trades.csv` — every round trip with its fills, fees and net P&L.
