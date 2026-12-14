# How profitable scalping bots actually make money, and what could work on Vest

Written 2026-12-14 by the scalping researcher. Research only: no code, no backtests, no repo downloads.
Builds on BRAIN.md F1–F34, research_vest.md and research_literature.md. Our own 2-year findings are taken as given
(directional 1–15m scalps are about random before costs and lose after costs; minute-scale reversion is ≤0.5bp).

Source quality tags: **[peer]** peer-reviewed journal; **[wp]** working paper or arXiv by credentialed authors;
**[docs]** open-source project docs (educational examples, simulated fills); **[vendor]** exchange, vendor or
marketing material (discount it); **[anec]** anecdote or self-reported numbers.

---

## 0. Bottom line (read first)

1. **Profitable scalping is mostly not prediction. It is getting paid to provide liquidity, plus speed.** The money
   in very short-horizon trading goes to passive market makers with top fee tiers, low latency and queue priority.
   - Per-trade margins are tiny: about 0.1–1.5bp, earned on thousands of trades a day. Typically half or more of
     that margin comes from the maker rebate.
   - The traders who pay for it are retail traders who demand immediacy, and traders being force-liquidated.
   - Best evidence is Hyperliquid, Mar 2025–Jun 2026, every wallet: manual front-end (retail) traders lost
     **$1.11B**, market makers earned **+$208M**, and algorithmic takers **roughly broke even**
     (Jia, Moallemi, Wang & Zeng, AFT 2026).
2. **Order-book signals (OFI, queue imbalance, microprice) are real but useless to us.**
   - They predict the next one or two mid-price changes, a horizon of seconds.
   - The edge is a fraction of the spread. On BTC, imbalance-based taker trading earned about +1bp gross per
     round trip, and fees turned it negative. Imbalance-based maker quoting lost about 0.5bp even after a 0.5bp
     rebate (Albers et al. 2025, live on Binance).
   - Neither a human nor a slow bot can capture this.
   - On Vest the book is a Vest-run dealer ladder around an external index, so the *informative* flow is on other
     venues. Trading Vest from that flow at seconds horizons is price-discrepancy exploitation, which the terms ban.
3. **The other "scalping bot" families are mostly repackaged risk, not edge:**
   - Grid bots are short volatility with zero expected value without trend information.
   - Martingale/DCA bots turn small, frequent wins into rare ruin.
   - Latency and cross-exchange arbitrage is a microsecond race won by about 6 firms (and banned on Vest).
   - Minute-level pairs trading dies on costs.
   - Funding/basis carry is a real premium, but it is not scalping, it has compressed sharply since 2024, and it
     needs a hedge on another venue.
4. **Retail scalpers lose for well-measured reasons:** spread and slippage (immediacy), fees, forced exits from
   leverage, and backtests that fill limit orders on a touch.
   - Fewer than 1% of Taiwanese day traders were predictably profitable net of fees (Barber, Lee, Liu & Odean).
   - 97% of Brazilian futures day traders who persisted for 300 days or more lost money (Chague et al.).
   - 74–89% of EU retail CFD accounts lose money (ESMA).
5. **Verdict for Vest:**
   - **(a) Funded account, manual execution:** no true scalping approach is feasible. The only legitimate use of
     the 0% maker fee is *execution cost reduction* on slower signals with an edge, such as cascade_fast. It is
     worth at most about 0.02–0.05R per trade and must be checked for adverse selection (F9 showed the risk).
   - **(b) Own-capital account with an API:** a passive-execution overlay is feasible. A small inside-spread quoting
     bot is *theoretically* possible but has an expected edge of ≤ ~0.5bp per round trip, depends on reacting to
     the index within ~100ms (a terms grey zone), and its counterparty flow is unknown.
   - **(c) Not feasible:** OFI/microprice taker scalping, latency or cross-venue arbitrage, grid and martingale
     bots, minute-level stat-arb, and anything involving self-matching or payout-gaming.
   - Section 5 gives four concrete, testable, terms-compliant experiments using Vest's public WebSocket data.

---

## 1. Market making / spread capture

### 1.1 Theory (what the models say you need)
- **Avellaneda & Stoikov (2008), "High-frequency trading in a limit order book"**, *Quantitative Finance* 8(3) [peer].
  - The dealer quotes around a *reservation price* shifted against current inventory (r = s − q·γ·σ²·(T−t)).
  - The spread width depends on risk aversion γ and on how fast order arrival decays with distance from mid (κ).
  - Profit = spread captured − inventory losses.
  - The model assumes *uninformed* Poisson order flow, so it has no adverse selection. Real-world losses come mostly
    from exactly that missing piece.
  - https://math.nyu.edu/~avellane/HighFrequencyTrading.pdf
