# Liquidity-Sweep Reversal: Strategy Research and Spec

Status: research spec for the paper-trading build. Researched 2026-12-14.
Scope: intraday sweep-and-reclaim reversals on perps (BTC/ETH/SOL, index, FX, gold). Base data is 1m OHLCV. Trades last minutes. Targets are at least 2R. The account has a static ~4% max drawdown.

---

## 0. Key conclusions (read first)

1. **No credible public evidence shows a large net edge.** The best data (Osler, NY Fed) shows that known levels cause a reversal slightly more often than random levels: **60.8% vs 56.2%** at 15 min in FX. Crypto shows real short-horizon reversal after taker-driven pushes, but the gross edge is about 1.3 bp against about 5 bp of costs (arXiv 2608.21888). The idea is plausible, but any edge is small. **Every variant must beat a random/naive baseline after costs.**
2. **The tradable form is the asymmetric one:** a tight stop just beyond the sweep extreme and a target of at least 2R. That only works if **costs stay small relative to the stop**. Enforce a cost floor on stop distance (§1.7). Without it, the backtest will look great and the live results will not.
3. **A raw break of a level is not a signal.** In ES/NQ, prior-day high/low breaks closed back inside only 36.7% of the time. Shallow, quickly rejected sweeps did much better (small sample, §2). So require a **reclaim close**, cap sweep **depth**, and skip **gap-through** levels.
4. **Fades fail on trend days, deep sweeps, news and liquidation cascades** (Osler cascades; Zarattini noise-area momentum; liquidation-cascade study). Filters for these come first; extra entry tricks come second.
5. **Risk per trade 0.25% of equity.** At a 35–40% win rate, a losing streak of about 11 is expected over 500 trades (≈2.75% DD), which fits inside the 4% limit with little room to spare. 0.5% risk does **not** fit.

---

## 1. Shared definitions (one engine, variants are configs)

All times are UTC internally. Session windows are defined in local time (Europe/London, America/New_York) and converted per date, so DST is handled.

### 1.1 Units
- `A` = ATR(14) on **closed 5m bars**, read at the last closed 5m bar before the decision. It is the unit for all distance thresholds.
- `D` = ATR(14) on closed daily bars (day boundary as in §1.2). Used for regime filters.
- `tick` = instrument tick size. Every distance is `max(param*A, 2*tick)`.

### 1.2 Day and session boundaries
| Market | "Day" for PDH/PDL | Asia window | London window | NY window | Cash open |
|---|---|---|---|---|---|
| Crypto perps | 00:00–24:00 UTC | 00:00–06:00 UTC | 07:00–10:00 London | 08:30–11:30 NY | 09:30 NY (used for OR) |
| Index perps | RTH 09:30–16:00 NY prior session | n/a | n/a | 09:30–11:30 NY | 09:30 NY |
| FX / gold perps | 17:00 NY roll | 19:00–00:00 NY | 02:00–05:00 NY | 08:00–11:00 NY | n/a |

### 1.3 Level object
`Level{price, side ∈ {BUY_SIDE (above price), SELL_SIDE (below)}, type, known_at, expires_at, consumed=false}`
- `known_at` is the timestamp when the level becomes knowable. For example, the Asia high is knowable at Asia end, and a fractal high at its confirmation bar (pivot bar + n). **A level cannot be used before `known_at`.**
- A level is **consumed** after its first sweep event, whether or not it was traded. One trade per level.
- A level is **invalid if gap-through**: price was already beyond it when the trading window opened (Tradeify: such levels closed back inside only 22.7% of the time).

### 1.4 Sweep (long case, SELL_SIDE level L; shorts mirror)
- Breach starts at the first closed 1m bar with `low < L - max(1 tick, 0.02A)`.
- `sweep_low` = lowest low from the breach bar up to now.
- **Depth** `= L - sweep_low`. The setup is **void** if depth exceeds `kmax*A` at any time before entry. Deep sweeps mean acceptance or a stop cascade.
- **Reclaim**: a 1m bar **closes** `> L` within `R` bars of the breach bar (breach bar counts as 1).
- Optional **rejection quality**: the reclaim bar closes in the top third of its range, `(close-low)/(high-low) ≥ 0.67`.
- Optional **displacement**: the reclaim bar body is at least `0.5A`, **or** reclaim-bar volume is at least 1.5× the median volume of the prior 30 1m bars.

