# Literature research: short-horizon effects for BTC/ETH perps, NQ/ES index perps, gold (Vest)

Written 2026-12-14 by the literature researcher. Research only: no backtests were run and no code was changed.
Sources are peer-reviewed journals, central-bank/BIS/Fed working papers, SSRN/NBER/arXiv papers by credentialed authors with real data. Where a source is weaker (low-tier venue, unrefereed draft), it is flagged **[weak]**. Effect sizes are as the authors report them, usually before costs.

---

## 0. Bottom line (read first)

1. **Our working crypto effect (continuation after an extreme 30m–1h candle with a volume spike) agrees with the crypto literature, and the literature suggests ways to sharpen it.** Bitcoin intraday momentum is strongest when the trigger period has the highest volume or volatility (Shen, Urquhart & Wang 2022). Jumps "induce a persistent change in the price" (Scaillet, Treccani & Trevisan 2020). The return × volume interaction predicts returns, and short-term *reversal* profits sit in LOW-volume pairs (Bianchi, Babiak & Dickerson 2022). Abnormal-return days continue intraday and into the next day (Caporale & Plastun 2020). Three refinements follow: (a) measure "extreme" against the time-of-day volatility profile; (b) separate deleveraging candles (open interest falling) from new-positioning candles (OI rising); (c) exit before the 24-hour "anniversary" of the trigger candle, when a documented salience reversal kicks in (Fracassi & Kogan 2022).
2. **Minute-scale bursts tend to REVERT** (Christensen, Oomen & Renò 2022, "drift bursts"; strongest for high-volume down-bursts), while hour-scale moves in crypto continue. That is consistent with our 1m–15m sweep tests being random, and with the 30m–1h effect working.
3. **Equity indices behave the opposite way to crypto.** Since the 2000s, index returns are negatively autocorrelated around the world (Baltussen, van Bekkum & Da 2019, JFE). Dealer long gamma (the usual regime, now amplified by 0DTE options) produces intraday *reversal*; momentum appears only when dealer gamma is negative (Baltussen, Da, Lammers & Martens 2021; Dim, Eraker & Vilkov 2024; Adams, Fontaine & Ornthanalai 2024). This explains why our index continuation, ORB and intraday-momentum tests failed. The testable flip side is fading extreme index moves in calm regimes.
4. **Several well-known effects have decayed, which matches our own failures.** The pre-FOMC drift has essentially gone since 2016 (Kurov, Wolfe & Gilbert 2021). The overnight drift has been flat at the European open in 2021–25 (NY Fed, Liberty Street, Jul 2026). The last-half-hour intraday momentum fails out of sample (Rosa 2022). The pre-announcement macro drift weakened once release policies were tightened ("Drift Begone!", Kurov, Sancetta & Wolfe 2022). The FOMC-cycle pattern reversed sign in 2017–21 (Knox & Vissing-Jorgensen 2026).
5. **Funding, OI and basis: the academic evidence for directional short-horizon prediction is thin.** The best-supported claim is that a high carry/basis predicts crash risk (Schmeling, Schrimpf & Todorov, BIS WP 1087). Reversal after *extreme negative* funding has one weak-venue study behind it. Funding is clamped at the 0.01% default most of the time, so the signal fires rarely. Use these mostly as filters, not standalone signals.
6. **Gold:** the short-horizon literature is old or thin. The overnight-positive / NY-day-negative asymmetry is documented for 1985–2012 but weakening. The London-fix leakage was pre-2015, under the old fixing that has since been replaced. Macro news is absorbed within minutes, with no drift. Gold is a low priority for new signals; it is better used as a port-over test of H1/H2.

---

## 1. Evidence by research question

### 1.1 Crypto: continuation vs reversal after large moves, volume spikes, liquidations

