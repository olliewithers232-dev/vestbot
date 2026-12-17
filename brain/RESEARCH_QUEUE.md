# Research queue (work top-down; one item per scheduled run; record results in BRAIN.md findings)

Rules: brain/PROTOCOL.md applies. The Jul–Nov 2026 holdout is USED, so new refinements are chosen on dev data
(2025-01..2026-06) and then judged on FORWARD paper data (from 2026-12-14). Main markets only: BTC, ETH, NQ, ES (gold OK).

1. [x] (done 2026-12-14: no robust filter, see F26) Funding + open-interest filters for the BTC/ETH cascade signal. Get history from data.binance.vision
       (futures/um/daily/metrics/<SYM>/ for OI, futures/um/monthly/fundingRate/<SYM>/). Hypotheses (lit review):
       cascades with FALLING OI (liquidations) revert more → skip them; skip longs when funding is extreme positive.
2. [x] (done 2026-12-14: all rejected, see F27) Signal-quality filters from the literature on dev data: candle closes in the top/bottom 20% of its range;
       "extreme" measured against the same hour-of-day's typical range; earlier time exit (< 24h, Fracassi & Kogan).
3. [x] (done 2026-12-14: live paper bot selloff_idx, see F29) S&P/NQ buy-after-sell-off-day (F24): add to the paper engine as a signal-only alert; track forward.
4. [~] (ongoing via vestbot/forward.py every scheduled run, F55) Forward check every run: compare live paper trades with backtest expectations (avg R, win %, stop
       slippage in bp vs the model, signal frequency). Flag drift.
5. [x] (done 2026-12-15: follow fails, FADE ≈ +17–20bp/Monday, see F38) Crypto weekend → Monday NQ/ES (FRL 2025): quick dev-data test (low n, low priority).

6. [ ] Weekly: analyse data/setup_journal.csv (live, out-of-sample) per event type × market: avg net forward return at each horizon, n, consistency week to week. Promote only effects that hold on ≥ 4 weeks of live data. Track `extreme_240m` on ETH specifically (F30).