### 1.5 Entry modes
- `E_MKT`: market order at the **open of the bar after** the reclaim close. Taker fee and slippage apply.
- `E_RETEST`: limit at `L` (or `L + 0.1A`), valid for `N_exp = 10` bars. Cancel it if the target-equivalent price (entry + 2R) trades first, or if `sweep_low` is broken.
- `E_FVG`: see V5.

### 1.6 Stop, target and time exit
- Stop = `sweep_low - buf`, where `buf = max(2 tick, 0.1A)`. Fixed for the life of the trade unless a variant says otherwise.
- `risk = entry - stop`. **Skip** the trade if `risk > 1.5A` (stop too wide for minute trades) or if it fails the cost floor (§1.7).
- Target = `entry + T*risk`, with `T ∈ {2, 3}`. Alternative `T_LIQ`: the nearest opposing level (e.g. the other side of the Asia range or OR), used only if it is at least 2R away. Otherwise skip.
- Time exit: market close after `H` minutes if neither stop nor target has hit.
- Optional, **tested only after the grid is frozen**: move the stop to breakeven plus costs at +1R. This is one on/off flag and is not part of the grid.

### 1.7 Cost floor (mandatory)
`rt_cost` = entry fee + exit fee + expected slippage, as a price distance (§4.1).
Require `risk ≥ rt_cost / 0.10`, so costs are at most **0.10R** per trade. Report the share of signals skipped by this rule.
Break-even win rate with target T and cost c (in R) is `(1 + c) / (T + 1)`: 36.7% at 2R with c=0.10, and 27.5% at 3R.

### 1.8 Global filters (on in all variants)
- **News blackout**: no new entries from 5 min before to 30 min after high-impact US events (CPI, NFP, FOMC statement and presser, PCE, GDP), plus ECB/BoE decisions for FX and gold. This also applies to crypto, which reacts to US macro.
- **Cascade/shock guard**: if any closed 1m bar has range above `4A`, stand down 30 min for that symbol. Crypto liquidation cascades show no consistent early warning (arXiv 2607.27070), so do not fade them.
- **Trend-day guard**: skip a fade if today's range already extends beyond `1.0*D` **in the sweep direction** from the day's open. This is the regime where breakouts persist (Zarattini et al. noise area).
- Positions: at most 1 open per symbol. BTC/ETH/SOL are one correlated cluster with at most 1 open at a time. At most 3 entries per symbol per day. Daily stop is -1.0% equity (4 losses at 0.25%).
- Funding: do not hold through a funding timestamp if it is less than 2 min away at entry. Otherwise charge funding in the backtest.

---

## 2. Rule variants

Each variant has defaults and a small grid. The **total grid is 72 configs**, kept small to limit overfitting. Parameters that are not listed are fixed at the §1 defaults. Run every variant on longs and shorts separately as well. Crypto reverts more strongly after down moves (Corbet & Katsiampa 2018), so longs may differ from shorts.

### V1: Asian-range sweep at London or NY open
- **Levels**: Asia high (BUY_SIDE) and Asia low (SELL_SIDE). `known_at` = Asia end.
- **Precondition**: Asia width / D within [0.15, 0.60]. A too-tight range sweeps both sides; a too-wide range means the move already happened.
- **Window**: London and NY windows (§1.2). Only the first breach of each side counts.
- **Trigger**: sweep and reclaim (§1.4). Defaults `kmax=0.75`, `R=3`, rejection quality on.
- **Entry** `E_MKT`. Stop §1.6. Target 2R. Time exit `H=45`.
- **Grid (16)**: `kmax {0.5, 1.0}` × `R {1, 3}` × `T {2R, T_LIQ}` × `H {30, 60}`.

