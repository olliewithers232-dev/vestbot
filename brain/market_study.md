# Market behaviour map (2026-12-14, market-behaviour researcher)

Question: across all 58 Vest perps, where do prices PERSIST vs REVERT, at what horizon is a market even
tradable after Vest's costs, and does any structure survive costs? Then: candidate strategies and the
honest $100/day arithmetic.

Code: `vestbot/market_study.py` (map), `vestbot/strats/market_map.py` (candidates),
`vestbot/scanner.py` (live setup journal), `scripts/sync_all_vest.py` (data).
Outputs: `data/market_profile.csv` (one row per market x source: vest / proxy_dev / proxy_2025 /
proxy_2026H1), `data/market_hourly.csv`, `data/market_sessions.csv`, `data/market_bigmove.csv`,
`data/market_open_dynamics.csv`, `data/market_corr.csv`, `data/market_leadlag.csv`,
`data/market_session_vr_proxy.csv`, `data/results_market_map.csv`, `data/setup_journal_replay.csv`.

## Data
- **Vest 1m, all 58 markets**: 2026-11-13 → 2026-12-14 20:08 UTC (ANT from 11-19), 28.5k–43.9k bars
  each (Vest keeps ~4 weeks). Stocks/index/FX/commodities quote 24/5 on Vest; stock perps report volume 0.
- **Costs measured for all 58** (WS order book, 15 min in the US session 19:50–20:05 UTC for the 42 new
  ones, ~2 h for the 16 earlier ones). `cost_rt_bp` = $10k round trip walking the book from mid
  (incl. the spread) + 2 × taker fee. Overnight stock spreads are probably wider (not measured).
- **Proxy (dev only, ≤ 2026-06-30)**: Binance BTC/ETH/SOL, Dukascopy SPX/NDX/DJ30/RUS2000/GOLD/SILVER/
  WTI/EURUSD/GBPUSD/USDJPY, split 2025 vs 2026H1. Holdout (Jul–Nov 2026) NOT loaded.
- **Regime warning**: the Vest window is 1.6–2.5× more volatile than the dev average (NDX 60m range
  56 bp vs 25 bp; BTC 92 bp vs 51 bp), so Vest-window cost ratios are flattering.

Method: returns are close-to-close log returns between adjacent clock bins; "typical" = trailing
median |move| for the same UTC hour over the prior 20 days (no lookahead); after-large-move effects are
de-meaned (the sample drift is removed) with t-stats clustered by day. Sessions are in NY time
(asia 18–03, london 03–09:30, us 09:30–16, late 16–18).

## 1. Costs vs typical move: what is tradable at which horizon
Round trip (bp): EUR 1.0, CHF 1.2, CAD 1.35, GBP 1.4, **NDX 1.44**, AUD 1.45, NZD 1.7, YM 1.7,
**SPX 1.9**, RTY 2.4, GC 2.4, **BTC 3.05, ETH 3.3**, JPY 3.5, AAPL 3.8, HYPE 3.9, AMZN 4.4, GOOGL 4.6,
MSFT 4.8, SPY 5.6, CL 5.6, QQQ 5.7, IWM 5.9, SI 6.3, NVDA 7.5, SOL 7.6, TSLA 9.9 … MSTR 20.5, CRWV 21.2,
NBIS 22.3, ASTS 31.7, COIN 33.6, IREN 51.7, HIMS 52.1.
- **SPY/QQQ/IWM cost 3–4× the index perps for the same exposure** (SPY 5.6 vs SPX 1.9; QQQ 5.7 vs NDX
  1.44; IWM 5.9 vs RTY 2.4). Always use SPX/NDX/RTY/YM.
- Cost / median range (Vest window): ≤ 10% already at **5m only for NDX** (0.093); at **15m** for
  HYPE, BTC, ETH, SNDK, GC, MU; at **60m** for SPX, YM, RTY, SOL, SI, CL, NVDA, GOOGL, AMZN, AMD, MSFT
  and most large stocks; at **4h** for FX majors, AAPL, META, QQQ, SPY, IWM, PLTR, TSLA, MSTR, COIN-like
  names only barely. **Not tradable even at 4h**: LLY, NG, NFLX, IREN, COIN, COST, JPY, HIMS.
