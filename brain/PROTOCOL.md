# Strategy research protocol (binding for every researcher)

Goal: find strategies that make money on Vest Markets perps after Vest's costs, fit a Vest Capital funded account (STATIC 4% max drawdown on equity incl. open PnL; one breach = account lost), and can be run from signals (a human places a market or limit entry with a TP/SL bracket; no API on funded accounts).

## Data and the holdout
- Use `vestbot.research_common` ONLY: `RC.get(market)` returns 1m OHLCV truncated at **2026-06-30** (dev period). **Never load data after 2026-06-30.** The lead tests finalists on the Jul–Dec 2026 holdout. Peeking invalidates the work.
- Markets: SPX, NDX, DJ30, RUS2000 (index), GOLD, SILVER, WTI (commodity), EURUSD, GBPUSD, USDJPY (fx), BTC, ETH, SOL (crypto). Index/commodity/FX data are Dukascopy BID 1m (proxy for Vest; validated: SPX 1m return corr 0.976 with Vest, wick sizes match). Some files are still downloading: check `data/duka/<INST>_1m.parquet` exists (log in data/duka_<INST>.log). Work with what's there and retry later.
- IS = 2025, OOS = 2026H1 (both inside dev).
- Timestamps are UTC. Index RTH = 09:30–16:00 America/New_York.

## Scoring
- `RC.evaluate(market, sig, target_r, max_bars)` gives IS/OOS net avgR, 2× cost stress, gross, a random-direction baseline, drawdown and counts. Signal format: DataFrame `idx` (1m bar whose OPEN is the entry; must be AFTER the decision bar, so no lookahead), `side` ±1, `stop` price, optional `tgt` price, optional `max_bars`.
- Costs (backtest.CLASS_COSTS) model Vest: taker fee by class (crypto 1bp, index/commodity 0.25bp, FX 0.15bp), half the spread, entry slippage and pessimistic stop slippage; TPs are free limit orders filled only on trade-through. Don't change costs to make an idea work.
- **Pass gate** (`RC.passes`): n ≥ 100 dev trades (≥ 60 for ≤1-trade/day ideas, flagged), avgR > 0 in IS AND OOS, > 0 at 2× costs, edge vs random > 0.1R. ALSO: the neighbouring parameter configs must mostly (≥ 70%) be positive too, so the edge isn't one lucky setting.
- Grid discipline: ≤ 24 configs per idea, ≤ 5 ideas per family, decided BEFORE looking at results. Report EVERY config tested (results CSV) so the lead can correct for multiple testing.

## Vest constraints that strategies must respect
- One open position per market (Vest merges same-market orders). Stop-entry orders don't exist: entry is market or limit, then TP/SL.
- Non-crypto markets: be flat before Friday 16:00 NY (weekend lock, gaps fill at the reopen). Overnight holds on weekdays are allowed (index/FX trade ~24/5) but count the gap risk.
- No strategies that rely on Vest-vs-CME/index price gaps, latency, or hedging across accounts (banned). Treat news spikes as risk (Vest cuts leverage around CPI/NFP/FOMC).
- Sizing assumption: fixed risk per trade in R; the lead turns R streams into funded-account survival odds.

## What the lead already found (don't repeat)
- 1m/5m liquidity-sweep fades (swing, Asia range, PDH/PDL, opening range): gross ≈ random; net −0.3 to −0.8R because stops are 5–30bp vs 3–7bp round-trip costs. Limit entries at the swept level are worse (adverse selection). Hourly sweeps fix costs but the edge isn't stable (2025 yes, 2026 no). Zarattini noise-area intraday momentum on SPX 2025–26: gross +2.6%/yr, net negative (too many trades).
- Lesson: stops must be wide relative to costs (aim for costs ≤ 0.1R, i.e. stop ≥ ~30–50bp on index/crypto, ≥ ~15bp on FX), and the edge must come from a real effect, not tuning.

## Deliverables per family
1. `vestbot/strats/<family>.py`: one `signals_<idea>(df1m, **params) -> DataFrame` per idea plus `FINALISTS = [{"idea":..., "markets":[...], "params":{...}, "target_r":..., "max_bars":...}]` (empty if nothing passes; that's a valid result).
2. `data/results_<family>.csv`: every config × market scored.
3. `brain/strategies/<family>.md`: hypotheses with sources, configs tested, results table, finalists with reasons, honest caveats.