- **Guéant, Lehalle & Fernandez-Tapia (2013), "Dealing with the inventory risk"**, *Math. & Financial Economics* [peer].
  - Closed-form optimal quotes under inventory limits (the "GLFT" formulas).
  - The same blind spot: no informed flow.
  - https://arxiv.org/abs/1105.3115
- **Cartea, Donnelly & Jaimungal (2018), "Enhancing trading strategies with order book signals"**, *Applied Math. Finance* 25(1) [peer].
  - Adding the top-of-book volume imbalance to the market maker's optimisation "considerably boosts" profit.
  - It does so by **cutting adverse-selection costs**: you avoid quoting on the side about to be run over.
  - https://ideas.repec.org/a/taf/apmtfi/v25y2018i1p1-35.html
- **Lehalle & Mounjid (2017), "Limit order strategic placement with adverse selection risk and the role of latency"** [wp].
  - The value of using imbalance to protect a resting order **shrinks as latency grows**.
  - "There is thus a rationale for market makers to be as fast as possible as a protection to adverse selection."
  - https://arxiv.org/abs/1610.00261
- **Moallemi & Yuan (2016/17), "A model for queue position valuation in a limit order book"** [wp].
  - In large-tick markets, the value of a good queue position is **of the same order as the half-spread**.
  - In other words, a back-of-queue order can be worth roughly nothing.
  - https://www.econbiz.de/Record/a-model-for-queue-position-valuation-in-a-limit-order-book/10012953025

### 1.2 Real numbers (profit per trade, infrastructure)

| Source | Setting | Number | What it means |
|---|---|---|---|
| Menkveld (2013) *J. Fin. Markets* 16(4) [peer]; working-paper figures | One large HFT market maker, Chi-X/Euronext | Gross **€0.88 per trade** = €1.55 spread profit (net of fees) − €0.68 positioning loss. Positions held < 5s: +€0.45. Longer positions: −€1.13. 80% of trades passive. | Spread capture works only if inventory is flipped within seconds. Held inventory loses. |
| Baron, Brogaard, Hagströmer & Kirilenko (2019) *JFQA* 54(3) [peer] | E-mini and Swedish equities | Differences in **relative latency** explain HFT performance. Colocation upgrades causally improve it. Earlier draft: revenue concentrated in a few firms, Sharpe ~9. | Speed rank is the edge. Being slower than the competition means being the one picked off. |
| Albers, Cucuringu, Howison & Shestopaloff (2025), "The Market Maker's Dilemma" [wp], live on Binance BTCUSDT perp | 232,897 minimum-size maker orders at the touch, best fee tier (maker −0.5bp, taker 1.5bp) | Back-of-queue fills: −0.78 to −1.16bp at 1s. Front-of-queue in favourable imbalance: −0.06bp. 5s markout ≈ −0.8bp (−0.3bp after rebate). **Naive two-sided quoting: −0.44bp per round trip net of rebates, ~−60% in 3.3 days.** Best ML "reversal" filter: **+0.71bp per round trip *including* 1bp of rebates**, about 654 fills/day, "not scalable". | Without rebates even the best model is about −0.3bp per round trip. Fill probability and post-fill return are *negatively* correlated. https://arxiv.org/abs/2502.18625 |
| hftbacktest docs, "Market Making with Alpha – Order Book Imbalance" [docs], BTC/ETH USDT-M | Simulated queue and latency, **0.5bp maker rebate**, 1s quote refresh | Return per trade **0.44–1.39bp**, falling from 2023 to 2025 (1.39bp May-23 → 0.86 Jan-25 → 0.44 May–Jul-25). Sharpe 3–14. | About half the margin is the rebate. The edge is decaying. Educational example only. https://hftbacktest.readthedocs.io/en/latest/tutorials/Market%20Making%20with%20Alpha%20-%20Order%20Book%20Imbalance.html |
| hftbacktest, "Impact of Order Latency" [docs] | Same grid market maker, ETHUSDT, Apr 2023 | Live-measured latency: Sharpe +1.54, +0.78%. Feed-derived latency: −0.20, −0.10%. Amplified latency: −0.38, −0.22%. | **Latency alone flips the sign.** https://hftbacktest.readthedocs.io/en/latest/tutorials/Impact%20of%20Order%20Latency.html |
| hftbacktest, grid comparison across exchanges [docs] | Binance (−0.5bp) vs Bybit (−0.25bp) rebate | Code comment: without alpha the grid "relies heavily on rebates". | Fee tier is part of the edge. |
| Jia, Moallemi, Wang & Zeng (AFT 2026; SSRN 7270041) [peer conf.], Hyperliquid | 729,540 wallets, 10 largest perps | Market makers +$208M. Execution cost per dollar of taker volume: 2.43bp front-end, 1.70bp algo takers, 0.70bp market makers. Fees: 2.99bp front-end vs **0.16bp market makers**. Market makers cross the spread on 20% of volume vs 85% for front-end traders. | Makers win because the flow they face is retail and uninformed, and they pay almost no fees. https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.AFT.2026.36 |