### V2: Prior-day high/low (PDH/PDL) sweep
- **Levels**: PDH and PDL (day per §1.2). Also previous-week high/low, sharing the same logic but tracked as a separate `type` for the report.
- **Window**: crypto 07:00–20:00 UTC. Index 09:35–11:00 NY: in the Tradeify sample, breaks taken 9:35–10:55 closed back inside 63% vs 36.7% overall (n=19, weak).
- **Skip** if price is within `0.25A` of the level at window open, or if the level is gap-through.
- **Trigger**: sweep and reclaim. Defaults `kmax=0.5`, `R=3`.
- **Entry** `E_MKT`. Stop §1.6. Target 2R. `H=45`.
- **Grid (16)**: `kmax {0.5, 1.0}` × `confirm {close-inside, close-inside+rejection+displacement}` × `T {2, 3}` × `H {30, 60}`.

### V3: Equal highs/lows (EQH/EQL) sweep
- **Pivots**: 5m fractal with `n=3` (bar high above the 3 bars on each side). Confirmed at pivot + 3 bars, which sets `known_at`.
- **EQH cluster**: at least `m` confirmed pivot highs within `tol*A` of each other. They must be at least 6 5m bars apart, all within the last 24h, with **no 5m close above the cluster max** between them. Level = cluster max. EQL mirrors this.
- **Trigger**: sweep of the cluster max and reclaim. `kmax=0.75`, `R=3`.
- **Entry** `E_MKT`. Stop §1.6. `H=30`.
- **Grid (8)**: `tol {0.05, 0.15}` × `m {2, 3}` × `T {2, 3}`.

### V4: Swing (fractal) sweep with market-structure shift (MSS)
- **Levels**: the most recent unconsumed 5m fractal low and high (`n` per grid), formed within the last 4h.
- **Sweep**: 1m breach of the level, depth at most `kmax=0.75A`.
- **MSS (long case)**: `H_int` = the most recent confirmed **1m** fractal high (n=2) located before the `sweep_low` bar and after the swept 5m pivot. MSS fires when a 1m bar **closes above `H_int`** within `W` bars of the `sweep_low` bar, and `sweep_low` has not been broken.
- **Entry** `E_MKT` on the bar after MSS. Stop = `sweep_low - buf`. Skip if `risk > 1.5A`. The MSS entry sits further from the stop than a plain reclaim, so expect more skips.
- **Grid (16)**: `n {3, 5}` × `W {5, 15}` × `T {2, 3}` × `displacement on MSS bar {off, on}`. `H=45` fixed.

### V5: Sweep plus fair-value-gap (FVG) retrace entry
- **Setup**: a V2 or V4 trigger fires. V2 levels are the default (PDH/PDL and Asia levels).
- **FVG (long)**: three consecutive 1m bars `i-2, i-1, i` within `W=10` bars after `sweep_low`, with `low[i] > high[i-2]` and gap at least `0.1A`. Use the **first** FVG after the reclaim. Gap = `[high[i-2], low[i]]`.
- **Entry**: limit at the proximal edge (`low[i]`) or the midpoint. Valid for 15 bars. Cancel if price reaches the 2R target-equivalent first or breaks `sweep_low`.
- **Stop**: `sweep_low - buf` or `high[i-2] - buf` (the FVG far edge, tighter).
- **Why test it**: maker fee and a tighter stop. **Known risk**: adverse selection, because limits fill mostly on trades that go on to fail. The fill model in §4.2 is critical here.
- **Grid (8)**: `entry {proximal, mid}` × `stop {sweep_extreme, fvg_edge}` × `T {2, 3}`. `H=30` from fill.

### V6: Opening-range (OR) sweep, index perps (also crypto at 09:30 NY)
- **Levels**: ORH and ORL over the first `OR` minutes after 09:30 NY. `known_at` = OR end. Crypto volatility also peaks near the US open (Hansen et al.).
- **Window**: OR end to 11:30 NY. First breach per side.
- **Sweep depth** is normalized by OR width (ORW): void if depth exceeds `kmax*ORW`. `R=3`, rejection on.
- **Filter**: ORW at least `0.15*D`. Below that, narrow ORs tend to break and run.
- **Entry** `E_MKT`. Stop §1.6. Hard flat at 12:00 NY. `H=60`.
- **Grid (8)**: `OR {15, 30}` × `kmax {0.25, 0.5}` × `T {2R, T_LIQ = opposite OR side}`.
- **Caveat**: the ORB *momentum* rule replicates gross (+0.13R on NQ) but nets about 0R after costs (mql5 replication). The fade side therefore starts from a slightly negative gross prior, and only filtering (shallow, fast rejection) could turn it positive.