- On the calmer proxy period the horizons double: SPX 60–240m, NDX/BTC 60m, ETH 15m, EURUSD 60–240m,
  GBPUSD 240m, USDJPY never.
- Lowest cost/60m range (best "cost efficiency"): NDX 0.026, HYPE 0.028, BTC 0.033, ETH 0.035,
  SNDK 0.042, GC 0.047, MU 0.048, SPX 0.062.

## 2. Serial dependence: persist vs revert
- **Everything is close to a random walk.** |lag-1 autocorrelation| < 0.05 for nearly every market and
  horizon (1/5/15/60/240m), Vest and proxy.
- **Short-horizon reversal is universal but tiny**: 15m ac is negative for **56/58 Vest markets**
  (median −0.034) and **13/13 proxy markets** (−0.007 to −0.042, both halves); VR(60m vs 5m) < 1 for
  53/58 Vest markets (median 0.89). The P&L of "fade the last 15m bar" is ≤ 0.5 bp per trade
  (best: BTC −0.35 bp, t = −3.3) against 1–8 bp costs → **10× too small to trade with market orders**.
  (Only passive liquidity provision could harvest it, and F9 showed limit entries get adversely selected.)
- **4h**: index perps trend at 4h (VR240 1.20–1.30 for SPX/NDX/DJ30, both 2025 and 2026H1); crypto and
  FX revert (VR240 0.83–0.96). By session (proxy): London hours revert (VR 0.65–0.94 for indices, BTC,
  FX); the US cash session trended in 2025 (VR 1.17–1.45 SPX/NDX/ETH/SOL) but NOT in 2026H1 (0.91–1.01)
  → not stable.
- Index cash-session structure (proxy, 369 days): **the last 30 min reverses the 09:30–15:30 move**
  (follow P&L SPX −2.3 bp t −2.0, DJ30 −2.5 t −2.5, RUS2000 −3.0 t −2.3, NDX −2.4 t −1.7; same sign in
  both halves) — the old "last-half-hour momentum" is now reversal, but ~2 bp ≈ the 1.9 bp cost.
  First 30 min → rest of day: corr +0.15 in 2025, ~0 in 2026. Overnight gap → day: fade in 2025
  (corr −0.15), decayed in 2026 (same as F21).

## 3. After large moves (> 2–3× typical)
Proxy dev, de-meaned, day-clustered t (data/market_bigmove.csv):
- **Crypto up-candles continue, down-candles don't** (the known cascade asymmetry): ETH 60m up-move
  ≥3× typical → +7.8 bp after 60m (t 2.3), +14.8 bp after 4h (t 1.9); BTC/SOL weaker/mixed.
  Crypto 15m DOWN spikes partly bounce at 60m (BTC +2.6 bp t 2.1, SOL +6.6) but the bracketed
  dip-buy test is negative gross (H1 below), consistent with F28.
- **Non-crypto down-spikes bounce; up-spikes drift on**: after a 15m spike ≥3× typical, indices drift
  UP relative to normal over 4h in both directions (NDX: after down +5.6 bp, after up +3.9 bp; SPX
  +2.9/+2.2; same sign in 2025 and 2026H1, |t| 1–1.7). EURUSD 15m down-spikes bounce +2.3 bp over 4h
  (t 2.4, both halves). That's a long bias after volatility (liquidity-provision / bull-regime), worth
  +0.03–0.10R gross in the bracket tests, i.e. below costs.
- Vest window, pooled over the 58 markets (scanner replay, 16.5k events, 4 weeks, not de-meaned):
  stock 5m extremes revert (−0.8 typical moves at 60m, t −2.6) but costs are 12 bp vs an 8 bp move;
  crypto 30m extremes continue (+16 bp at 60m, t 1.5); stock and index opening-range UP breaks failed
  hard (−69 bp / −34 bp at 60m, t −2.5) and down breaks worked → a bearish month, i.e. regime, not edge.
  With ~58 markets × ~30 tests, single-market |t| ≈ 2 hits on 4 weeks of data are expected by chance.