7. [x] (F39: weak, long-only, ≈ own-gap reversal; not built) Monday fade of the crypto weekend move on NQ/ES (F38): define stop/target in R, check vs random/other days, then forward-track as a paper strategy if it holds.
8. [x] (F41: funding ≈ ±0.7bp/day, fine → build tracker) Turn-of-month on NDX/SPX (F40): check that Vest index funding fits the model, then decide whether to add a paper tracker (enter at the close of the last session of the month, exit at the close of the 3rd session).
9. [x] (built 2026-12-15: TomStrategy in paper.py, supervisor bot tom_idx, data/paper_tom_idx.db; first signal 2026-12-31 15:59 NY, exit 2027-01-06 15:59 NY) BUILD before 2026-12-31 15:59 NY: TOM paper strategy (SPX+NDX, enter at the last session close of the month, exit at the 3rd session close, stop 2×daily ATR, risk 0.5%) in vestbot/paper.py + supervisor bot `tom_idx`. Pre-registered from F40; judge only on forward months.
10. [x] (F43: vestbot/catchup.py, runs at supervisor start) Supervisor catch-up: on (re)start, replay the bars missed while it was down through each strategy and alert "MISSED <bot>: ..." for any signal, so outages are measured instead of guessed (F42 did this by hand).
11. [x] (F45: rejected, negative dev and holdout) Intraday momentum on SPX/NDX: first half hour predicts the last half hour (Gao et al. 2018).
12. [x] (F46/F47: no edge, gross or net; novel filters SMT/stack/flip-flow no help) Smart money concepts, full family + novel variants.
13. [x] (done as #16, smc_breaker) Optional: forward-track BTC 60m SMC breaker entry (F46, weak) — needs a limit-order live implementation; only if the user wants it.
14. [x] (F49) SMC round 2: 1,795 configs, 0 prevail; the 1h breaker+bias family is consistently slightly positive (weak).
15. [x] (F50) Pro strategies round 2: IB, 80% rule, 80-20, pinball, ID/NR4, turtle soup, Baltussen — none survive.
16. [x] (built 2026-12-15: smc_breaker) paper bot for the 1h breaker+bias SMC (BTC/ETH, limit at the breaker, stop at the sweep extreme, 3R).
17. [x] (live 2026-12-16: vestbot/combo.py + cascade_core + noise_ndx) WORKSHOP A: "combo" virtual account. Combine all paper bots' minute equity with the F51 weights into ONE account (intraday-accurate floor), with a recycling ledger at a chosen scale. Shows live what the integrated edge does.
18. [x] (F53: SMC/limit entries hurt the cascade; enter at market) WORKSHOP B: SMC as the EXECUTION layer on signals that have direction (cascade, noise trend days): enter on a pullback limit (FVG / VWAP / breaker; maker fee 0) instead of at market. Test on dev, judge on holdout.
19. [x] (F54: cascade up-state filter +0.18R both periods -> cascade_trend bot; wick unchanged) WORKSHOP C: regime interplay. Cascade longs filtered by the noise state; noise strategy long-only on crypto; trend-day detection earlier than the first hourly check.
20. [x] (F52: minute-level recycling is marginal/negative; F51 was too optimistic) WORKSHOP D: recycling with intraday paths. Re-run F51's recycling on minute-level combined equity (not daily) before trusting any scale above x4.
21. [x] (F56: 0 of 576 prevail; ETH 1h tweezer top narrowly misses -> watch only) Tweezer bottoms/tops (user request).
22. [x] (F57: random trades lose the costs; no condition survives; ML overfits; look-ahead bug caught) Random-trade spam + feature mining.
23. [x] (data arrived 2026-12-17, commit ba3f01c: brain/dr1bex.md, dr1bex_trades.csv, levels, prints, plan) dr1bex: no public content readable (Instagram 429/login wall; YouTube @dr1bex exists but no text). Needs screenshots/transcripts from the user.
24. [x] (replaced by the steps in brain/dr1bex_plan.md, items 26-31) dr1bex forensics: when brain/dr1bex_trades.csv arrives (laptop task), run `python -m vestbot.trade_forensics brain/dr1bex_trades.csv`; find his distinctive entry conditions vs random same-time entries; mechanize; backtest with dev/holdout + deflated significance (t > ~4 given our trial count).
25. [x] (F61: dev Sharpe 1.05 t 3.1 long-only BTC+ETH, decaying since 2021, holdout flat; poor static-DD fit) Multi-lookback Donchian/TSMOM ensemble with vol targeting (BTC/ETH long daily history from 2017; NDX/SPX) - the best-evidenced family (brain/research_backtest_failure.md).
26. [x] (2026-12-17: agrees with dr1bex_check.py; tests/test_trade_forensics.py) dr1bex Step 1 (brain/dr1bex_plan.md): fix vestbot/trade_forensics.py - per-day NQ-NDX basis, enter at the stated price from the NEXT minute with a stop tolerance, context from the bar BEFORE entry (no look-ahead), ET sessions (Asia 18:00-03:00, London 03:00-09:30); offline synthetic test; must agree with scripts/dr1bex_check.py.
27. [x] (2026-12-17: session levels within 4 pts; RTH value area frozen) dr1bex Step 2: rebuild his levels (Asia/London/previous-day high/low, previous-day VAH/POC/VAL) vs brain/dr1bex_levels.csv; freeze one value-area definition; no options/dark-pool levels.
28. [x] (2026-12-17: 0 of 12 pass, as expected) dr1bex Step 3: cheap NDX 1m proxy test, 12 pre-registered configs, research_common dev only, standard gate. A fail is expected; a pass means check for look-ahead first.
29. [ ] dr1bex Step 4: order-flow absorption clone on Databento NQ trades (10 Dec 09:30-11:41 ET first). ASK THE USER before spending (key + about $1).
30. [ ] dr1bex Step 5: taken vs skipped absorption events -> one frozen rule (max 4 conditions). Only if step 4 gives a usable detector.
31. [ ] dr1bex Step 6: judge the frozen rule outside 4-16 Dec 2026 (300+ trades, 2x costs, > random +0.1R, t > ~4), then forward. No bot before this passes.