### 1.3 Hummingbot users' realistic outcomes
- There is **no independent profit-and-loss study** of Hummingbot users. Hummingbot's own material is promotional [vendor].
- Their "$ONE Makers" community experiment reported 68 participants, $6.4M volume and 40% one-month retention.
  - It reported **no P&L**.
  - The top 10 participants did 88% of the volume.
  - The token fell 60% during the experiment.
  - https://hummingbot.org/blog/does-community-based-market-making-work/
- Much of the 2020–22 Hummingbot activity was paid **liquidity-mining rewards**, not trading P&L. Hummingbot's own
  liquidity-mining paper warns about the adverse selection that tooling creates.
- Community interviews report "somewhat profitable, not substantially", better on stablecoin pairs, and with the bot
  switched off during sharp drops [anec].
- Their academy says "the optimal configuration that prints money" is a misconception.
- Reading: retail Avellaneda/pure-market-making bots on a VPS face a ~50–300ms network handicap against colocated
  makers. They survive only where competition is thin (small pairs, reward programs), and there inventory risk
  dominates.

### 1.4 What market making needs
- **Profit per round trip:** ~0.1–1.5bp at the best tiers, often ≤ the rebate.
- **Latency:** good enough to cancel before being picked off. On liquid crypto that means ≲10–50ms to the matching
  engine; equity races are won in microseconds (§3.4).
- **Fee tier:** maker rebate or 0, and a low taker fee for inventory dumps.
- **Queue position:** front of queue, or a venue where you are the only quoter.
- **Inventory discipline:** flatten within seconds to minutes (Menkveld).
- **Capital:** large enough to make thousands of trades a day worthwhile.

---

## 2. Order-book short-horizon signals

| Signal | Key source | Horizon / size | Notes |
|---|---|---|---|
| **Order-flow imbalance (OFI)** | Cont, Kukanov & Stoikov (2014) *J. Fin. Econometrics* 12(1) [peer] | **R² ≈ 65% at 10-second intervals, but CONTEMPORANEOUS.** OFI over an interval explains the price change over the *same* interval. | Not a forecast. The paper reports no lagged regressions, and autocorrelations at 10s "are small and quickly vanish". Excluding price-changing events, R² drops to 35–60%. https://arxiv.org/abs/1011.6402 |
| Trade-flow imbalance, crypto | Silantyev (2019) *Digital Finance* 1 [peer], BitMEX XBTUSD | Trade-flow imbalance explains *contemporaneous* price change better than OFI. Thin books. | Same: describes impact, not a forecast. |
| **Queue imbalance** | Gould & Bonart (2016) [wp], 10 Nasdaq stocks | Predicts the **direction of the next mid-price move**. Strong for large-tick stocks, moderate for small-tick. | Horizon = one tick move. A follow-up finds the effect fades after a couple of mid changes. https://arxiv.org/abs/1512.03492 |
| Deep OFI | Kolm, Turiel & Westray (2023) *Math. Finance* 33(4) [peer], 115 Nasdaq stocks | "Effective horizon … approximately **two average price changes**". | A deep-learning state of the art still only sees about 2 ticks ahead. |
| **Microprice** | Stoikov (2018) *Quantitative Finance* 18(12) [peer] | A better predictor of short-term prices than mid or weighted mid. A martingale built from imbalance and spread. | By construction it sits between bid and ask, so the predicted move is **≤ half the spread**: ≤ ~0.5bp on Vest BTC. A fair-value input for market makers, not a taker signal. |
| ML on 1s crypto book data | Bieganowski (2026) [wp], Binance perps 2022–25 | **3-second** horizon. Taker backtest positive on some coins (ROSE driven by one event on 2025-10-10). Maker variant not significant. **Latency not modelled ("upper bound")**. | https://arxiv.org/abs/2602.00776 |
| Cross-venue BTC | Albers et al. (2021) *Applied Math. Finance* 28(5) [peer] | Linear models explain **10–37% of 500ms** future returns. Taker profitability depends on the venue's fee regime. | A 500ms horizon is HFT territory. https://arxiv.org/abs/2108.09750 |
| Imbalance taker, BTC perp live | Albers et al. (2025) [wp] | **≈ +1bp gross per round trip**, about −2bp net at 1.5bp taker. | The cleanest real-money number we have. |
| **VPIN (toxicity)** | Easley, López de Prado & O'Hara (2012) vs Andersen & Bondarenko (2014 JFM; 2015 *Rev. Finance*) [peer] | Its predictive content for volatility is largely **mechanical** (trading intensity and bulk-classification errors). It peaked *after* the Flash Crash, not before. | Contested. At best a volatility/regime gauge, not a direction signal. https://www.kellogg.northwestern.edu/academics-research/research/detail/2015/assessing-measures-of-toxic-order-flow-and-early-warning |