## 4. Sessions
- Range peaks at the US open: 14–15 UTC for indices/stocks (NDX 15m range 55 bp at 15 UTC vs 21 bp at
  04–06 UTC; SPX 36 vs 10), crypto peaks 15 UTC (1.8–1.9× the median hour). Gold also peaks at 01 UTC
  (Asia open). FX peaks 07–08 and 13–15 UTC.
- Crypto weekends: 0.59–0.73× the weekday 15m range on proxy data, with more negative 15m ac
  (BTC −0.055 vs −0.024); in the (high-vol) Vest window weekends were 0.89–0.96× weekdays.
- Session-level reversal/trend: see §2 (London reverts, US-session trend unstable).

## 5. Co-movement (Vest 15m returns, US cash hours)
- Near-duplicates: RTY–IWM 1.00, SPX–SPY 0.99, NDX–QQQ 0.99, CL–BZ 0.95, NDX–SPX 0.96.
- Clusters: **semis** SMH/SKHY/EWY/MU/TSM/NVDA/AMD/INTC 0.79–0.93; **crypto** BTC–ETH 0.90, ETH–SOL
  0.89, MSTR–BTC/ETH 0.77–0.78, COIN–MSTR 0.79, COIN–BTC 0.70, HOOD–COIN 0.76; **AI infra**
  CRWV–NBIS 0.88, IREN 0.79–0.81, ASTS 0.63–0.68; **metals** GC–SI 0.90, PL 0.81–0.86, HG 0.70–0.80;
  **FX** EUR–GBP 0.88, AUD–NZD 0.90, CHF–EUR 0.85; BTC–NDX 0.55.
- Idiosyncratic (corr < 0.5 to everything): COST, LLY, NG, NFLX, ANT.
- **No lead-lag at 1m** on Vest: BTC→COIN/MSTR/HOOD/IREN and NDX→megacaps/QQQ/SMH, |corr| ≤ 0.04 at
  lags 1–5 min. Nothing to exploit (and exploiting venue lags is banned anyway).
- Practical consequence: positions in the same cluster are ONE bet for drawdown purposes.

## 6. Ranking: exploitable structure after costs
No market has an UNCONDITIONAL serial-dependence effect bigger than its round-trip cost. Ranked by the
best conditional effect that has the same sign in 2025 and 2026H1, relative to cost:
1. **ETH (then BTC, SOL)**: big-candle continuation at 30m–4h (cascade family; ~+0.1R net, known; the
   4h variant H3 below adds a weak, unconfirmed +0.02–0.1R).
2. **NDX / SPX / RTY perps**: post-spike long bias and last-30-min reversal: gross ≈ 1× cost → net ≈ 0.
3. **EURUSD**: down-spike bounce 2.3 bp vs 1.0 bp cost → net ≈ 0 with a 10 bp stop.
4. **Gold**: 60m reversal (ac60 −0.036, follow −0.7 bp) < cost.
5. Everything else, including all 36 single stocks: noise, and most stocks cost 4–50 bp per round trip.
Cheapest to trade if a real signal appears: NDX, SPX, YM, EUR, GBP, BTC, ETH, gold.

## 7. Candidates (dev data only, grids fixed in advance, `vestbot/strats/market_map.py`)
All 276 configs are in data/results_market_map.csv. Stops ≥ 15 bp (index), 20 (commodity), 10 (FX),
40 (crypto); 3R target; non-crypto flat from Fri 11:30 NY.

| # | Hypothesis (rule) | Configs | Pass | Result |
|---|---|---|---|---|
| H1 | spike_dip: 15m down-move ≥ k·typ (k 3/4) → LONG next bar, stop 1/1.5× typical 60m range, hold 60/240m; 13 markets | 104 | 0 | gross +0.03–0.10R on index/FX/metals, NEGATIVE on crypto; net −0.01 to −0.12R; 4/104 positive in both halves (RUS2000×2, SILVER, EURUSD), none at 2× cost |
| H2 | spike_up: same on up-moves → LONG (continuation) | 104 | 0 | gross 0 to +0.07R, net −0.02 to −0.13R; 0/104 positive in both halves |
| H3 | c4h_mom: crypto 4h bar with \|r\| ≥ k·median \|r240\| → follow 4h, stop 1/1.5× median 4h range | 36 | 1 | **ETH k=2, stop 1×, both sides: n 699 (1.3/day), IS +0.143, OOS +0.038, 2× cost +0.089, random −0.005, maxDD 10.8R**. k=2 is positive in both halves for BTC/ETH/SOL (6/6 both-side configs, avg +0.04R); 75% of trades don't overlap cascade_fast and still make +0.02–0.07R. But BTC/ETH profits come from SHORTS (2025–26 crypto downtrend), k=0/1 are ≈ 0 → fragile |
| H4 | last30_rev: index, fade 09:30–15:30 move at 15:30, exit 16:00, stop 0.5/1× median day move | 16 | 0 | gross +0.04–0.11R, net −0.06 to +0.02R, never > 0 at 2× cost |
| H5 | first30_mom: index, follow 09:30–10:00 move until 15:55 | 16 | 0 | net −0.19 to +0.02R |