### Baselines (required, run with identical costs, risk and exits)
- **B0 random**: same timestamps as the variant's signals, random direction, same bracket. Measures the edge from timing and bracket alone.
- **B1 no-sweep reclaim**: enter on any touch of the level (no breach or reclaim condition), same bracket. Measures the value of the sweep condition.
- **B2 breakout**: trade the breach in the breakout direction with the same bracket. If B2 beats the fade, the premise is wrong for that market.

---

## 3. Evidence summary

| # | Source | Market / data | Finding | Quality / implication |
|---|---|---|---|---|
| 1 | Osler 2000, FRBNY EPR "Support for Resistance" | FX, 1-min quotes, 1996–98 | Bounce (still on the same side 15 min after a hit within 0.01%) at published S/R levels **60.8% vs 56.2%** for arbitrary levels. Significant in 13/16 firm-currency pairs; holds at 30 min. | Peer-reviewed. Levels matter, but only **+4–5 pp**. The 56% base rate shows that "it bounced" is mostly noise. |
| 2 | Osler, FRBNY SR150 (2002/2005) "Stop-loss orders and price cascades" | FX order data | Stops cluster just **beyond** round numbers and S/R. When triggered, trends accelerate (cascades). | Peer-reviewed. This is the mechanism: a sweep either exhausts the stops (reversal) or ignites a cascade (continuation). Supports the depth cap and the reclaim requirement. |
| 3 | Tradeify 2026, ES/NQ PDH/PDL takes | 5m, 10 weeks, 90 events, no costs | 36.7% closed back inside by the close. Reclaimed sweeps 1–12 ticks deep held 77% (10/13). Gap-through levels 22.7%. Levels taken 9:35–10:55 held 63%. Structural-stop backtest: ES +2.78R/32 trades, **NQ −8.13R/28 trades**. | **Weak** (tiny sample, one period, the author calls it illustrative). Directionally supports shallow, early, non-gap filters. NQ shows that the same rule can fail on a correlated market. |
| 4 | mql5 replication of Zarattini & Aziz ORB | NQ, SPX, Dow, DAX, FTSE, 1m, 2015–2026 | Gross +0.05 to +0.13R per trade. **Net: no market distinguishable from 0**. NQ 2021–26 out of sample about +0.06R at best. | Credible, independent, includes costs. Intraday index edges are about the size of round-trip costs, so tight stops on index perps need the §1.7 floor. |
| 5 | Zarattini, Aziz & Barbon 2024, "Beat the Market" | SPY intraday 2007–2024 | Moves beyond a 14-day "noise area" tend to persist. Net Sharpe 1.33. | Credible (SFI WP, Quantpedia award). Basis for the **trend-day guard**: do not fade extensions beyond normal noise. |
| 6 | arXiv 2608.21888 (2026), short-horizon crypto reversal | 183 Binance pairs, 15m, out of sample with holdout | About 90% of pairs show significant 15m directional reversal (2.7% of US stocks). It is strongest after **aggressive-taker-driven** moves. Gross about 1.3 bp vs 5 bp round trip. | Credible preprint. Supports the premise in crypto, but the symmetric edge is untradable. Only an asymmetric (tight-stop) structure can monetize it. Candidate filter: a taker-volume spike on the sweep bar. |
| 7 | Corbet & Katsiampa 2018 | BTC multiple frequencies | Negative returns mean-revert more strongly than positive ones. | Peer-reviewed. Test long and short separately. |
| 8 | Hansen, Kim & Kimbrough, arXiv 2109.12142; Eross et al. 2019 | Crypto intraday | Volatility and volume peak around 00:00 UTC, the US equity open and the hour after 16:00 UTC. Patterns are strengthening. | Credible. Use session windows. Off-hours sweeps are noisier, with wider spreads. |
| 9 | arXiv 2607.27070 (2026), BTC perp liquidation cascades | Binance BTCUSDT, 7 cascades 2022–25 | No price, leverage or flow metric warned consistently. Tariff-driven shocks had no slowdown precursor. | Preprint. Do not fade during shocks; use the cascade guard and news blackout. |
| 10 | Connors & Raschke "Turtle Soup", oxfordstrat test | 42 futures, daily, 1980–2011 | Results only in chart images; the site rates it "D". Tested at $0 and $100 round-turn cost. | Daily bars, not intraday. Numbers **not verifiable**. No usable support. |
| 11 | Vendor stats (takeprofitapp/backtrex: Asian-range sweep EURUSD 69.6% WR, PF 2.86; Judas swing 69.7%) | FX, 2024–25 | Self-reported, rules discretionary, costs unclear. | **UNVERIFIED / likely in-sample**. Do not use as priors. |
| 12 | MQL5 Asian-range sweep scorecard (from search snippet, not opened) | EURUSD M15, 400 days, demo | 53 signals, 41.5% WR, PF 1.30, +9.0R. GBPUSD and USDJPY weaker. | Unverified, small n. A more realistic order of magnitude. |
| 13 | yeboster/liquidity-sweep-freqtrade | BTC/ETH/SOL, 30 days | 1 trade (loss) under full ICT rules (OTE + sweep + MSS). | Shows that **stacking ICT filters starves the trade count**. Keep conditions few. |
| 14 | TradingView "Sweep & Reverse" script notes | various | Sweeps in strong trends often continue. Results are sensitive to pivot length and stop distance. | Anecdotal, consistent with the above. |