**Can a human or a slow bot use these?** No, for three reasons:
1. The horizon is one or two mid changes (milliseconds to seconds on BTC). Human reaction plus clicking is about
   0.5–2s.
2. The expected move is a fraction of the spread, while Vest's taker round trip on BTC is ~3bp (F30).
3. On Vest specifically, the visible book is mostly the Vest market maker's ladder (smooth, repeating sizes; see
   research_vest.md).
   - Vest's imbalance reflects that maker's configuration and inventory skew, not organic supply and demand.
   - The information that moves Vest's mid comes from the external venues feeding the index.
   - Using Binance/CME flow to anticipate Vest's re-quote is exactly "exploit … latency … or differences among
     trading venues" (Prop Terms §5(m)). **Don't.**

The legitimate use is as a **fill-quality filter**: do not post a passive order on the side the flow is running
against, as in Cartea et al. 2018. That only matters for a bot that rests orders for seconds to minutes.

---

## 3. Other "scalping bot" families: real economics

### 3.1 Grid bots
- A grid is a ladder of buy-low/sell-high limit orders, which makes it a **short-volatility, mean-reversion bet**.
- It harvests range chop. In a trend it accumulates the losing side: below the range you hold all coin, above it
  you hold all cash.
- An arXiv analysis (2025, 2506.11921) [wp] shows the classic grid's expected value is **≈ 0 without trend
  information**, so it is negative after fees. The authors' own "dynamic grid" outperformance is in-sample backtest
  only. https://arxiv.org/abs/2506.11921
- hftbacktest's profitable "high-frequency grid" depends on the 0.5bp rebate, sub-second requoting and a live latency
  model [docs].
- On Vest: 0 maker fee helps, but there is no rebate. Our F30 shows minute reversion of ≤0.5bp, and stop/exit legs
  pay taker costs. **Not an edge.**

### 3.2 Martingale / DCA "safety order" bots
- Doubling down cannot change the expected value of a fair or negative game (optional stopping theorem). It only
  reshapes the distribution: high win rate, rare total loss.
- Optimising the parameters "pushes [the tail] outside the observed sample" [anec, but mathematically correct].
- Vendors (KuCoin, 3Commas, Pionex) market these bots by win rate [vendor].
- On a funded account with a **static 2–4% drawdown floor**, a martingale is a guaranteed eventual breach.
  **Not feasible.**

### 3.3 Funding-rate arbitrage / basis carry
- **Real premium, but not scalping and compressing:**
  - Perp/futures carry averaged >10% p.a. with spikes of 40–60%. It is driven by retail leverage demand and scarce
    arbitrage capital, and a high carry predicts crashes (Schmeling, Schrimpf & Todorov, BIS WP 1087) [wp].
  - Perp–spot deviations **shrink over time** (He, Manela, Ross & von Wachter, arXiv 2212.06888) [wp].
  - Practitioner figures show heavy compression (median annualised funding 13.4% in 2024 → 2.8% in 2025 → 0.6% in
    2026 in one non-peer-reviewed series). BitMEX's 2025 reports say automation collapsed funding yields [vendor].
- It needs two legs: short the perp and long spot or another perp elsewhere.
- **Vest's funding formula has a 10.95%/yr base for crypto** (hourly; H=24): longs pay that when the premium is
  inside the clamp. But the live rate is often negative: the ticker showed −0.003%/h on 2026-12-14.
- Own capital: a short-Vest-perp / long-spot-elsewhere carry is legitimate, but it is a yield trade, not scalping.
- Funded accounts: **do not.** Offsetting a simulated funded position with real capital elsewhere risks the
  "economic substance / program abuse" clause, and the drawdown floor still sees the unhedged leg.

