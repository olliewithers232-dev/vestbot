# Pro day-trader strategies: research digest (2026-12-15, research agent)

Tags: [S] = rule stated in the primary source; [I] = inferred or adapted; [2nd] = secondary description.
Caveat: almost nothing here has a credible, independent, net-of-cost replication after 2024.

## Tier A: published rules with independent replication

### 1. Noise-area momentum
Zarattini, Aziz & Barbon 2024, "Beat the Market" (SPY, 1m, 2007–2024).
- **Band [S]:** σ(HH:MM) = 14-day mean of |C(HH:MM)/O(9:30) − 1|.
  - UB = max(O, prevC) · (1 + VM·σ); LB = min(O, prevC) · (1 − VM·σ).
  - VM = 1 is the base case; 1.5 gives the best Sharpe.
- **Rules [S]:** checks at :00/:30 only. Trailing stop = max(UB, VWAP) / min(LB, VWAP). Flat at 16:00. VWAP from RTH only.
- **Sizing [S]:** min(4, 2%/σ_daily). Cost model: $0.0035/share + $0.001 slippage.
- **Claimed:**
  - band stop: 6.2%/yr, Sharpe 0.61;
  - + VWAP: 9.7%/yr, Sharpe 1.24;
  - + vol sizing: 19.6%/yr, Sharpe 1.33, max DD 25%.
  - Table 5: NR4 days average 22bp, NR7 days 16bp, vs 12bp on all days → use NR as a filter.
- **Replications:**
  - Curupira (index CFDs, 2013–Nov 2026):
    - 0.5bp/side: US100 Sharpe 0.98, US500 0.63; US500 ≈ flat at 1bp/side.
    - Post-publication: US100 Sharpe 0.87, US500 −0.06.
  - Brusco (SPY): Sharpe 1.11 for 2020–2026, weaker since 2025; ES from May 2024 ≈ 0.
  - ripbacktest: NQ (NY session) passed 6 statistical gates; ES failed; BTC 24/7 at 0.1% round trip lost money.
  - Serpa (SSRN 2026): out of sample "very different".
- **Our F48 agrees:** NDX positive, SPX fails dev, BTC fails dev; ETH 24h is positive in both periods.

### 2. 5m ORB "stocks in play"
Zarattini & Aziz 2023 (QQQ); Zarattini, Barbon & Aziz 2024.
- **QQQ version:** direction = colour of the first 5m candle; enter at the next open; stop at the bar's other extreme; 10R target or the close.
- **Stocks version:** stop order at the 5m high/low; stop = 10% of ATR14; RelVol filter = first-5m volume / 14-day mean ≥ 1. RelVol < 1 → −0.02R; > 1 → +0.08R.
- **Replications:**
  - mql5: NQ +0.13R gross, +0.002R net.
  - QuantConnect, pre-registered: out of sample 2015–2019 Sharpe −0.33.
  - ripbacktest: "fragile", because random-direction runs with the same exits also made money.
- **Only the RelVol filter is new to us** (F36/F37 already covered ORB).

### 3. Market intraday momentum, gamma version
Baltussen, Da, Lammers & Martens, JFE 2021.
- **Rule:** the return from the prior close to 15:30 (overnight included) predicts the last 30 minutes. Strong only when dealers are short gamma; it reverses over the following days.
- **No gamma proxy for us.**
- **Replication:** ripbacktest's Gao-style rule lost money on ES/NQ for 2020–2026 even gross. Our F45 (Gao version) also failed.

### 4. Overnight drift
Boyarchenko, Larsen & Whelan, RFS 2023: long ES 02:00–03:00 ET. The authors' 2026 follow-up says it disappeared over 2021–2025.

## Tier B: author results, weak replication

### 5. VWAP trend
Zarattini & Aziz 2023: +671% and Sharpe 2.1 claimed on QQQ. Replications are poor unless a deadband is added. Our F48: costs kill it.

### 6. Larry Williams "Oops"
- **Rule:** open below the prior day's low → buy stop at the prior low; exit at the close.
- **Out-of-sample test:** about 34% worse than in-sample. Only ~20–40 signals in 2 years.

