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

---

# Live / paper trading

`live.py` runs the same strategy against a real exchange through ccxt. It shares
`strategy.py` with the backtest, so the signal logic cannot drift between them.

```bash
python live.py --check                  # connectivity + market limits, no trading
python live.py --once                   # one candle, PAPER mode (safe default)
python live.py                          # loop forever, PAPER mode
python live.py --live                   # real orders, real money
python live.py --exchange binance --testnet --live   # rehearse on a real testnet
python test_live.py                     # offline tests of the engine (no network)
```

Default exchange is **MEXC**; `--exchange` takes any ccxt spot exchange.

## Credentials

```bash
export EXCHANGE_API_KEY=...
export EXCHANGE_API_SECRET=...
export EXCHANGE_API_PASSWORD=...   # only some exchanges (OKX)
```

On the exchange: enable **spot trading only**, leave withdrawals **disabled**, and
whitelist the bot machine's IP. A leaked key with withdrawal rights costs you the
account, not the trade.

## Paper mode

MEXC has no testnet in ccxt, so paper mode is the rehearsal: **real market data,
simulated fills**, using the same `taker_fee` and `slippage` as the backtest, with
the wallet persisted to `state/paper_wallet.json`. If paper results and backtest
results disagree over the same window, the live logic has a bug — that is the
point of running it first.

Binance, OKX and Bybit do have testnets; `--testnet` uses them.

## How live execution maps to the backtest

The backtest decides at the close of bar N and fills at the open of bar N+1.
Live, that is: wait for a candle to CLOSE, **drop the still-forming candle**
(`broker._fetch_closed_candles`), compute the signal on the newest closed bar,
send a market order immediately. That order fills at the start of the next bar —
what the backtest assumed. Acting on the forming candle would mean trading a
partial bar, and live behaviour would not match the backtest at all.

The stop-loss is a **resting stop-market order on the exchange**, placed right
after the entry fills and derived from the actual fill price. Without it the stop
would only be checked when the bot wakes up hourly — a materially different and
worse strategy than the backtested one.

## Safety rails

| Rail | Behaviour |
|---|---|
| Paper by default | Real orders require an explicit `--live`. |
| Missing keys | `--live` without both env vars refuses to start. |
| `HALT` file | Create `./HALT` and the bot stops trading, mid-loop included. |
| Candle idempotency | The processed candle is persisted; the same candle is never acted on twice, even across restarts. |
| Position reconciliation | Every tick trusts the exchange balance over its own memory — the check that stops a restarted bot double-buying. |
| Notional cap | `max_order_notional` is a hard per-order ceiling. |
| Slippage guard | A fill more than `max_slippage_guard` from the reference price raises instead of quietly building a position. |
| Staleness guard | Refuses to act on candles older than `stale_candle_multiplier` timeframes. |
| Exchange limits | Orders below the minimum amount/notional are skipped, not sent. |
| Stop before sell | A signal exit cancels the resting stop **before** selling, since the stop reserves the balance. |

## Known behaviour: re-entry after a stop

After a stop-out, if the trend signal is still long the bot re-enters on the next
candle. This is not an oversight — it is what `backtest.py` does (`qty == 0` and
`desired == 1` on the next bar re-enters), and the live engine matches it
deliberately. `test_live.py` asserts that parity.

## Deployment

`--once` is cron-friendly; run it a minute after each hour:

```
5 * * * * cd /path/to/solusdt_backtest && ./.venv/bin/python live.py --once --live >> cron.log 2>&1
```

Or run `live.py` under systemd/supervisor and let it schedule itself. It sleeps
until each candle close plus `close_buffer_seconds`, and survives a restart via
the state file.

Every action appends a JSON line to `state/live_log.jsonl`.

## Before any real money

1. Run the backtest on **real** Binance data (this repo's committed metrics are
   from synthetic data — a plumbing test, not a result).
2. Set `CONFIG['taker_fee']` to your exchange's actual fee tier and re-run.
   `live.py --check` prints the exchange's real taker fee and warns when it
   disagrees with the backtest's assumption. At 0.3% per round trip, fees are
   comparable to the entire edge of many hourly crossover systems.
3. Paper trade for a few weeks; compare against what the backtest would have done.
4. Go live at the exchange minimum size for a month.
5. Only then scale to your real risk fraction.