### 3.4 Cross-exchange / latency arbitrage
- Aquilina, Budish & O'Neill (2022, *QJE*) [peer], LSE FTSE-100:
  - About **one race per minute per symbol**, averaging **79 microseconds**.
  - The **top 6 firms win >80%** of races.
  - Races are worth about a 0.5bp "tax" on all volume.
  - https://www.nber.org/papers/w29011
- Retail cannot compete, and on Vest it is explicitly banned (§5(m)). Vest also caps prints at ±25–50bp around the
  index. **Not feasible.**

### 3.5 Liquidation-cascade hunting
- Hyperliquid data (Jia et al.):
  - Liquidations pay **~20× the voluntary half-spread**.
  - Post-trade moves after them are an order of magnitude larger and *revert*: loss-realising closes and forced
    exits are followed by reversal for every group.
  - So whoever *provides liquidity* to forced sellers earns a premium.
- The Oct-10-2025 cascade ($19B liquidated, auto-deleveraging, market makers stepping back) shows the timing risk.
  - The bid you rest can be filled at the start of a 10–15% move.
  - One study found no early-warning variable across all 7 BTC cascades of 2022–25.
- Our own tests point the same way:
  - F32 and F34: market-buying volume-climax flushes loses.
  - F14 and F17: big 30m–1h candles *continue*.
  - So a "hunt" that buys after the flush is already falsified.
- Still untested: **passive** liquidity provision placed *before* the flush at a fixed distance (idea T2). That is
  the only form consistent with the market-maker evidence.

### 3.6 Statistical-arbitrage pairs at minute horizons
- Fil & Kristoufek (2020) *IEEE Access* [peer], 26 Binance coins: distance and cointegration pairs at
  5m/1h/1d "underperform classical benchmarks". Results are "quite sensitive to … transaction costs or execution
  windows". The 5-minute variant looked best gross.
- BTC→ETH lead-lag: intraday traders "can barely exploit" it, and the lead alternates (Sifat et al. 2019) [peer].
- On Vest each pair trade pays two spreads (~3bp + 3bp round trip on BTC/ETH). **Not feasible.**

### 3.7 Mean reversion around VWAP / minute reversal
- Our own F30: 15m autocorrelation is negative in 56/58 Vest markets but worth ≤0.5bp vs 1–8bp costs.
- Drift bursts mostly revert (Christensen, Oomen & Renò 2022) [peer], but they are rare (about one a week per
  asset) and already part of our failed sweep-fade tests. **Not feasible as a taker strategy.**
- As a maker strategy it collapses into market making (§1), with the adverse selection we already saw in F9.

### 3.8 Why most retail scalpers and bots lose (evidence)
- **Barber, Lee, Liu & Odean (2014) *J. Fin. Markets*** [peer], all Taiwanese day traders: **<1% predictably
  profitable** net of fees. Later versions: 97% can expect to lose.
  https://ideas.repec.org/a/eee/finmar/v18y2014icp1-24.html
- **Chague, De-Losso & Giovannetti (2019, "Day trading for a living?")** [wp], Brazilian mini-index futures
  2013–15: of those who persisted ≥300 days, **97% lost money**, and only ~0.4–1.1% earned more than a bank teller
  or the minimum wage. https://ideas.repec.org/p/spa/wpaper/2019wpecon47.html
- **ESMA (2018)** [regulator]: **74–89%** of retail CFD accounts lose, with average losses of €1.6k–29k per client.
  https://www.esma.europa.eu/node/84933
- **Jia et al. (2026)** [peer conf.], the mechanism on a crypto perp venue: retail lost $1.11B through three channels:
  - fees, $725M (2.99bp of their volume);
  - forced exits, $226M net (they are 96% of liquidation volume);
  - immediacy, $154M net (2.43bp execution cost; they open *with* recent returns while the profitable groups open
    against them).
- **Bot-specific** studies with real account data don't exist. "73% of bot accounts fail in 6 months" is untraceable
  [vendor/anec], so ignore it.
- **The structural reasons bots lose:**
  - (i) Backtests that fill limit orders on a touch with no slippage. freqtrade's docs: "All orders are filled at the
    requested price (no slippage) as long as the price is within the candle's high/low range". Nautilus' Python
    default fill model has `prob_fill_on_limit=1.0`, i.e. a touch fills.
  - (ii) Latency ignored (hftbacktest shows it flips the sign).
  - (iii) Taker fees and spread on every leg.
  - (iv) Parameter overfitting.
  - (v) Leverage plus tight stops, so noise becomes forced exits.

---

## 4. The common thread among profitable scalpers