Random-direction baselines run at −0.04 to −0.13R: on Vest even 20–60 bp index stops cost ~0.1R per
trade, which is about the size of every effect found. **1 pass in 276 configs is what chance alone
produces; no new strategy is confirmed.** H3 (ETH 4h) is the only one worth forward data: the scanner
logs it as `extreme_240m` (K = 2) so it accumulates out-of-sample events from today.

## 8. What $100/day needs (static drawdown, honest arithmetic)
$/day = trades/day × edge (R) × risk per trade ($); risk per trade = buffer / buffer-in-R, buffer =
4% of the account. A strategy with ~+0.1R/trade has 10–20R drawdowns (cascade: dev maxDD 10.3R,
losing streak 8), so the buffer must hold ≥ 20R.

| edge/trade | trades/day | buffer | P(breach within 1 yr)* | funded size for $100/day | risk/trade |
|---|---|---|---|---|---|
| 0.05R | 2 | 20R | 22% | $500k | $1,000 |
| 0.10R | 1 | 20R | 5% | $500k | $1,000 |
| 0.10R | 2 | 20R | 6% | $250k | $500 |
| 0.10R | 4 | 20R | 7% | $125k | $250 |
| 0.20R | 2 | 20R | ~0% | $125k | $250 |
*Monte Carlo with independent ±R trades (1.5R winners); real signals cluster, so true breach odds are
higher. 10R buffers breach 25–50% of the time.

- Today's only verified edge (cascade_fast BTC+ETH longs: ~0.7 trades/day × ~+0.11R) needs ~$1,300
  risk/trade → ~$26k of buffer → **~$650k funded** for $100/day; one $100k account (4% = $4k buffer,
  $200 risk at 20R) yields ≈ **$15/day**.
- Even if H3 were real (+0.1R, 1.3/day) and stacked on cascade (≈ 0.2R/day combined), $100/day needs
  ≈ $500 risk → ≈ $250k funded (2–3 × $100k accounts trading the same signals, which breach together).
- **No candidate gets near $100/day on a single funded account.** The binding constraint is edge ×
  frequency, not sizing: to do it on a $50k account at 20R buffer ($100 risk) would take ~10 trades/day
  at +0.1R net, and nothing found trades that often with that edge after Vest's costs.

## 9. Live setup scanner (fresh out-of-sample data)
`python -m vestbot.scanner` — one WS connection, 58 × `@kline_1m` + 58 × `@depth` (spread at event time);
REST only for warm-up (1 request/market when data/vest caches are fresh) and gap backfills, throttled
to ≤ 60/min. Appends to **data/setup_journal.csv** (types: extreme_5m/30m/60m/240m, pdh/pdl break and
reclaim, orb_up/down, gap_open, reopen_gap; size vs typical, typical bp, spread, cost) and fills
fwd15/60/240/1440 in bp, in typical units and net of cost as the horizons pass (restarts resume
pending fills). Log: data/scanner.log. `--replay` runs the same detectors over the cached history
(data/setup_journal_replay.csv); `--summary` prints per-type means. Keep the cache fresh with
`python scripts/sync_all_vest.py` (~25 min for all 58 at 100 req/min). Expect ~500 events/day.
To integrate: add `python -m vestbot.scanner` as a supervised process (restart on exit); review the
journal monthly by type × class, and only promote a setup that is net-positive at +60m/+4h over ≥ 100
fresh events.