| Paper | Venue | Sample | Finding | Horizon | Relevance |
|---|---|---|---|---|---|
| Shen, Urquhart & Wang (2022) "Bitcoin intraday time series momentum" | *Financial Review* 57(2):319–344 | BTC intraday, multi-year to ~2020 | The first half-hour return predicts the last half-hour, in and out of sample. **Stronger when the first session has the highest volume or volatility.** Economic gains are largest in downturns. Attributed to liquidity provision. | intraday (hours) | Supports the volume-spike condition in our working effect |
| Caporale & Plastun (2020) "Momentum effects in the crypto market after one-day abnormal returns" | *Financial Markets & Portfolio Mgmt* 34:251–266 | BTC, ETH, LTC, 2015–2019 | Hourly returns on abnormal-return days are significantly larger in the direction of the move, can be detected before the day ends, and **continue the next day**. Exceptions: BTC after *positive* and ETH after *negative* abnormal days showed contrarian effects. | hours to 1 day | Direct support for continuation. Mixed long/short asymmetry, so test the sides separately |
| Scaillet, Treccani & Trevisan (2020) "High-frequency jump analysis of the bitcoin market" | *J. Financial Econometrics* 18(2) | Mt.Gox tick data, 2011–2013 | Jumps are frequent and cluster, are preceded by abnormal order flow, and **induce a persistent change in price** (no systematic reversal) | minutes to hours | Information-type jumps persist |
| Wen, Bouri, Xu & Zhao (2022) "Intraday return predictability in crypto markets: momentum, reversal, or both" | *N. Am. J. Econ. & Finance* 62:101733 | BTC high-frequency, Mar 2013–May 2020 | Both intraday momentum and reversal exist. **Large intraday jumps, FOMC days and liquidity change the pattern.** | intraday | Conditioning matters, so state-dependent rules are justified |
| Bianchi, Babiak & Dickerson (2022) "Trading volume and liquidity provision in cryptocurrency markets" | *J. Banking & Finance* 142:106547 | Many pairs, 2017–2020 daily | Reversal (liquidity-provision) returns are concentrated in **low-volume** pairs. Lagged return × volume has significant predictive content. | daily | High-volume moves are less likely to reverse, consistent with our "fade loses" |
| Christensen, Oomen & Renò (2022) "The drift burst hypothesis" | *J. Econometrics* 227(2):461–497 | Tick data across equities, FI, FX, commodities | Drift bursts happen ~once a week per asset. **Most revert** ("flash crashes"). Reversal is strongest for negative bursts with large volume. | minutes to ~1h | Explains why minute-scale continuation fails. Warns that some volume-spike candles are liquidity events that revert |
| Gornall, Rinaldi & Xiao (2025) "Perpetual futures and basis risk" | AEA 2026 program paper (UBC/CUHK) | Perps vs quarterlies, BitMEX and others | Perps are 49–83% tighter than quarterlies and dampen extreme dislocations. Liquidations move perp prices less, and perp drawdowns mean-revert quickly. | hours | Liquidation-driven drops are the likeliest to revert. Motivates the OI split (H1c) |
| Fracassi & Kogan (2022) "Pure Momentum in Cryptocurrency Markets" | SSRN 4138685 (Coinbase Inst./UT Austin, Reichman/Wharton) | 138 coins, Coinbase hourly and 15m, Jul 2015–Dec 2021 | The 1h return **exactly 24h ago negatively predicts the current hour** (a 1% lag-24 move → −3.4bp now). No effect at lags 22–23; it fades within ~4h and is stronger with volume. Investors react to the salient "24h change" figure. Long-short Sharpe 2.7–3.5 *before costs*; significant in the last 4 sample years. | the hour at t+24h | Exit continuation trades before ~t+23h. Too small to trade alone (~8bp after a 2.5% candle) |
| Lee & Wang (2024) "Variance decomposition and cryptocurrency return prediction" | *JFQA* | 100 coins, high-frequency | **Positive-jump variance predicts lower subsequent returns** (cross-section, weekly) | ~1 week | Don't extend longs after up-jumps past ~1 day |
| Baur & Dimpfl (2018) "Asymmetric volatility in cryptocurrencies" | *Economics Letters* 173 | Many coins, daily | Inverted leverage effect: positive shocks raise volatility more than negative ones | daily | Up-moves are where the "FOMO" dynamics are. Consistent with longs working better for us |
| Chen, Lepori, Tai & Sung (2022) "Can salience theory explain investor behaviour? Evidence from crypto" | *Int. Rev. Financial Analysis* | Cross-section | +1 SD salience → −0.41% next week, **micro-caps only** | weekly | Not relevant for BTC/ETH at <1 day |
| Liu & Tsyvinski (2021) "Risks and returns of cryptocurrency" | *Review of Financial Studies* 34(6) | BTC, ETH, XRP, 2011–2018 | Strong time-series momentum at 1–4-week horizons. Investor attention predicts returns. | weeks | Background: crypto is a momentum asset at most horizons above minutes |

**Liquidation cascades.** Event-level work is new and mostly descriptive. Two arXiv papers (2607.27070 and 2608.03616) study seven BTC cascades from 2022–25 and find no early-warning variable that works across all events: endogenous cascades show critical slowing down, while exogenous (tariff/news) ones don't. No credible paper measures post-cascade hourly returns. Combined with Gornall et al. and Christensen et al., the best reading is that **pure deleveraging moves (OI collapsing) mean-revert faster than information moves (OI stable or rising)**. That is a hypothesis to test, not a fact.

### 1.2 Crypto: time-of-day, day-of-week, US hours, weekends

- **Hour of day predicts volume and volatility, not return direction.** This holds especially since the Jan-2024 spot ETFs: Schmidt & Kraft (SSRN 7384239) use DST shifts and find BTC activity anchored to the New York clock. Lee & Lee (SSRN 6713392, diff-in-diff) find no change in US-hours returns; the volatility spike is concentrated at 09:30–10:00 ET, the only window that survives multiple-testing correction. Volume clusters at 15:00–16:00 ET, the ETF NAV benchmark window ("Trading to the fixing", *Finance Research Letters* 2026). An early claim that "95% of BTC return happens in ETF hours" covered only Jan–Mar 2024 **[weak, short sample]**.
- **Volatility and liquidity periodicity** (Hansen, Kim & Kimbrough, arXiv 2109.12142): strong hour-of-day and day-of-week patterns in volatility and illiquidity. Binance illiquidity is ~30% higher during East-Asian night. Bursts at funding times. **Implication:** our "body > 2–2.5× ATR" threshold flags far more US-open and macro-release candles than Asia-night candles. A diurnally normalised threshold (Andersen & Bollerslev 1997, *J. Empirical Finance*) makes the signal homogeneous.
- **Day-of-week return effects are mostly a mirage.** Aharon & Qadan (2019, *FRL*) find no classic day-of-week effect in BTC returns, but lower weekend risk. Kahraman & Kök (2024) find no persistent day-of-week or month-of-year return effects; Monday has the highest volatility. A 2026 *FRL* paper using hourly data finds apparent weekday effects come from a few specific hours (e.g. BTC Monday 06:00 and 18:00 UTC) and don't persist. Weekend volume is at record lows post-ETF.
- **Quarter-hour effect** (Kim & Hansen, arXiv 2607.09426, 2026; Hansen is a top econometrician): on six Binance perps, volume and volatility bursts at 1m, 5m and 15m marks are driven by algorithms. **Opening returns are predictable out of sample, and opening order imbalance predicts returns over 4–12 hours.** Effects are much weaker at finer clock frequencies. Funding-settlement quarter-hours are excluded. Effect sizes after costs are not reported in the abstract. → H6.
- **Crypto weekend → Monday equities** (Mourey, Shahrour & Şoiman 2025, *Finance Research Letters* 86, 108661): **negative** weekend crypto returns (top-20 coins) significantly predict Monday equity declines (Nasdaq, Russell 2000, S&P sectors). Positive weekend returns have no effect. The link strengthens markedly after the May-2022 LUNA collapse. → H4.
- **Funding-settlement times (00/08/16 UTC):** no credible evidence of directional price pressure (only an unrefereed event study, which found volume and range rise but not direction). Skip.