**What tends to work** (weak to moderate support): fresh, first-touch levels; shallow depth (≤ ~0.5–1 A); a fast reclaim (within 1–3 bars); levels taken *after* the session open rather than gapped through; high-liquidity windows; reversal after taker-flow exhaustion.

**What tends to fail**: trend days or extensions beyond the noise band; deep sweeps (acceptance); gap-through levels; news releases and liquidation cascades; re-tests of already-swept levels; tight stops where costs exceed 10–15% of R; heavily stacked multi-condition rules (too few trades to validate).

**Realistic expectation**: a 33–42% win rate at 2R, and net expectancy of +0.05 to +0.20R **if** an edge exists. Anything above ~0.4R net, or a win rate above 55% at 2R, should be treated as a bug (lookahead or fill model) until proven otherwise.

---

## 4. Bot and backtest implementation

### 4.1 Costs (parameterize per venue; stress at 2×)
| Item | Default | Notes |
|---|---|---|
| Crypto taker fee | **0.05%** base, sensitivity 0.01% / 0.035% / 0.05% | Binance USD-M regular: 0.02% maker / 0.05% taker. Hyperliquid tier 0: 0.015% / 0.045%. The user's ~0.01% taker is only realistic at VIP tiers or on promo venues, so do not use it as the base case. |
| Crypto maker fee | 0.02% (or venue tier) | Applies to `E_RETEST`/`E_FVG` fills and limit take-profits. |
| Market-entry slippage | 0.5 × spread + 1 tick (BTC/ETH); 2 ticks for SOL and index/FX/gold perps | Apply at the next-bar open. |
| Stop-exit slippage | `max(2 tick, 0.15 × range of stop bar)` | Stop-market fills are worse in fast bars. This is the dominant hidden cost. |
| Limit take-profit | Fill only if price trades **through** the TP by at least 1 tick (a touch does not count). | Queue position is unknown. |
| Funding | Actual historical funding if held across a funding timestamp. | Usually negligible for minute holds. |

Example: on BTC with a 0.15% stop, taker-in plus stop-out costs ≈ 0.05+0.05+slippage ≈ 0.12% ≈ **0.8R**, which kills the trade. The §1.7 floor would demand a stop of about 1.2%, so on base fees, high-R minute scalps on BTC are only viable with **maker entries** or lower fee tiers. This is the most important practical finding: **implement the fee tier as config and report results at each tier.**