| Edge source | Real? | What it needs | Typical size |
|---|---|---|---|
| **Liquidity provision (spread + rebate)** against uninformed flow | Yes; the main one | Low latency to cancel, queue priority, top or zero fee tier, fast inventory flattening, high message rate | 0.1–1.5bp per round trip, thousands per day; often ≤ the rebate |
| **Speed / latency arbitrage** | Yes, winner-take-most | Colocation, microwave links, FPGA; ~6 firms win | ~0.5bp "tax" on all volume (equities) |
| **Information / short-term signal** (OFI, cross-venue lead-lag, proprietary flow) | Yes, but horizon seconds | Same infrastructure as market making. Used mostly to *avoid adverse selection* rather than to take | ≤ half-spread per event; about +1bp gross per round trip on BTC, negative after taker fees |
| **Inventory / liquidity risk premia** (buy from forced sellers, absorb imbalances, hold for minutes to hours) | Yes; the only one that does **not** need speed | Balance sheet, tolerance for being run over in cascades, discipline | Larger per trade (bps to tens of bps), lumpy, fat left tail |
| **Structural carries** (funding, basis) | Yes, compressing | Two venues, capital, a hedge | Was ~10%/yr, now low single digits |
| Signal-free retail patterns (grids, martingale, chart scalps) | No | — | ≤0 after costs |

So the edge in scalping is mostly **paid-for immediacy collected by whoever is fastest and cheapest to trade**. The
only edge a slow trader can share in is the **risk-bearing one**: providing liquidity to forced or impatient flow
and holding it for minutes to hours. That is a different strategy from scalping, with a fat left tail. It is also
what Vest's own market maker is set up to collect.

---

## 5. Verdict for Vest

Vest facts that matter:
- Maker fee **0** (no rebate). Taker 1bp crypto, 0.25bp index.
- Spreads: BTC ~0.9–1.2bp, ETH ~1.2–1.5bp, NQ ~0.75–1.1bp, gold ~1.6–1.9bp.
- Order types: ALO post-only, GTC, and limit TP/SL.
- TP/SL trigger on mid. Prints are capped at ±25–50bp around the index.
- A Vest-run market maker quotes around an external index.
- **Funded fills are simulated.** `/v3/ticker/24hr` splits volume into live/funded/eval, and the Terms allow Vest to
  model queue priority, partial fills and latency.
- No API on funded accounts.
- §5(m) bans latency and venue-difference exploitation, and §5 bans self-matching and payout-gaming hedges.

### (a) Funded account, manual execution from bot signals
- **Feasible:**
  - **Maker execution overlay on signals that already have an edge at ≥30-minute horizons**, i.e. cascade_fast
    longs, ~+0.1R with ≥50bp stops.
    - Enter with an ALO limit at or near the bid instead of a market order.
    - Exit targets as resting limit TPs, which is already how we model them.
    - Saving ≈ half-spread + 1bp taker ≈ 1.5bp per entry ≈ **0.02–0.04R** on a 50bp stop. Small but free, *if*
      adverse selection doesn't eat it. F9 showed it did for sweep fades. Momentum entries may fare differently,
      because a pullback fill is not necessarily a failed signal. Needs a test (T1).
- **Maybe (test before believing):**
  - **Pre-placed passive bids for forced flow (T2).** A human can rest a GTC limit order well below price with a
    bracket, refreshed a few times a day. This is the "inventory risk premium" edge from §4 and needs no speed.
  - Expect it to fail in trend crashes, and it overlaps F32/F34, which are negative. Low prior: ~20–30%.
- **Not feasible:**
  - Anything at a seconds horizon (order-book signals, spread capture).
  - Anything that depends on how Vest's *simulated* funded fills behave differently from the live book. Exploiting
    the simulator would fall under §5(m) "technical errors". We may *measure* the fill rules, but only to model them
    honestly.

### (b) Own-capital (Primary) account, if Vest's API arrives
- **Feasible:**
  - Fully automated version of T1: post-only entries with a timeout and fallback to market, plus limit exits.
  - Funding carry as a separate, non-scalping yield trade (short Vest crypto perp when funding is positive, hedged
    elsewhere), sized by the recorded `oneHrFundingRate`.
- **Theoretically possible, low expected value:** a small inside-spread quoting bot on BTC/ETH/NQ, in the spirit of
  Avellaneda–Stoikov/GLFT with an imbalance filter.
  - Against: 0 rebate (vs the 0.5bp that made the Binance examples work), a ~1bp spread and an informed index.
  - Albers et al.'s best model is about −0.3bp per round trip without rebates.
  - Our only advantage would be thin competition: Vest's own market maker may be the only other quoter, and live
    flow may be retail.
  - It only works if quotes move with the external index within ~100ms. A quoter whose edge comes from Vest's market
    maker being slower is in the §5(m) grey zone.
  - **Do not build unless T3 shows positive markouts for a resting order at the touch on Vest's *live* book, and
    Vest confirms in writing that index-referenced quoting is allowed.**

