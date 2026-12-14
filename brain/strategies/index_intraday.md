# index_intraday: session-timing effects on index perps

Code: `vestbot/strats/index_intraday.py` (`python3 -m vestbot.strats.index_intraday` regenerates everything).
Results: `data/results_index_intraday.csv` (every config x market; 69 configs per market).
Data: dev only (2025-01-01 to 2026-06-30) through `vestbot.research_common`. IS = 2025, OOS = 2026H1.
Markets: __MARKETS__

## Common rules (fixed before any result)
- RTH 09:30-16:00 NY. Days with < 370 RTH bars (half days, holes) and the day after them are skipped.
- ATR = 14-day mean RTH true range, shifted one day. Stops are ATR multiples or opening-range structure.
- Every trade's stop must be >= 20bp (`min_risk_bp=20`, all ideas), so costs are ~0.1R or less (median stops 30-230bp).
- One trade per day per market, flat by the 15:59 close, except `overnight` (Mon-Thu nights only, so always flat before the Friday lock).
- Hold-to-close configs use target_r = 100 (never hit). Entries are at the open of the bar after the decision.
- Neighbourhood: same idea and market, exactly one parameter different (adjacent value for numeric grids).
  Gap `mode` (go vs fill) is NOT a neighbour axis: they are mirror-image trades. (My first run did count them as neighbours. I fixed that definitional bug after seeing results; it is reported here so you know.)
  `nbr_pos_frac` = share of neighbours with net avgR > 0 (protocol wording); `nbr_pos_frac_strict` = share with avgR > 0 in BOTH IS and OOS.

## Hypotheses and grids
| # | idea | source | grid (configs) |
|---|---|---|---|
| 1 | `last30`: the sign of a predictor return sets the trade from 15:30 to the 16:00 close | Gao, Han, Li & Zhou (2018, JFE), "Market intraday momentum" | predictor {fh30 = open to 10:00, onfh30 = prev close to 10:00, r12 = 15:00-15:30} x stop {0.3, 0.5} ATR x min abs(pred) {0, 0.25 ATR} (12) |
| 2 | `fh_close`: first-hour direction, enter 10:30, hold to the close | first-hour variant of the same intraday-momentum literature | predictor {fh60, onfh60} x stop {0.5, 0.75, 1.0} ATR x exit {2R, close} (12) |
| 3 | `orb`: first 1m close outside the 30/60-min opening range before 12:00, WIDE structure stop | Crabel; Zarattini & Aziz ORB (with wide stops, unlike F10) | OR {30, 60} x stop {opposite side, OR mid} x exit {2R, 3R, close} (12) |
| 4 | `gap`: abs(gap) = abs(09:30 open - prev close)/ATR >= g. Go = trade with the gap, fill = fade it. Enter at the 09:31 open | overnight-intraday reversal: Branch & Ma (2012); Berkman, Koch, Tuttle & Zhang (2012); Lou, Polk & Skouras (2019) | g {0.15, 0.3, 0.5} x {go, fill} x stop {0.4, 0.7} ATR x exit {close, target: 2R for go, prev close for fill} (24) |
| 5 | `overnight`: long at the 15:59 open, out at the next 09:30 open, Mon-Thu | Cliff, Cooper & Gulen (2008); Kelly & Clark (2011) | stop {0.5, 1.0, 1.5} ATR x filter {all, RTH down day, RTH up day} (9) |

Day-of-week and turn-of-month filters were NOT tested (nothing passed that a filter could sensibly be added to, and I didn't want extra degrees of freedom).

## Results (median over each idea's configs; full table in the CSV)
__SUMMARY__

### Configs passing RC.passes (min_n = 60, the 1-trade/day flag)
__PASSING__

## Reading
- **Gao et al. last-half-hour momentum: dead here.** Gross ~0 on SPX and NDX for every predictor. Net -0.03 to -0.12R. The 2018 paper's sample (1993-2013, SPY) doesn't carry over to 2025-26 on a perp with costs.
- **First-hour direction into the close: about zero gross** (-0.09 to +0.03R), negative net in nearly every config.
- **Wide-stop ORB: gross +0.00 to +0.14R, net mostly negative, IS and OOS disagree.** Same picture as the mql5 replication cited in research_strategy.md. Not tradeable.
- **Overnight drift: gross about +0.01R per night with 0.5-1.5 ATR stops.** That's a positive but tiny drift, about the size of costs. Net about 0, and no edge vs random. Not tradeable at R scale. Vest funding (not modelled) would make it worse.
- **Gap-and-go loses in every config** (net -0.1 to -0.3R). Its mirror, **gap-fill**, is the only thing with a signal: fading opening gaps of >= 0.5 ATR and holding to the close.
  It's positive in IS and OOS on SPX and NDX, survives 2x costs, and beats random by 0.13-0.21R. Smaller gaps (0.15, 0.3 ATR) are positive in IS but about 0 or negative in OOS.

## Gap-fill diagnostics (g = 0.5, dev data only; no parameter was changed after these)
- n = 85 (SPX) / 95 (NDX) trades in 18 months, about 5 a month. SPX and NDX trade on the same days (76 shared days, trade-R correlation 0.94), so this is ONE finding on about 100 independent days, not two.
- Both sides work. Fading gap-ups (shorts, in a rising market) gives +0.17 to +0.34R and fading gap-downs gives +0.07 to +0.24R (k = 0.7: both clearly positive). So it isn't just beta.
- Without Mar-May 2025 (tariff shock): avgR is about unchanged (SPX k0.7/close 0.18, NDX 0.21). Monthly P&L isn't driven by one month.
- Bootstrap 5th percentile of mean R: SPX k0.7/close +0.009, NDX k0.7/close +0.086, NDX k0.4/close +0.011, the target-exit versions -0.05 to +0.06. Statistically marginal.
- Exit mix (k = 0.7, close): ~85% of trades end at the 15:59 time exit, ~15% are stopped. It's a "drift back over the day" trade, not a quick fill.
__DJRUT__

## Finalists
__FINALISTS__

## Caveats
- n < 100 per market (85-95). It qualifies only under the >= 60, 1-trade/day flag. The SPX and NDX results are the same days, so the effective sample is about 100 days. The 2026H1 OOS is only 34-38 trades.
- OOS avgR (+0.07 to +0.11R) is about a third of IS (+0.23 to +0.33R). Expect decay.
- 5 ideas x 69 configs x 2-4 markets were tested. Gap-fill at g = 0.5 is the best corner of one idea. Multiple-testing haircut: with ~140+ configs, one cluster of 6 passing configs on two near-identical markets is suggestive, not proof. The holdout (Jul-Dec 2026) is the real test.
- The entry is a market order at 09:31 NY. Vest spreads and slippage right after the cash open may be worse than the cost model (2x stress still positive: +0.07 to +0.21R).
- Dukascopy BID is a proxy. "Previous close" = Duka's 15:59 bar close, which Vest's mark may differ from by a few bp. Gap size is in ATR units, so a few bp don't matter much.
- Signal-mode execution is simple: at 09:31 NY, if abs(open - prev close) >= 0.5 x ATR14, market-enter against the gap with SL = entry +- 0.7 x ATR (or 0.4), no TP (or TP at the prior close), and flatten at 15:59. Days with CPI/NFP/FOMC at 08:30 produce many of the big gaps. Vest cuts leverage around them, so check that the size is still allowed.
