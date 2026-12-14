# fx_metals family (EURUSD, GBPUSD, USDJPY, GOLD, SILVER, WTI)

Code: `vestbot/strats/fx_metals.py` (run `python -m vestbot.strats.fx_metals`). Results: `data/results_fx_metals.csv`.
Data: Dukascopy BID 1m via `vestbot.research_common`, dev period 2025-01-01 to 2026-06-30 only (IS = 2025, OOS = 2026H1).
Vest lists JPY-USD, the inverse of USDJPY. A USDJPY long equals a JPY-USD short, and R results carry over to first order.

## Hypotheses and grids (fixed before any FX/metals result was seen)
Stop floors: FX 15 bp, commodities 30 bp. All trades are intraday, flat by Fri 15:50 NY, and no entries fall in the 21:00–22:00 UTC rollover.

1. **asia_mr**: Tokyo-range (00–06 UTC) mean reversion. From 06:00 UTC until `win_end`, fade the first 5m close beyond the range by ext×width. TP = range mid, SL = max(stop_w×width, floor), time exit 12:00 UTC. Evidence: Osler (2000, FRBNY EPR) found that published S/R levels bounce 60.8% vs 56.2% for random levels, so any edge is small. Grid: ext {0, .25, .5} × stop_w {.5, 1, 1.5} × win_end {8, 10} UTC = 18. All 6 markets.
2. **london_bo**: London-open breakout of the 00:00 UTC→08:00 London range. Take the first 5m close beyond the range within `hours` and go with it. SL = max(stop_k×ATR14(daily), floor), TP = target_r, time exit 16:30 London. The random-direction baseline doubles as the fade comparison. Grid: hours {1, 3} × stop_k {.2, .35, .5} × target_r {1, 2, 3} = 18. All 6 markets.
3. **round_num**: FX big-figure (00) and half-figure (50) levels, fresh (untouched for 240 min). `fade` sells or buys the first touch with the stop beyond the level, per Osler 2000/2003: take-profit orders cluster AT round numbers. `break` follows the first 1m close through the level, per Osler 2005: stop-losses cluster just beyond them, which causes cascades. Time exit is 240 min. Grid: halves {no, yes} × mode {fade, break} × stop_bp {15, 25} × target_r {1, 2} = 16. FX only.
4. **intraday_mom**: intraday time-series momentum. The sign of the return from the 17:00 NY roll to the decision time is traded until exit, skipping days with |ret| < min_k×ATR. Sources: Gao, Han, Li & Zhou 2018 (JFE, SPY); Elaut, Frömmel & Lampaert 2018 (JFM, FX); Wen et al. 2021 (crude oil). This idea also covers the gold NY-open/COMEX-session question. Grid: dec {09:30, 10:30 NY} × exit {13:30, 16:00 NY} × stop_k {.3, .5} × min_k {0, .3} = 16. All 6 markets.
5. **tod_drift**: FX time-of-day effect. Currencies depreciate during their home trading hours (Ranaldo 2009, JBF; Breedon & Ranaldo 2013, JMCB). Positions: EUR/GBP pairs short 08–13 London (home) and long 12–16 NY (US-only hours, USD weak); USDJPY long 00–06 UTC (Tokyo) and short 12–16 NY. Exits are on time, with a wide stop. Grid: session {home, us} × stop_bp {15, 25, 40} × delay_h {0, 1} = 12. FX only.

Gate: `RC.passes` (n ≥ 100, or ≥ 60 flagged; IS > 0; OOS > 0; 2× cost > 0; edge vs random > 0.1R), and ≥ 70% of one-step grid neighbours (same idea and market) net-positive.

## Results so far (PARTIAL: only GBPUSD had downloaded when this run was handed back)
GBPUSD: all 80 configs fail. Gross avgR is about 0 everywhere (−0.12 to +0.12), net avgR is negative in IS for every config, and the best edge_vs_random is 0.096 (<0.1). No config passes, so FINALISTS = [].
- asia_mr: net −0.02 to −0.32R. Fading the Tokyo range does not beat random even with wide stops.
- london_bo: net −0.01 to −0.15R, edge vs random ≤ 0.05. Breakout and fade (the random baseline) are both about 0.
- round_num: fade −0.06 to −0.18R (worse than random). break is about random.
- intraday_mom: the 09:30→16:00 NY configs are OOS-positive (+0.07 to +0.16) but IS-negative, so they are not stable.
- tod_drift (Ranaldo): −0.03 to −0.24R. No home-hours depreciation effect shows in 2025–26.
TODO: EURUSD, USDJPY, GOLD, SILVER and WTI were still downloading. Run `python -m vestbot.strats.fx_metals all` once they exist. It rewrites the CSV with all markets and neighbourhood checks.