### 7. Crabel ORB with stretch + NR4/NR7/ID filters
- **Rule:** stretch = 10-day mean of min(H − O, O − L); buy stop at O + stretch, sell stop at O − stretch.
- **Oxford Strategies (42 futures):** not tradeable after costs without extra rules.
- **Best used as a filter on #1.**

## Tier C: exact book rules (Connors & Raschke 1995, *Street Smarts*), no published statistics

### 8. ID/NR4
- **Setup:** an inside day that is also NR4.
- **Entry:** next day, buy stop 1 tick above and sell stop 1 tick below the setup bar.
- **Management:** stop-and-reverse on the entry day only; trail the stop; exit at the close if not profitable within 2 days.

### 9. Historical volatility (HV) meets Crabel
Same straddle as #8, with HV6/HV100 < 0.5 plus an ID or NR4 setup day.

### 10. 80-20
- **Setup:** yesterday opened in the top 20% of its range and closed in the bottom 20%.
- **Entry:** today trades 5–15 ticks below yesterday's low → buy stop at yesterday's low.
- **Management:** stop near today's low; day trade only.

### 11. Momentum Pinball
- **Signal:** LBR/RSI = RSI(3) of the 1-day change; < 30 on day 1.
- **Entry:** day 2, buy stop above the first-hour high; stop at the first-hour low.
- **Exit:** if in profit at the close, hold and exit by day 3.

### 12. Turtle Soup
- **Setup:** a new 20-day low, with the prior 20-day low at least 4 sessions old.
- **Entry:** buy stop 5–10 ticks above the prior low, today only.
- **Management:** stop at today's low; trail.

### 13. Turtle Soup +1
- **Setup:** day 1 closes at or below the prior 20-day low.
- **Entry:** day 2 buy stop at the prior low.

### 14. Holy Grail
- **Setup:** ADX(14) > 30 and rising; price touches EMA(20).
- **Entry:** buy stop above the prior bar's high.
- **Management:** stop at the swing low; exit at the swing high.

### 15. The Anti
Stochastic %K(7, 4) hooks back toward a trending %D(10); buy stop above the prior high.

## Tier D: popular with prop firms, weak or negative evidence

### 16. Market Profile: initial balance (IB) and the 80% rule
- **IB statistics (Tradeify, ES/NQ 2024–2026):**
  - IB broken on 90–94% of days.
  - Price breaks the IB and closes back inside it on 37–39% of days.
  - Day range ≈ 1.4–1.5× IB.
- **80% rule (hourly proxy):** the far edge of value is hit 25–28% of the time, vs a 27–29% base rate.
- **TradingView "EV" script (30m bars):** about 0R gross.
- **Not yet tested cleanly:** IB breakout to a 1× extension; failed-IB fade; a proper 30-minute 80% rule.

### 17. Mark Fisher ACD
A/C levels are not published (deliberately underspecified); no statistics.

### 18. VWAP σ-band fade, anchored VWAP, delta divergence, absorption
- No credible tests found.
- Concretum (2026): 5m mean reversion loses on its own, but works as an execution overlay on trend trading (Sharpe 0.87 → 0.99).

## Day-trader profitability studies
- **Brazil mini-index (Chague et al.):** 97% of persistent day traders lost money; 0.4% earned more than a bank teller.
- **Taiwan (Barber et al.):** fewer than 1% predictably beat the market after fees.

## Agent's suggested test order
1. Noise-area on NQ/ES (VM 1/1.5, NR4/NR7 filter).
2. ID/NR4 + HV straddle, pooled across NQ/ES/BTC/ETH.
3. IB breakout vs failed-IB fade + a proper 30m 80% rule.
4. Momentum Pinball and 80-20.
5. Last-30-minute momentum (Baltussen) with a |return| threshold.

Discipline: compare against a random-direction baseline with the same exits; stops fill at the trigger or worse; report the deflated Sharpe across the variants tried.