### 4.2 Lookahead-bias rules (enforce in code, with unit tests)
1. **Decisions only at bar close.** All signals are computed from bars with `close_time ≤ t`. Market orders fill at the open of bar `t+1`, never at the signal bar's close.
2. **Levels honor `known_at`.** Session high/low is usable only after the session ends. Fractal pivots are usable only after `n` right-side bars close. PDH/PDL is usable only after the day closes.
3. **Higher-timeframe data** (5m ATR, daily ATR, 5m fractals): use only the **last completed** HTF bar. Resample with `closed='left', label='left'`, then shift by 1 HTF bar before joining to 1m. Unit test: corrupting any future 1m bar must not change any signal at or before `t`.
4. The **sweep extreme used for the stop** is known at the reclaim close. Do not update the stop with lows that print after entry.
5. **No intrabar "first breach then reclaim" inside a single 1m bar** for the decision. A single-bar wick-and-close-back is allowed (breach and reclaim on the same bar with `R=1`), but the decision still happens at bar close.
6. Event calendars must use **scheduled** times known in advance; do not use actual-print timestamps.
7. Use exchange perp data for the traded instrument (last-price klines). For index, FX and gold perps with short histories, develop on the underlying (CME futures or spot) and **validate on perp data** before paper trading. Set exchange stop triggers to **last price** to match the backtest; if the venue only supports mark-price triggers, backtest on mark.
8. Do not use a whole-day statistic of the current day (e.g. today's range, VWAP) except as it stands at `t`.

### 4.3 Intrabar ambiguity (stop and target in the same 1m bar)
- **Default: pessimistic.** If a bar's range contains both the stop and the target, book the **stop**.
- **Resolver:** for ambiguous bars, replay **aggTrades** (Binance data.binance.vision has free futures aggTrades) or 1s bars to find which level printed first. Run the backtest in three modes — pessimistic, optimistic and resolved — and report all three. **If pessimistic expectancy is ≤ 0, the variant fails**, regardless of the resolved result.
- **Entry bar**: for limit entries, if the fill bar also contains the stop, assume fill and then stop. Never assume the target was hit on the fill bar unless tick data confirms it came after the fill.
- **Time exit**: decided at the close of minute `H`, filled at the next bar open with market slippage. If the stop or target was hit inside that last bar, it takes precedence.
- **Gaps** (index/FX perps at session opens and weekends): a stop fills at `min(stop, open)` for longs, never at the stop price when price gaps through.

### 4.4 Robustness protocol (pass/fail gates)
1. **Data split**: the **last 12 months are a locked holdout**, touched once per frozen config. Everything before it is development data. Minimum development history: crypto 3 years, others as available but at least 2 years.
2. **Walk-forward** on development data: 6 months train, 2 months test, rolling. In each train window, select the config by **median rank** of net expectancy across neighbors, not by maximum. Concatenated out-of-sample results must be positive in pessimistic mode.
3. **Parameter-neighborhood stability**: the chosen config and at least 70% of its one-step grid neighbors must show net expectancy above 0, and the chosen config must be within 1.5× of the neighbor median. An isolated peak is rejected.
4. **Trade counts**: at least 200 development trades per variant (pooled across symbols in a class), at least 30 per walk-forward test fold, and at least 100 in the holdout. Below that, report the result as "insufficient" and do not label it as a failure.
5. **Cross-asset consistency**: use the same parameters across BTC/ETH/SOL. Requiring at least 2 of 3 positive is the bar; do not tune per coin. Index, FX and gold are evaluated separately with the same rule text.
6. **Baselines**: the variant must beat B0 and B1 by at least 0.05R net, with a bootstrap 95% CI excluding 0 on pooled trades. If B2 (breakout) beats the fade on a market, drop the fade there.
7. **Cost stress**: the variant must remain at or above 0 at 2× fees and slippage, and stay positive at the base taker fee (0.05%), not just at the user's 0.01%.
8. **Drawdown fit**: a Monte Carlo trade reshuffle (10k runs) at 0.25% risk must have a 95th-percentile max DD **< 3.0%**. Report the longest losing streak and the 95th-percentile streak.
9. **Multiple testing**: log every config ever run (target: about 72 plus baselines). Report a deflated Sharpe or Bonferroni-adjusted p-value for the selected config.
10. **Stratified reports**: results by year, month, session, weekday or weekend, side (long/short), level type, depth bucket (in A) and time-to-reclaim. Edges should concentrate where the theory says they should (shallow, fast, liquid hours), not appear randomly.
11. **Paper-trading gate**: run at least 4 weeks or 50 paper trades. Live fill slippage must be within 1.5× of modeled slippage, and the signal stream must match an offline backtest replay of the same period exactly (determinism check).

### 4.5 Risk controls for the 4% static drawdown
- Risk per trade: **0.25% equity**. Daily stop -1.0%. Weekly stop -2.0%.
- Equity drawdown ≥ 2.0% from peak: halve risk. At ≥ 3.0%, halt and review. This leaves about 1% buffer for slippage and gaps.
- Correlated cluster (BTC/ETH/SOL): at most 1 concurrent position.
- Reject any order where the computed stop would exceed the max loss per trade plus 2× modeled slippage (e.g. a thin book).

---

## 5. Implementation order
1. Data layer: 1m klines plus aggTrades, a UTC/DST session calendar, an event calendar.
2. Level engine with `known_at`, plus lookahead unit tests (§4.2).
3. Sweep/reclaim state machine (§1.4), shared by all variants.
4. Execution simulator: costs, three ambiguity modes, gap handling.
5. Run V2 and V1 first (simplest, best-supported), then V6, V4, V3, V5, each with baselines B0–B2.
6. Robustness gates (§4.4), then freeze, holdout, and paper trading.

---

## Sources
- Osler (2000), *Support for Resistance: Technical Analysis and Intraday Exchange Rates*, FRBNY EPR — https://www.newyorkfed.org/research/epr/00v06n2/0007osle (bounce figures verified from PDF: https://resources.newyorkfed.org/medialibrary/media/research/epr/00v06n2/0007osle.pdf)
- Osler, *Stop-loss orders and price cascades in currency markets*, FRBNY SR150 — https://www.newyorkfed.org/research/staff_reports/sr150 ; SR125 *Currency orders and exchange-rate dynamics* — https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr125.pdf
- Tradeify, *Liquidity sweeps and stop runs* (ES/NQ PDH/PDL study, 2026) — https://tradeify.co/education/liquidity-sweeps-and-stop-runs
- ORB replication, gross vs net — https://www.mql5.com/en/blogs/post/776235 ; QuantConnect pre-registered ORB failure out of sample (not opened) — https://www.quantconnect.com/forum/discussion/21814/
- Zarattini, Aziz & Barbon, *Beat the Market* — https://www.sfi.ch/de/publications/n-24-97-beat-the-market-an-effective-intraday-momentum-strategy-for-s-p500-etf-spy ; summary https://www.cxoadvisory.com/momentum-investing/complex-intraday-time-series-momentum-strategy-applied-to-spy/
- Short-horizon mean reversion in crypto (2026) — https://arxiv.org/abs/2608.21888
- Corbet & Katsiampa, *Asymmetric mean reversion of Bitcoin price returns* — https://shura.shu.ac.uk/23470/1/Asymmetric_Mean_Reversion_of_Bitcoin_Price_Returns.pdf
- Hansen, Kim & Kimbrough, *Periodicity in Cryptocurrency Volatility and Liquidity* — https://arxiv.org/abs/2109.12142 ; Eross et al., *The intraday dynamics of Bitcoin* — https://eprints.soton.ac.uk/429352/
- Liquidation-cascade early-warning study (2026) — https://arxiv.org/pdf/2607.27070
- Turtle Soup test (results in images, unverified) — https://oxfordstrat.com/?p=5614
- Vendor claims (unverified) — https://takeprofitapp.com/en/learn/ict-asian-range-trading ; https://backtrex.com/en/blog/ict-judas-swing-strategy-backtest-results
- Freqtrade sweep strategy — https://raw.githubusercontent.com/yeboster/liquidity-sweep-freqtrade/main/README.md
- TradingView Sweep & Reverse (anecdotal) — https://www.tradingview.com/script/GoeqO1ev-Sweep-Reverse-Liquidity-Sweep-Reversal-Strategy/
- Fees: Binance futures — https://www.binance.com/support/faq/360033544231 ; Hyperliquid — https://hyperliquid.gitbook.io/hyperliquid-docs/trading/fees
