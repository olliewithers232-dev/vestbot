# trend_multi: cross-asset trend following on Vest perps

Code: `vestbot/strats/trend_multi.py` (`python -m vestbot.strats.trend_multi` regenerates
`data/results_trend_multi.csv`). Dev data only (2025-01-01 .. 2026-06-30) via `vestbot.research_common`.
IS = 2025, OOS = 2026H1.

## Hypotheses and sources
- Time-series momentum: a market's own past return predicts its next return, across equity
  indices, commodities, FX and bonds (Moskowitz, Ooi & Pedersen 2012, "Time series momentum", JFE;
  Hurst, Ooi & Pedersen 2017, "A century of evidence on trend-following investing"). Trend
  following has a low hit rate and a high payoff ratio, and holds for days to weeks, so Vest's costs
  are small relative to wide ATR stops (medians here 100–900 bp, costs ≤ 0.05R).
- Channel breakouts (Donchian / Turtle rules) are the classic trend-entry rule.
- Range-expansion (volatility breakout) bars continue in their direction (Crabel-style "range expansion").

## Method (all fixed before results)
- Decisions on the CLOSE of 1h/4h bars built from 1m bars (UTC-aligned); entry at the next 1m open.
  ATR = Wilder ATR(20) of the same timeframe. Initial stop = close ∓ k·ATR (a normal Vest SL).
- Non-stop exits are market exits at the close of the bar where the exit decision is made
  (encoded as per-signal `max_bars` for the shared simulator).
- Non-crypto: no entries in the last 4h before Friday 16:00 NY; every position closed by 15:59 NY Friday.
- One position per market (the simulator skips signals while a trade is open).
- Portfolio: all available markets with the same config; trades merged in exit-time order.
  `maxDD_R` = closed-trade drawdown; `maxDD_R_mtm` = drawdown incl. open PnL on an hourly grid using
  every open position's WORST price in each hour (conservative). `risk_pct_for_2pct_dd` = 2% /
  max(maxDD_R, maxDD_R_mtm) = largest risk per trade (% of equity) that kept the historical DD under 2%.
  Portfolio gate: n ≥ 100, avgR > 0 in IS and OOS, > 0 at 2x costs, edge vs random > 0.1R
  (random = trade-weighted per-market random-direction baselines), plus neighbourhood ≥ 70%.
- Neighbours = configs of the same idea (same market or the portfolio) differing in exactly one grid
  axis ((fast, slow) is one axis; donchian `exit` fixes its target).

## Grids (44 configs × markets)
- A `donchian` (16): tf {1h, 4h} × N {20, 55} × stop {2, 3} ATR × exit {trail = close beyond the
  opposite N/2 channel, tgt3 = 3R target}; max hold 10 days. Entry on a fresh close beyond the prior
  N-bar high/low.
- B `ema_cross` (12): tf {1h, 4h} × (fast, slow) {(20, 80), (50, 200)} × stop {2, 3, 4} ATR; exit on
  the opposite cross; max hold 20 days. Entry on a cross; non-crypto also re-enter on the first bar of
  the week if the trend state persisted over the weekend lock.
- C `volbreak` (16): tf {1h, 4h} × m {1.5, 2.0} (TR > m × prior ATR, close in the outer 25% of the bar,
  in the bar's direction) × stop {1.5, 2.5} ATR × target {2R, 4R}; max hold 5 days.

RESULTS_PLACEHOLDER
