# vestbot

Paper trader and signal generator for **Vest Markets** perps (vestmarkets.com), with a backtester
for liquidity-sweep strategies. It runs on Vest's own **public** market data: REST
`api-gateway.hz.vestmarkets.com` and websocket `wss://ws.hz.vestmarkets.com/ws`.

## Compliance: paper trading and signal mode only
Vest Capital (funded) accounts have **no API trading**, and bots and copiers are "Third-Party Tools"
used at your own risk (see `brain/funded/SUMMARY.md`). For that reason this code:

- uses public, unauthenticated market-data endpoints only. It has no login, no JWT/private
  endpoints and no browser automation;
- **cannot place orders.** Fills are simulated against the live Vest order book;
- prints a ticket for every signal (signal mode). A human reads it and places the order by hand in
  the Vest app.

Keep it that way unless Vest gives written permission for automation.

## Install
Python 3.11+ (developed on 3.13).
```
pip install pandas numpy numba pyarrow requests websockets pytest
chmod +x vest
./vest -h
```

## Layout
| file | purpose |
|---|---|
| `vestbot/vest.py` | public Vest REST/WS client (markets, klines, history, tickers, stream) |
| `vestbot/levels.py` | level-sweep signal engine (Asia range, prior-day H/L, NY opening range) |
| `vestbot/backtest.py` | 1m event backtester with the Vest cost model |
| `vestbot/paper.py` | live paper engine: WS feed, strategy plug-ins, simulated fills, SQLite, signal tickets |
| `vestbot/risk.py` | Vest funded rules: static drawdown floor, sizing, one position per market, blackouts |
| `vestbot/cli.py`, `./vest` | command line |
| `vestbot/dashboard.py` | supervision dashboard (http://localhost:8050): bots, positions, signals, ledger, pause/resume |
| `scripts/supervisor.py` | keeps the bots alive, recycles accounts, checkpoints to git, serves the dashboard |
| `vestbot/scanner.py` | live setup scanner for all 58 markets → `data/setup_journal.csv` with forward returns (see brain/market_study.md) |
| `vestbot/market_study.py` | market behaviour map (ranges, costs, autocorrelation, big moves, sessions, correlations) |
| `scripts/sync_all_vest.py` | rate-limited 1m history sync for every Vest market into `data/vest/` |
| `tests/` | offline tests (`python -m pytest -q tests`, or `python tests/test_paper.py`) |

## Commands
Use API symbols (`SPX-USD-PERP`, not `SP500-PERP`). `./vest markets` lists them.

**markets**: every market from `/v3/exchangeInfo`, with class, taker/maker fee (bp), tick,
size decimals, funded leverage, status and last mid.
```
./vest markets
./vest markets --class index
```

**quote**: bid, ask, spread and $ depth within 10 bp, from a single websocket depth snapshot.
```
./vest quote BTC-PERP SPX-USD-PERP GC-PERP
```

**spreads**: records order-book spreads and the cost of a $10k/$50k market order to
`data/vest/spreads.csv` (wraps `spreads.record`), then prints medians.
```
./vest spreads --minutes 10 --symbols SPX-USD-PERP EUR-USD-PERP
```

**candles**: the newest candles. With `--sync`, it extends the local parquet cache in `data/vest/`.
```
./vest candles BTC-PERP --interval 1m -n 20
./vest candles SPX-USD-PERP --interval 1m --sync --start 2025-01-01
```

**backtest**: thin wrapper over `levels.signals` + `backtest.simulate`. Prints stats per symbol
and pooled. `--data vest` reads `data/vest/<SYM>_1m.parquet`, `binance` reads `data/<SYM>_1m.parquet`
(e.g. `BTCUSDT`), and `duka` reads Dukascopy proxies (`USA500IDXUSD`, or the Vest symbol it maps to).
```
./vest backtest --strategy or --symbols SPX-USD-PERP NDX-USD-PERP --data vest
./vest backtest --strategy asia --symbols BTCUSDT ETHUSDT --data binance --max-cost-r 99
./vest backtest --strategy pdhl --symbols USA500IDXUSD --data duka --market index --mode random
```
Strategies: `asia` (V1), `pdhl` (V2), `or` (V6 opening-range sweep), all with `levels.Cfg` defaults.
`--market auto` picks the session convention from the symbol's class: crypto, `index` for
index and stock, `fx` for FX and commodities (day rolls at 17:00 NY). `--mode random|breakout` runs
the baselines. `--cost-mult 2` runs the cost stress test.

**paper start**: runs the live paper engine in the foreground. Use `nohup` for a long run.
```
./vest paper start --symbols BTC-PERP ETH-PERP SPX-USD-PERP GC-PERP EUR-USD-PERP --strategy or
nohup ./vest paper start --symbols SPX-USD-PERP NDX-USD-PERP --strategy or > data/paper.log 2>&1 &
```
Options: `--balance 50000 --risk 0.25 --dd 4 --daily-stop 1 --cluster-cap 1 --max-cost-r 99
--target 2 --hold 45 --warmup-days 3 --minutes N` (stops after N minutes; default is to run forever),
and `--db PATH`.
Stop it with Ctrl-C or `kill <pid>` (SIGTERM). Open positions stay in the DB and resume on the next start.

**paper status**: account, HALTED flag, equity, room to the drawdown floor, today's PnL, open
positions, last signals and last events.
```
./vest paper status -n 20
```

**paper trades**: closed paper trades plus stats (n, win %, avg R, PF, drawdown in R, PnL, fees).
```
./vest paper trades
```

**paper reset**: archives `data/paper.db` (renames it to `*.bak`). The next start opens a fresh account.

**signals**: the tail of `data/signals.log`, one line per signal ticket.
```
./vest signals -n 50
```

**dashboard**: a local web page to watch and supervise the bots. The supervisor starts it
automatically; standalone: `python -m vestbot.dashboard [--host 127.0.0.1] [--port 8050]`. It reads the bot
databases read-only. Its Pause/Resume buttons write `state/control.json`: a paused bot takes no new
entries but keeps managing open positions. Every checkpoint also writes a static copy to
`state/dashboard.html`. See `RUN_ON_PC.md`.

**scanner**: watches every Vest market over one websocket and journals candidate setups (extreme
5m/30m/60m/4h candles, prior-day high/low breaks and reclaims, opening-range breaks, opening gaps) with
their +15m/+60m/+4h/+24h outcomes, net of an approximate cost. It places no trades.
```
python scripts/sync_all_vest.py          # once (or daily): fresh 1m caches, ~25 min at 100 req/min
python -m vestbot.scanner                # forever; --minutes N to test; log data/scanner.log
python -m vestbot.scanner --summary      # per-type forward-return summary of the journal
python -m vestbot.scanner --replay       # same detectors over the cached history (data/setup_journal_replay.csv)
```

## How the paper engine works
- **Feed**: one websocket subscribes to `<SYM>@kline_1m` and `<SYM>@depth`. It sends a PING every
  15 s and reconnects with exponential backoff, also after 60 s with no messages. Vest repeats the
  last closed bar as `previous` about once a second. A bar counts as closed the first time it shows
  up as `previous`, and repeats are ignored. A gap (for example after a reconnect) is backfilled
  from REST `/v2/klines`.
- **Warm-up**: fetches the last 3 days of closed 1m bars from REST. When the local cache
  `data/vest/<SYM>_1m.parquet` exists, the engine also reads older context from it (read-only, up to
  16 days), so the daily ATR used by `trend_guard` is available. With API data alone (3 days) the
  trend guard stays off until about 15 days of bars have built up.
- **Strategies** are objects with `on_bar(symbol, df1m) -> list[Signal]`, where Signal has
  side, stop, target, max_minutes, reason and key. `LevelStrategy(cfg, costs)` wraps
  `levels.signals`. It only emits signals whose entry is the bar right after the newest closed bar,
  and dedupes them by (symbol, kind, breach time, level side). Keys are stored in SQLite, so a
  restart never re-fires a signal. `max_cost_r` defaults to 99 in paper mode (no cost filter).
- **Fills**, simulated against the live Vest book:
  - Entry: a market order that walks the asks (buy) or bids (sell) for the full size, plus the taker
    fee from exchangeInfo (crypto and stocks 1 bp, index and commodity 0.25 bp, FX 0.15 bp).
  - TP: a resting limit with maker fee 0. It fills only when the opposite side trades **through** it
    (long: best bid > TP; short: best ask < TP). For R-multiple targets the TP is re-anchored to the
    actual fill.
  - SL: **triggers on mid** (as Vest does), then fills by walking the book, plus the taker fee.
  - Time exit: closes at market after `max_minutes`.
- **Vest rules** (`risk.py`):
  - Static drawdown floor (default 4% below the start), on equity including open PnL at mid,
    checked on every book update. A breach halts all trading, flattens everything, logs loudly and
    persists the halt.
  - Risk per trade: 0.25% of the **starting** balance. Size = risk$ / |entry − stop|, rounded down
    to `sizeDecimals` and capped by funded leverage (1/`fundedInitMarginRatio`).
  - One position per market, plus a cap of one position in the BTC/ETH/SOL/HYPE cluster.
  - Daily stop at −1% of the start (own discipline; set it to 0 to disable).
  - Non-crypto markets are flattened, and blocked from new entries, from Fri 16:00 ET until the
    Sunday reopen.
  - Markets are flattened and blocked during temporary-leverage-limit windows from
    `GET /v3/exchangeInfo/leverageLimits` (with a 2-minute pad), and around the optional static
    event times in `data/events.txt` (one ISO time per line, naive = US/Eastern).
  - No entries while `/v4/market-hours` says the market is closed.
  - The calendar data is refreshed every 10 minutes.
- **Persistence**: `data/paper.db` has the tables `signals`, `trades`, `equity` (one snapshot a
  minute and on every exit), `events` and `meta`.
- **Signal mode**: every new signal prints a ticket and appends it to `data/signals.log`, e.g.
  ```
  2026-12-10 15:11:01Z | SP500-PERP | SELL | MARKET | size 9.6153 (~$67,866) | SL 7071.25 | TP 7032.25 (limit) | max hold 45m | or fade: swept high | paper: filled 9.6153 @ 7058.25
  ```
  The TP on the ticket is estimated from the last close. For R-multiple targets, put the TP at
  2R from your own fill. If `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set, tickets and halts
  are also pushed to Telegram.

## Rate limits
The REST budget is about 200 requests a minute, shared. The client spaces calls 0.32 s apart.
Warm-up costs about 9 requests per symbol (3 days), and the engine then makes a few calendar calls
every 10 minutes. Live data comes over a single websocket. The scanner uses about 60 REST requests at
start-up (one per market when the caches are fresh) and then only gap backfills, at most 60 a minute;
`scripts/sync_all_vest.py` runs at 100 a minute by default (`--rpm`).