### (c) Not feasible on Vest (any account)
- OFI, microprice or queue-imbalance *taker* scalps: edge ≤ half-spread at a seconds horizon.
- Cross-venue or latency arbitrage, including fading Vest-only wicks toward CME/Binance (banned).
- Grid and martingale/DCA bots (no edge, and the tail is incompatible with a static drawdown floor).
- Minute-level pairs or stat-arb (two spreads per trade).
- VWAP/minute mean-reversion as a taker (≤0.5bp edge).
- Self-matching, cross-account offsetting or payout-gaming (permanent ban).

### Concrete tests (all terms-compliant; data from Vest's public WS: `@depth`, `@trades_batch`, `@ticker`)

**T1. Maker-entry overlay for cascade_fast (the cheapest real use of 0% maker).**
- Rule:
  - On a signal, post ALO buy at best bid (variant: mid − k·spread, k ∈ {0, 0.5, 1}).
  - Cancel after T ∈ {1, 3, 10} minutes.
  - On no fill, either skip or fall back to market.
- Compare with the market-entry baseline on the same signals:
  - fill rate;
  - **conditional** R of filled vs unfilled signals (the adverse-selection check);
  - net R per signal, *counting missed winners*.
- Backtest it now on 1m Binance/Vest data with a strict trade-through fill rule (low ≤ limit − 1 tick).
- Validate the fill rule forward on recorded Vest `@trades_batch` prints.
- Pass: net R per *signal* improves by ≥0.02R in dev and on forward data, and the filled-trade R is not lower than
  the baseline.

**T2. Passive liquidity-provision ladder (inventory-premium idea).**
- Rule:
  - Every N hours (N ∈ {4, 8}, human-feasible), rest one GTC buy on BTC/ETH at mid − d·ATR(1h) (d ∈ {2, 3, 4}).
  - Attach a TP at the pre-fill mid (limit, maker) and an SL at d·ATR further down. Time stop 6–16h.
  - Optional *slow* context filter: skip when the 24h trend is strongly down. No seconds-level external signals.
- Measure:
  - markouts at 5/30/120 minutes after the fill vs the stop/target geometry;
  - results with and without the 2025-10-10 episode.
- It can be backtested on existing 1m data (trade-through fills), so a forward record is not needed first.
- Pass: the PROTOCOL gate (IS/OOS > 0, 2× cost stress, beats random-time limit bids at the same distance by >0.1R).
- Prior: low.

**T3. Measure Vest's microstructure (for cost modelling and to decide (b); no trading).**
- Record for BTC, ETH, NQ, ES and gold for ≥2 weeks:
  - `@depth` (every update, top 5 levels);
  - `@trades_batch` (price, size, aggressor side if present);
  - `@ticker` (indexPrice, markPrice, oneHrFundingRate, `imbalance`, whose meaning must be checked).
- Compute:
  - spread and depth by hour;
  - trade size distribution and share of volume by aggressor;
  - **1s/5s/60s/5m markouts of trades through the touch**, i.e. what a resting order at the bid/ask would earn per
    fill;
  - how often the touch is hit vs re-quoted, and the lag of Vest's mid behind indexPrice. The lag is *descriptive
    only*, to judge adverse selection; never a trading signal.
- Decision: if touch-fill markouts at 60s are ≤ −0.5bp, close the door on Vest market making for good.

**T4. Simulated-fill rules on a funded account (honest modelling, not exploitation).**
- Place a few minimum-size ALO orders by hand and log the timestamp, price, and when and how they fill vs the
  recorded book and trades. Does a fill need a trade-through, does queue position matter, are partial fills possible?
- Use the result only to set the backtester's maker fill model. If the simulator fills more generously than the live
  book, do **not** build a strategy on that difference (§5(m)).

**Data we need (all public, already reachable):**
- Vest WS `@depth`, `@trades_batch`, `@ticker` and `@kline_1m` for BTC-PERP, ETH-PERP, NDX-USD-PERP, SPX-USD-PERP
  and GC-PERP, stored as Parquet with exchange `tsMs` plus local receive time.
- `/v3/ticker/24hr` volumeBreakdown snapshots hourly (live vs funded vs eval share).
- `oneHrFundingRate` hourly (no public history endpoint, so we must record it ourselves).
- Optional slow context: Binance futures liquidation and OI series from data.binance.vision (already used in F26).