### 1.3 Crypto: funding, open interest, basis/premium, stablecoins, BTC→ETH

- **Schmeling, Schrimpf & Todorov, "Crypto carry"** (BIS WP 1087, 2023, rev. Oct 2025; INFORMS/*Management Science* version): the futures–spot carry averages >10% p.a. and spikes to 40–60%. It is driven by trend-chasing retail demand for leverage and scarce arbitrage capital, not by interest rates. **A high carry predicts future price crashes** and coincides with a higher price of crash insurance. → crowding filter in H1d.
- **He, Manela, Ross & von Wachter, "Fundamentals of Perpetual Futures"** (arXiv 2212.06888, v6 Aug 2024): perp–spot deviations are large (mean absolute ~60–90% p.a.), co-move across coins and **shrink over time**. Arbitrage Sharpe ratios are high, but this needs a spot leg (a cross-venue hedge, which is not allowed for us). Not directional.
- **Christin, Routledge, Soska & Zetlin-Jones, "The crypto carry trade"** (CMU WP 2022): in-sample carry Sharpe 7–10. A 2025 arXiv survey (2510.14435) notes **carry profits compressed sharply since 2024**.
- **Extreme funding → returns:** Memon, Anklesaria-Dalal & Mishra (2026, *AIJMR*) **[weak venue]** use Binance intraday data: **extreme negative funding → +0.506% average 24h BTC return**, with no effect after extreme positive funding. Shek (SSRN 7529458, 18 Binance perps): the speed at which funding extremes normalise depends on volatility (median 27h in high-volatility events vs 3h in low). Yang (SSRN 7397158): signed funding effects don't survive familywise-error correction. Liu (SSRN 7736138, Nov 2026, 30 Binance perps 2020–26) is about funding as a cost to factor strategies. Funding sits at the 0.01% clamp most of the time (e.g. 78% of Q3-2025 on BitMEX), so extremes are rare. → H5, low confidence.
- **Open interest:** no peer-reviewed paper shows OI levels predict short-horizon BTC returns. Chen et al. (arXiv 2102.04591) document BitMEX liquidations of ~3.5% (longs) and ~1.9% (shorts) of OI per day and implied leverage of ≥58×, but don't test return prediction. Treat OI as a **state variable** for classifying moves (H1c), not as a signal.
- **Stablecoins:** Wei (2018, *Economics Letters* 171) finds Tether grants don't predict BTC returns (they predict volume). Griffin & Shams (2020, *JF*) find Tether flows were timed after BTC declines and followed by price support in 2017–18, a period-specific manipulation finding. Later work is descriptive or weekly. **Not usable at intraday horizons. Skip.**
- **BTC→ETH spillovers:** Sifat, Mohamad & Shariff (2019, *Research in Int. Business & Finance* 50:306–321), hourly and daily: intraday traders "can barely exploit" BTC–ETH price discovery, and the lead alternates. BTC→alts Granger causality exists for illiquid alts, not ETH. **Low priority** (H9, optional).
- **Macro news and crypto:** Benigno & Rosa (2023, NY Fed SR 1052) find BTC is orthogonal to US macro news except CPI. Newer work finds reactions in the first ~30 minutes (−24bp per 1 SD inflation surprise). No post-announcement drift is documented.

### 1.4 Index futures (NQ/ES)

| Effect | Key papers | Status 2018+ | Our tests |
|---|---|---|---|
| Market intraday momentum (rest of day → last 30 min) | Gao, Han, Li & Zhou (2018 *JFE*); Li, Sakkas & Urquhart (2022 *J. Financial Markets*, 16 countries); Baltussen, Da, Lammers & Martens (2021 *JFE*, 60+ futures 1974–2020) | Present when dealer gamma is **negative**, absent when positive (Baltussen et al.). **Out-of-sample failure** for the overnight→last-half-hour variant (Rosa 2022, *J. Futures Markets* 42(12)). | FAILED (consistent) |
| Gamma, 0DTE and intraday reversal | Dim, Eraker & Vilkov (2024, SSRN 4692190); Adams, Fontaine & Ornthanalai (2024, Bank of Canada) | Positive market-maker gamma → stronger intraday **reversal**; negative → momentum. Higher net gamma → stronger reversal in E-mini order flow. Magnitude is small (Cboe estimates net 0DTE gamma at 0.04–0.17% of daily ES liquidity). | → H2 |
| Index serial dependence | Baltussen, van Bekkum & Da (2019 *JFE* 132(1):26–48), 20 indices in 15 countries | Positive until the 1990s, **negative since the 2000s**, linked to indexing (futures, ETFs) | Explains failed index continuation. → H2 |
| Reversal after large opening moves | Grant, Wolf & Yu (2005 *JBF* 29(5)), S&P futures 1987–2002 | Significant reversals, stronger after large **up** opens, but **sharply reduced after transaction costs** | Old. Wide stops needed |
| Overnight vs intraday | Lou, Polk & Skouras (2019 *JFE*); Boyarchenko, Larsen & Whelan (2023 *RFS* 36(9)) | Overnight drift ~3.7% p.a., concentrated at the 02:00–03:00 ET European open, **largest after sell-offs** (inventory risk from closing imbalances). **Flat in 2021–25** (Liberty Street, Jul 2026). | Unconditional overnight drift FAILED. Conditional-on-sell-off is untested → H3 |
| Pre-FOMC drift | Lucca & Moench (2015 *JF*): +49bp in the 24h before FOMC, 1994–2011 | Limited to press-conference meetings in 2011–17 (Boguth, Grégoire & Martineau 2019 *JFQA*). **Essentially disappeared after 2015** (Kurov, Wolfe & Gilbert 2021 *FRL* 40). Pan & Peng (2026 WP, AFA 2026) find a Treasury drift on day −1 that leads the equity drift. | Not tested. Low priority |
| FOMC cycle (even weeks) | Cieslak, Morse & Vissing-Jorgensen (2019 *JF*) | **Opposite sign in 2017–21** (Knox & Vissing-Jorgensen, FEDS 2026-023) | Skip |
| Pre-announcement drift (macro news) | Kurov, Sancetta, Strasser & Wolfe (2019 *JFQA* 54(1)): in 2008–14, 9 of 20 releases drift starting ~30 min early (~40% of the total move) | Reduced by release-policy changes ("Drift Begone!", Kurov, Sancetta & Wolfe 2022, *J. Int. Money & Finance* 128) | Skip (Vest also cuts leverage at news) |
| Pre-announcement premium (NFP, ISM, GDP, FOMC) and days after VIX spikes | Hu, Pan, Wang & Zhu (2022 *JFE* 145(3)) | Large overnight returns before major releases, comparable to post-2011 pre-FOMC returns. **Abnormally large returns on days following large VIX spikes.** | → H3 (VIX-spike leg), H8 |
| Turn of month | Etula, Rinne, Suominen & Vaittinen (2020 *RFS* 33(1)) | Price pressure before month-end from pension/dividend cash needs, then reversal at the turn | Multi-day. Optional |

### 1.5 Gold

- **Overnight vs day:** Blose, Gondhalekar & Kort (2018, *J. Economics & Finance* 42(3):526–549), with earlier work on COMEX and GLD 1985–2012: COMEX front-month overnight returns are significantly positive and day-session returns significantly negative, across futures, the London fix, miners and ETPs. **The asymmetry has weakened substantially over time.** → H7 (low).
- **London fix:** Caminschi & Heaney (2014, *J. Futures Markets* 34(11)): under the old PM fix, trades in the opening minutes predicted the fix direction (>90% in some cases), and informed traders captured returns in the 4 minutes after the start. **The fix was replaced by the electronic LBMA Gold Price auction in Mar 2015.** No credible post-2015 drift evidence. Skip.
- **Macro news:** Elder, Miao & Ramchander (2012, *JBF*) and Christie-David, Chaudhry & Koch (2000): gold futures react within minutes to CPI, NFP and capacity utilisation; no post-announcement drift is documented. Skip as a signal; treat as risk.
- **Cross-asset:** Baltussen et al. (2021) find intraday momentum in commodity futures too (gamma channel is weaker there). Drift bursts in commodities mostly revert (Christensen et al.). Gold is therefore a natural **out-of-sample market for H1/H2**, not a source of its own signal.

### 1.6 Cross-cutting

- **Volatility timing:** Moreira & Muir (2017, *JF*) report that volatility-managed portfolios raise Sharpe ratios. Cederburg, O'Doherty, Wang & Yan (2020, *JFE*) show the out-of-sample gains are unreliable. For us, use volatility only to **normalise thresholds and stops** (diurnal ATR), not as alpha.
- **Short-horizon trend-following:** Moskowitz, Ooi & Pedersen (2012, *JFE*) and Hurst, Ooi & Pedersen (2017) show strong 1–12-month trends. Huang, Li, Wang & Zhou (2020, *JFE*) find time-series momentum is weak once look-ahead and pooling are fixed. Intraday trend in equity index futures depends on regime (gamma). **Crypto is the exception, where hour-scale continuation is documented.**
- **Lottery and salience after extremes:** these are mainly cross-sectional, weekly effects in small caps (Chen et al. 2022; crypto MAX papers with conflicting signs). The intraday salience effect that matters for us is the **24h reference-point reversal** (Fracassi & Kogan).

---

## 2. Ranked testable hypotheses

Legend: **[OVERLAP]** = overlaps something we already tested; **[NEW]** = not tested.
All rules use information up to the decision bar's close; entry is at the next 1m bar's open (`idx`). Grids are pre-registered and ≤ 24 configs per PROTOCOL.md. Dev = through 2026-06-30. **Holdout caveat:** Jul–Nov 2026 has already been used once for the base continuation effect. Refinements of H1 need forward or paper data (Dec 2026 onward) as their final confirmation, not another pass over the same holdout.

### H1. Extreme-candle continuation, conditioned (refines the working effect) [OVERLAP: refines the tested WORKS signal]
- **Papers:** Shen, Urquhart & Wang 2022; Caporale & Plastun 2020; Scaillet et al. 2020; Bianchi et al. 2022; Christensen et al. 2022; Gornall et al. 2025; Fracassi & Kogan 2022; Schmeling et al. (BIS 1087); Andersen & Bollerslev 1997; Hansen, Kim & Kimbrough.
- **Base signal (unchanged):** 30m or 60m candle on BTC/ETH with |body| ≥ k·ATR14 (k ∈ {2.0, 2.5}) and volume ≥ m × the 20-bar median (m ∈ {2, 3}). Follow the direction. Stop and target as now (1.5R target, ≤16h).
- **Refinements (test one at a time against the base, then the best combination):**
  - **a. Diurnal normalisation:** replace ATR14 by ATR14 × (hour-of-week mean |r| / overall mean |r|), estimated on a trailing 90 days. Expected: fewer US-open and macro-release triggers, more off-hours triggers, a more homogeneous edge.
  - **b. Close location:** require the close in the top (long) or bottom (short) 25% of the candle range. Long-wick candles are drift-burst-like and tend to revert.
  - **c. OI split (Binance UM 5m `metrics` files on data.binance.vision: `sum_open_interest`):** ΔOI over the candle ≥ +1% (new positioning) vs ≤ −2% (deleveraging or liquidation). Prediction: continuation concentrated in ΔOI ≥ 0, and deleveraging candles revert within 1–4h. If so, skip them, or test a *fade* for deleveraging candles only, with a 2× ATR stop.
  - **d. Crowding filter:** skip longs when the last Binance 8h funding is ≥ the 90th percentile of the trailing 180 days *and* > 0.01% (high carry → crash risk). Mirror for shorts with negative extremes.
  - **e. Exit:** hard time stop ≤ 20h (never across t+23–25h, the 24h anniversary reversal). Optional: test 8h vs 16h.
  - **f. Side and session split:** long vs short, and US hours (13:30–20:00 UTC) vs others. The literature conflicts on asymmetry, so report rather than select.
- **Expected effect:** literature implies small gains, roughly +0.02 to +0.05R on top of the base ~+0.1R. The main value is cutting the bad tail (liquidation candles, crowded longs).
- **Failure modes:** overfitting through filter stacking (count all configs); OI data gaps; regime change (ETF-era volatility compression → fewer triggers); funding clamped at 0.01%, so (d) rarely fires.

### H2. Fade extreme intraday index moves in calm regimes (NQ/ES; optionally gold) [OVERLAP (partial): the mirror of the FAILED "hourly impulse continuation on indices"]
- **Papers:** Baltussen, van Bekkum & Da 2019 (*JFE*); Dim, Eraker & Vilkov 2024; Adams, Fontaine & Ornthanalai 2024; Baltussen, Da, Lammers & Martens 2021 (*JFE*); Grant, Wolf & Yu 2005 (*JBF*); Christensen, Oomen & Renò 2022.
- **Signal:** during US RTH between 10:00 and 15:00 ET, a completed 60m (also test 30m) candle with |return| ≥ 2.0× the diurnally normalised ATR(60m, 20 days), **and** a calm regime: 20-day realised volatility of 5m returns below its trailing 1-year median. This proxies positive dealer gamma; VIX < 20 is a better proxy if a VIX feed is available.
- **Entry:** next 1m open, opposite to the candle.
- **Stop:** candle extreme + 0.25× candle range, floored at 50bp (ES) / 60bp (NQ).
- **Target:** candle midpoint, or 1.0R, whichever is nearer. **Time exit:** 15:55 ET. No entries on FOMC, CPI or NFP days.
- **Control:** the same rule in the high-volatility regime should show continuation (the sign flip is the key validation).
- **Expected effect:** small. Grant et al.'s reversals mostly disappear after costs on 1987–2002 data, but our costs (0.25bp fee + ~1.3bp spread) against ≥50bp stops are low. Plausible gross is +0.05–0.15R.
- **Check first:** whether our failed continuation test was negative *gross* (supports the fade) or ~0 gross (the fade is dead too).
- **Failure modes:** trend days in volatility spikes (Mar-2020, 2022, Apr-2025 tariffs); 0DTE gamma flipping negative intraday; few events per year in calm regimes.

### H3. Post-sell-off rebound in index perps (overnight / next day) [OVERLAP (partial): unconditional overnight drift FAILED; the conditional version is untested]
- **Papers:** Boyarchenko, Larsen & Whelan 2023 (*RFS*): overnight returns highest after sell-offs. Hu, Pan, Wang & Zhu 2022 (*JFE*): abnormal returns on days after large VIX spikes. Baltussen et al. 2019: negative index autocorrelation.
- **Signal:** ES or NQ RTH return (09:30–16:00 ET) ≤ −1.5× its 20-day ATR (also test fixed −1.5% ES / −2% NQ), close in the bottom 30% of the day's range, and not a Friday (weekend lock).
- **Entry:** 15:58 ET (or the 18:00 ET reopen if Vest halts). **Stop:** 0.8× daily ATR (≥ 80bp). **Exit:** next day 10:30 ET (variant: 16:00 ET), or a 1.5R target.
- **Expected effect:** historically ~20–40bp per event, for ~15–30 events a year.
- **Decay warning:** NY Fed (Jul 2026) reports the overnight drift flat in 2021–25. The authors expect it to return if closing-imbalance dispersion widens. Expect a weak or regime-dependent result.
- **Failure modes:** crash continuation (2008, 2020, 2022 down-trends); small n; overlap with Vest's gap and lock rules.

### H4. Negative crypto weekend → short NQ/ES Monday [NEW; related to the tested gap-and-go and gap-fill]
- **Paper:** Mourey, Shahrour & Şoiman 2025 (*Finance Research Letters* 86:108661). The effect is asymmetric (negative weekends only) and stronger after May 2022.
- **Signal:** BTC+ETH average return from Friday 20:00 UTC to the Vest index reopen (Sunday ~22:00 UTC) ≤ −3% (test the bottom 20% and 10% of the trailing 2-year distribution).
- **Entry variants (a):** at the Vest Sunday reopen + 5 min. **(b):** at Monday 13:30 UTC, so the Sunday gap has already absorbed part of the information. That makes it a true test against our failed gap logic.
- **Stop:** 1.0× daily ATR (≥ 80bp). **Exit:** Monday 20:00 UTC, or a 1.5R target.
- **Expected effect:** not given in bp in the abstract (Bayesian/Kalman framework). n ≈ 10–20 per year, so it needs pooled NQ+ES and long history, ideally 2022–2026.
- **Failure modes:** information already in the Sunday gap; tiny n; a structural break (the effect is post-LUNA only).

### H5. Extreme negative funding → long BTC/ETH [NEW]
- **Papers:** Memon, Anklesaria-Dalal & Mishra 2026 **[weak venue]** (+0.506% average 24h BTC return after extreme negative funding); Schmeling et al. (carry ↔ crash risk; the inverse is short-crowding squeezes); Shek (normalisation slower in high volatility).
- **Signal:** Binance BTCUSDT/ETHUSDT 8h funding at settlement ≤ the 5th percentile of the trailing 180 days **and** < 0. Optional: 5m OI rising over the prior 8h (shorts adding).
- **Entry:** first 1m bar after settlement. **Stop:** 1.5× ATR(1h, 24), ≥ 50bp. **Target:** 1.5R. **Time exit:** 24h (cap at 20h if combined with H1e).
- **Expected effect:** ~+0.3–0.5% per event before costs, roughly +0.2R at a 1.5–2% stop. Rare: ~10–30 events per coin per year since 2022.
- **Failure modes:** a single weak source; negative funding in bear trends (2022) carries on; regime change (fewer extremes since ETFs; BitMEX says extreme funding is down 90% since 2016).

### H6. Quarter-hour opening order flow → 4–12h direction (BTC/ETH) [NEW]
- **Paper:** Kim & Hansen 2026 (arXiv 2607.09426): opening returns are predictable out of sample; opening order imbalance predicts returns over 4–12h.
- **Data:** Binance UM `aggTrades` (aggressor side) from data.binance.vision. Proxy if trades are unavailable: the signed return × volume of the first 1m bar of each quarter-hour.
- **Signal:** OI_q = Σ over the last 16 quarter-hours (4h) of the signed volume in each quarter-hour's first minute, z-scored over 30 days. If |z| ≥ 2 at the top of the hour, follow the sign.
- **Stop:** 1.5× ATR(1h), ≥ 40bp. **Exit:** 8h time exit (grid: 4h/8h/12h). Exclude 00/08/16 UTC funding quarter-hours, as the paper does.
- **Expected effect:** unknown after costs (likely a few bp per trade). The hold length keeps costs ≤ 0.1R only with wide stops.
- **Failure modes:** effect too small; algorithm behaviour changing; heavy data work. Rank: exploratory.

### H7. Gold session asymmetry (long overnight/Asia, flat or short during the NY COMEX day) [OVERLAP (partial): overnight drift tested on indices, not gold]
- **Paper:** Blose, Gondhalekar & Kort 2018 (*J. Econ. & Finance*), with earlier COMEX/GLD evidence 1985–2012, weakening over time.
- **Signal:** long gold at the 18:00 ET reopen; exit 08:20 ET (COMEX open). Variant: only after a NY-session down day (≤ −0.5× daily ATR), adding inventory and reversal logic.
- **Stop:** 0.8× daily ATR (≥ 60bp). Weekdays only, flat by Friday 16:00 ET.
- **Expected effect:** a few bp per night unconditional, too small after costs at these stop widths. The conditional variant is the only realistic test.
- **Failure modes:** decay; 2024–26 gold trend contamination (a strong uptrend makes any long rule look good, so compare against an always-long baseline over the same hours).

### H8. Pre-announcement premium: long ES/NQ before NFP, ISM or FOMC [NEW]
- **Papers:** Hu, Pan, Wang & Zhu 2022 (*JFE*); Lucca & Moench 2015 (*JF*). **Decay:** Kurov, Wolfe & Gilbert 2021 (*FRL*); Knox & Vissing-Jorgensen 2026.
- **Signal:** FOMC: long at 14:00 ET on day −1, exit 13:55 ET on day 0. NFP: long at Thursday 16:00 ET, exit Friday 08:25 ET. Calendar from the BLS/Fed release schedule.
- **Stop:** 0.8× daily ATR. No hold through the release (Vest cuts leverage around releases).
- **Expected effect:** pre-2015 FOMC ~49bp per event; post-2016 ≈ 0. Hu et al. find pre-NFP/ISM returns comparable to the post-2011 FOMC drift. n ≈ 20 per year.
- **Failure modes:** decay (most likely outcome); Vest leverage cuts and spread widening around events.

### H9 (optional). BTC→ETH catch-up after a BTC extreme candle [NEW]
- **Paper:** Sifat, Mohamad & Shariff 2019 (*RIBAF*): hourly lead–lag "barely exploitable". Low prior.
- **Signal:** a BTC H1-qualifying candle while ETH's same-candle return < 0.5× β·BTC return (β on a trailing 30 days). Long or short ETH in BTC's direction, using H1 exits.
- Run only as an add-on to H1, using the same events.

---

## 3. Do NOT spend time on (evidence says dead, decayed or unusable)

- **Last-30-min intraday momentum** (Gao et al.): fails out of sample (Rosa 2022); exists only in negative-gamma regimes (Baltussen et al. 2021). Our test FAILED, consistently.
- **Unconditional overnight drift:** flat 2021–25 (NY Fed 2026). Our test FAILED.
- **Pre-FOMC drift and the FOMC even-week cycle:** disappeared after 2015, and the cycle flipped sign 2017–21.
- **Pre-announcement drift 30 min before macro releases:** reduced by release-policy changes, and Vest cuts leverage around news.
- **London fix leakage:** the old fixing was replaced in 2015.
- **Crypto hour-of-day and day-of-week direction:** hour predicts volatility and volume, not sign. Weekday effects are a mirage.
- **Funding-settlement price pressure:** no evidence.
- **Stablecoin issuance timing:** no intraday predictive evidence (Wei 2018); Griffin & Shams covers 2017–18 only.
- **Salience/MAX** at our horizons: cross-sectional, weekly, micro-caps.
- **Minute-scale continuation after bursts:** bursts mostly revert (Christensen et al.). This matches our 1–15m failures. A minute-scale *fade* only pays when stops are wide, and our tests show costs kill tight-stop fades.

## 4. Data notes for the lead

- Binance UM futures history on **data.binance.vision** (reachable from the container): `fundingRate` (8h), `metrics` (5m `sum_open_interest`, top-trader long/short ratios, taker buy/sell volume ratio), `aggTrades` (aggressor side), `premiumIndexKlines` (perp premium; usable as a carry proxy for H1d). These cover H1c/d, H5 and H6 without new hosts.
- VIX or a dealer-gamma proxy for H2: if no feed is available, use realised volatility of ES 5m returns (20-day) against its 1-year median.
- Event calendars (FOMC, NFP, CPI) for H2 exclusions and H8: the Fed and BLS publish schedules; hard-code them.

## 5. References (with links)

**Crypto**
- Shen, D., Urquhart, A., Wang, P. (2022). Bitcoin intraday time series momentum. *Financial Review* 57(2):319–344. https://centaur.reading.ac.uk/100181
- Caporale, G.M., Plastun, A. (2020). Momentum effects in the cryptocurrency market after one-day abnormal returns. *Financial Markets and Portfolio Management* 34:251–266. https://link.springer.com/article/10.1007/s11408-020-00357-1
- Scaillet, O., Treccani, A., Trevisan, C. (2020). High-frequency jump analysis of the bitcoin market. *J. Financial Econometrics* 18(2).
- Wen, Z., Bouri, E., Xu, Y., Zhao, Y. (2022). Intraday return predictability in the cryptocurrency markets: momentum, reversal, or both. *N. Am. J. Econ. & Finance* 62:101733. https://doi.org/10.1016/j.najef.2022.101733
- Bianchi, D., Babiak, M., Dickerson, A. (2022). Trading volume and liquidity provision in cryptocurrency markets. *J. Banking & Finance* 142:106547. https://ideas.repec.org/a/eee/jbfina/v142y2022ics0378426622001418.html
- Christensen, K., Oomen, R., Renò, R. (2022). The drift burst hypothesis. *J. Econometrics* 227(2):461–497. https://arxiv.org/abs/2601.08974
- Fracassi, C., Kogan, S. (2022). Pure Momentum in Cryptocurrency Markets. SSRN 4138685.
- Lee, S.S., Wang, M. (2024). Variance decomposition and cryptocurrency return prediction. *JFQA*. https://cambridge.org/core/journals/journal-of-financial-and-quantitative-analysis/article/abs/variance-decomposition-and-cryptocurrency-return-prediction/9995E58095453CB44A3BC3C9C111969F
- Baur, D., Dimpfl, T. (2018). Asymmetric volatility in cryptocurrencies. *Economics Letters* 173.
- Liu, Y., Tsyvinski, A. (2021). Risks and returns of cryptocurrency. *Review of Financial Studies* 34(6).
- Chen, Lepori, Tai, Sung (2022). Can salience theory explain investor behaviour? Real-world evidence from the cryptocurrency market. *IRFA*. https://eprints.soton.ac.uk/471607/
- Gornall, W., Rinaldi, M., Xiao, Y. (2025). Perpetual Futures and Basis Risk: Evidence from Cryptocurrency. AEA 2026. https://www.aeaweb.org/conference/2026/program/paper/ByyFEfr4
- Schmeling, M., Schrimpf, A., Todorov, K. (2023, rev. 2025). Crypto carry. BIS WP 1087. https://www.bis.org/publ/work1087.htm
- He, S., Manela, A., Ross, O., von Wachter, V. (2022–24). Fundamentals of Perpetual Futures. arXiv 2212.06888. https://arxiv.org/abs/2212.06888
- Christin, N., Routledge, B., Soska, K., Zetlin-Jones, A. (2022). The crypto carry trade. CMU WP. https://www.andrew.cmu.edu/user/azj/files/CarryTrade.v1.0.pdf
- Memon, Anklesaria-Dalal, Mishra (2026). Extreme perpetual futures funding and subsequent Bitcoin returns. *AIJMR* [weak]. https://www.aijmr.com/papers/2026/4/1493.pdf
- Shek, H. Limits to Coordination: Funding Drag in Crypto Perpetual Funding Rates. SSRN 7529458. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7529458
- Yang, F. Apparent Roughness and Funding-Rate Asymmetry. SSRN 7397158. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7397158
- Liu, C. (2026). What Funding Does to Crypto Factor Returns. SSRN 7736138. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7736138
- Chen et al. (2021). Liquidation, Leverage and Optimal Margin in Bitcoin Futures Markets. arXiv 2102.04591. https://arxiv.org/pdf/2102.04591
- Garcia Seuma (2026). Early-warning signals across seven crypto-perpetual liquidation cascades. arXiv 2607.27070. https://arxiv.org/abs/2607.27070 ; companion arXiv 2608.03616.
- Kim, C., Hansen, P.R. (2026). The Quarter-Hour Effect: Periodic Algorithmic Trading and Return Predictability in Cryptocurrency Futures. arXiv 2607.09426. https://arxiv.org/abs/2607.09426
- Hansen, P.R., Kim, C., Kimbrough, W. Periodicity in Cryptocurrency Volatility and Liquidity. arXiv 2109.12142. https://arxiv.org/abs/2109.12142
- Schmidt, P., Kraft, L. Keeping New York's hours: Bitcoin's intraday clock after the spot ETFs. SSRN 7384239. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=7384239
- Lee, S., Lee, J. Spot Bitcoin ETF Approval and the Intraday Risk Profile of Bitcoin. SSRN 6713392. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=6713392
- Trading to the fixing: Bitcoin's intraday volume and the New York benchmark window after the spot ETFs (2026). *Finance Research Letters*. https://www.sciencedirect.com/science/article/pii/S1544612326014601
- Are day-of-the-week effects in cryptocurrencies real? (2026). *Finance Research Letters*. https://www.sciencedirect.com/science/article/pii/S1544612326011621
- Aharon, D., Qadan, M. (2019). Bitcoin and the day-of-the-week effect. *Finance Research Letters*.
- Mourey, M., Shahrour, M.H., Şoiman, F. (2025). A crypto-stock weekend effect. *Finance Research Letters* 86:108661. https://ideas.repec.org/p/hal/journl/hal-05415054.html
- Sifat, I., Mohamad, A., Shariff, M. (2019). Lead-lag relationship between Bitcoin and Ethereum. *Research in International Business and Finance* 50:306–321. https://ideas.repec.org/a/eee/riibaf/v50y2019icp306-321.html
- Wei, W.C. (2018). The impact of Tether grants on Bitcoin. *Economics Letters* 171:19–22. https://ideas.repec.org/a/eee/ecolet/v171y2018icp19-22.html
- Griffin, J., Shams, A. (2020). Is Bitcoin really untethered? *Journal of Finance* 75(4).
- Benigno, G., Rosa, C. (2023). The Bitcoin–Macro Disconnect. NY Fed Staff Report 1052. https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr1052.pdf

**Index futures**
- Gao, L., Han, Y., Li, S., Zhou, G. (2018). Market intraday momentum. *JFE* 129(2).
- Baltussen, G., Da, Z., Lammers, S., Martens, M. (2021). Hedging demand and market intraday momentum. *JFE* 142(1):377–403. https://www3.nd.edu/~zda/intramom.pdf
- Li, Z., Sakkas, A., Urquhart, A. (2022). Intraday time series momentum: global evidence and links to market characteristics. *J. Financial Markets* 57:100619.
- Rosa, C. (2022). Understanding intraday momentum strategies. *J. Futures Markets* 42(12):2218–2234. https://ideas.repec.org/a/wly/jfutmk/v42y2022i12p2218-2234.html
- Baltussen, G., van Bekkum, S., Da, Z. (2019). Indexing and stock market serial dependence around the world. *JFE* 132(1):26–48. https://www3.nd.edu/~zda/Indexing.pdf
- Dim, C., Eraker, B., Vilkov, G. (2024). 0DTEs: Trading, Gamma Risk and Volatility Propagation. SSRN 4692190.
- Adams, G., Fontaine, J.-S., Ornthanalai, C. (2024). Do S&P 500 Options Increase Market Volatility? Evidence from 0DTEs. Bank of Canada. https://www.jean-sebastienfontaine.com/papers/0dte-options-volatility.pdf
- Grant, J., Wolf, A., Yu, S. (2005). Intraday price reversals in the US stock index futures market: a 15-year study. *JBF* 29(5):1311–1327.
- Lou, D., Polk, C., Skouras, S. (2019). A tug of war: overnight versus intraday expected returns. *JFE* 134(1).
- Boyarchenko, N., Larsen, L., Whelan, P. (2023). The Overnight Drift. *RFS* 36(9):3502–3547. https://www.newyorkfed.org/medialibrary/media/research/staff_reports/sr917.pdf ; decay update: https://libertystreeteconomics.newyorkfed.org/2026/07/the-disappearing-overnight-drift/
- Lucca, D., Moench, E. (2015). The pre-FOMC announcement drift. *JF* 70(1):329–371.
- Kurov, A., Wolfe, M., Gilbert, T. (2021). The disappearing pre-FOMC announcement drift. *Finance Research Letters* 40. https://ideas.repec.org/a/eee/finlet/v40y2021ics1544612320315956.html
- Boguth, O., Grégoire, V., Martineau, C. (2019). Shaping expectations and coloring scheduled announcements. *JFQA*.
- Cieslak, A., Morse, A., Vissing-Jorgensen, A. (2019). Stock returns over the FOMC cycle. *JF* 74(5).
- Knox, B., Vissing-Jorgensen, A. (2026). The Effect of the Federal Reserve on the Stock Market. FEDS 2026-023. https://www.federalreserve.gov/econres/feds/files/2026023pap.pdf
- Pan, J., Peng, Q. (2026). The Pre-FOMC Drift in Long-Term Treasury Bonds. WP (AFA 2026). https://en.saif.sjtu.edu.cn/junpan/FOMC_new.pdf
- Hu, G.X., Pan, J., Wang, J., Zhu, H. (2022). Premium for heightened uncertainty: explaining pre-announcement market returns. *JFE* 145(3):909–936. https://www.nber.org/papers/w25817
- Kurov, A., Sancetta, A., Strasser, G., Wolfe, M. (2019). Price drift before U.S. macroeconomic news. *JFQA* 54(1):449–479.
- Kurov, A., Sancetta, A., Wolfe, M. (2022). Drift Begone! Release policies and preannouncement informed trading. *J. Int. Money & Finance* 128. https://ideas.repec.org/a/eee/jimfin/v128y2022ics0261560622001218.html
- Etula, E., Rinne, K., Suominen, M., Vaittinen, L. (2020). Dash for Cash: monthly market impact of institutional liquidity needs. *RFS* 33(1):75–111.

**Gold**
- Blose, L., Gondhalekar, V., Kort, A. (2018). Overnight versus day returns in gold and gold related assets. *J. Economics & Finance* 42(3):526–549. https://link.springer.com/10.1007/s12197-017-9403-0
- Caminschi, A., Heaney, R. (2014). Fixing a leaky fixing: short-term market reactions to the London PM gold price fixing. *J. Futures Markets* 34(11):1003–1039. https://ideas.repec.org/a/wly/jfutmk/v34y2014i11p1003-1039.html
- Elder, J., Miao, H., Ramchander, S. (2012). Impact of macroeconomic news on metal futures. *JBF* 36(1).
- Christie-David, R., Chaudhry, M., Koch, T. (2000). Do macroeconomic news releases affect gold and silver prices? *J. Economics & Business*. https://core.ac.uk/download/357567523.pdf

**Cross-cutting**
- Andersen, T., Bollerslev, T. (1997). Intraday periodicity and volatility persistence in financial markets. *J. Empirical Finance* 4.
- Moreira, A., Muir, T. (2017). Volatility-managed portfolios. *JF* 72(4). Cederburg, S., O'Doherty, M., Wang, F., Yan, X. (2020). On the performance of volatility-managed portfolios. *JFE* 138(1).
- Moskowitz, T., Ooi, Y.H., Pedersen, L.H. (2012). Time series momentum. *JFE* 104(2). Huang, D., Li, J., Wang, L., Zhou, G. (2020). Time series momentum: is it there? *JFE* 135(3).