---

## Sources

**Market making and queue position**
- Avellaneda & Stoikov 2008: https://math.nyu.edu/~avellane/HighFrequencyTrading.pdf
- Guéant, Lehalle & Fernandez-Tapia 2013: https://arxiv.org/abs/1105.3115
- Cartea, Donnelly & Jaimungal 2018: https://ideas.repec.org/a/taf/apmtfi/v25y2018i1p1-35.html
- Lehalle & Mounjid: https://arxiv.org/abs/1610.00261
- Moallemi & Yuan: https://www.econbiz.de/Record/a-model-for-queue-position-valuation-in-a-limit-order-book/10012953025
- Menkveld 2013: https://econpapers.repec.org/RePEc:eee:finmar:v:16:y:2013:i:4:p:712-740 (working paper figures: https://econpapers.repec.org/RePEc:tin:wpaper:20110076)
- Baron, Brogaard, Hagströmer & Kirilenko 2019: https://ideas.repec.org/a/cup/jfinqa/v54y2019i03p993-1024_00.html
- Aquilina, Budish & O'Neill 2022: https://www.nber.org/papers/w29011
- Albers et al. 2025, "Market Maker's Dilemma": https://arxiv.org/abs/2502.18625

**Order-book signals**
- Albers et al. 2021: https://arxiv.org/abs/2108.09750
- Cont, Kukanov & Stoikov 2014: https://arxiv.org/abs/1011.6402
- Gould & Bonart: https://arxiv.org/abs/1512.03492
- Kolm, Turiel & Westray 2023: https://papers.ssrn.com/abstract=3900141
- Stoikov 2018: https://ideas.repec.org/a/taf/quantf/v18y2018i12p1959-1966.html
- Silantyev 2019: https://ideas.repec.org/a/spr/digfin/v1y2019i1d10.1007_s42521-019-00007-w.html
- Bieganowski 2026: https://arxiv.org/abs/2602.00776
- VPIN dispute: https://www.kellogg.northwestern.edu/academics-research/research/detail/2014/vpin-and-the-flash-crash/

**Perp venue microstructure and retail outcomes**
- Jia, Moallemi, Wang & Zeng 2026: https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.AFT.2026.36 (full version: SSRN 7270041)
- Barber, Lee, Liu & Odean: https://ideas.repec.org/a/eee/finmar/v18y2014icp1-24.html
- Chague, De-Losso & Giovannetti: https://ideas.repec.org/p/spa/wpaper/2019wpecon47.html
- ESMA 2018: https://www.esma.europa.eu/node/84933

**Open-source docs**
- hftbacktest: https://hftbacktest.readthedocs.io/en/latest/tutorials/Market%20Making%20with%20Alpha%20-%20Order%20Book%20Imbalance.html ; https://hftbacktest.readthedocs.io/en/latest/tutorials/Impact%20of%20Order%20Latency.html ; https://hftbacktest.readthedocs.io/en/latest/tutorials/High-Frequency%20Grid%20Trading%20-%20Comparison%20Across%20Other%20Exchanges.html
- Hummingbot: https://hummingbot.org/blog/does-community-based-market-making-work/ ; https://docs.hummingbot.org/strategies/avellaneda-market-making
- freqtrade backtesting assumptions: https://www.freqtrade.io/en/stable/backtesting/
- Nautilus fill models: https://nautilustrader.io/docs/latest/concepts/backtesting/fill-models/

**Other bot families**
- Grid EV: https://arxiv.org/abs/2506.11921
- Pairs: https://ieeexplore.ieee.org/document/9200323
- Carry: BIS WP 1087 (Schmeling, Schrimpf & Todorov); https://arxiv.org/abs/2212.06888 ; BitMEX derivatives reports [vendor] https://www.bitmex.com/blog/2025q3-derivatives-report
- Oct-2025 cascade: https://www.fticonsulting.com/insights/articles/crypto-crash-october-2025-leverage-met-liquidity

**Caveats**
- Several items were read only as abstracts or secondary summaries:
  - Menkveld's per-trade figures (working-paper version);
  - Moallemi & Yuan's magnitude;
  - Gould & Bonart's details;
  - the Kolm horizon.
- The Albers 2025 and hftbacktest numbers were read from the documents themselves. The hftbacktest numbers are
  simulated and use a rebate we don't have.
- The note in research_literature.md that "liquidations move perp prices less and drawdowns mean-revert"
  (Gornall et al.) refers to *basis* drawdowns (perp vs spot), not to price reversal after liquidations. Don't use
  it as evidence for fading cascades.
