# Why backtests fail live, and what survives (research agent, 2026-12-16)

Status of each source: "checked" = verified this session; "recalled" = from memory of the published paper.

## Why backtests don't predict live results
- **Wiecki et al. 2016** (888 Quantopian algorithms, checked): backtest Sharpe explains R² < 0.025 of out-of-sample Sharpe.
  - The more backtests an author ran, the bigger the gap.
  - Volatility and max drawdown predict live results better than returns do.
- **McLean & Pontiff 2016** (checked): anomaly returns are 26% lower out of sample and 58% lower after publication.
- **Harvey, Liu & Zhu 2016** (recalled): with many tests, require t > 3.
- **Bailey / López de Prado** (recalled): the probability of backtest overfitting (PBO, measured with the CSCV method) and the deflated Sharpe ratio (DSR).
  - Best t-stat expected by chance among N trials ≈ sqrt(2 ln N): about 4.0 for N = 3,000.
  - Best Sharpe expected by chance on 2 years of data ≈ 2.5.
- **Crypto anomalies** are period-dependent (checked):
  - Liu's 36%/week momentum fell to 1.74%/week in 2016–20, and was negative after July 2020.
  - The result also disappears when dead coins are kept in the sample (survivorship).
- **Execution realities:**
  - stop slippage;
  - adverse selection of limit orders;
  - perp funding: BTC about 36% in 2021, about 4–5% in 2022 and 2025;
  - look-ahead and survivorship bias;
  - regime change: the SG Trend index fell 20.4% from May 2024 to May 2025;
  - latency;
  - snooping on the out-of-sample data.
- **Practitioners** (recalled):
  - Carver: live Sharpe is about half the backtest's; use equal-weight rule ensembles and vol targeting.
  - Davey: 3–6 months of incubation before trading real money.
  - López de Prado: triple-barrier labels, purged/embargoed CV, meta-labeling, record every trial.

## What survives
1. **Time-series momentum / trend:**
   - Moskowitz, Ooi & Pedersen 2012; Hurst, Ooi & Pedersen (a century of evidence).
   - Crypto time-series momentum works and is concentrated in up-markets (Han, Kang & Ryu 2024).
   - Zarattini et al. Donchian ensemble: BTC Sharpe about 1.56 in their backtest; expect much less live.
2. **Vol targeting:** Harvey et al. 2018; mostly tail control.
3. **Crypto carry:** > 10%/yr historically, and high carry predicts crashes (BIS WP 1087). Basis has now compressed to about 3–5%; usable only as a crowding filter on Vest.
4. **Intraday momentum with a forced counterparty:**
   - short-gamma dealers and leveraged-ETF rebalancing (Baltussen et al. 2021);
   - noise area (Zarattini 2024);
   - BTC intraday momentum (Shen et al. 2022).
5. **Market making: retail cannot compete.** Passive fills are adversely selected.

## Who profits
- Brazil day traders: 97% lose.
- Prop firms (FPFX data): about 7% of account buyers get paid.
- Topstep 2025: 16.8% pass; 0.71% reach live funded.

## Top lessons for this project
1. Treat grid winners as noise until t > ~4 and DSR > 0.95; run PBO across the whole grid.
2. Freeze the holdout and log every trial.
3. Prefer slow continuation, ensembled across lookbacks.
4. Size for the 4% static drawdown: book vol about 4–6% a year, or 0.2–0.25% risk per trade; hard stop at 2.5–3% DD.
5. Pessimistic fills; survive 2× costs.
6. Every strategy needs a named counterparty and mechanism.
7. Evidence needs 300–900 trades or 5+ years.
8. Diversify across mechanisms and instruments.
9. Use funding/positioning as filters, not as alpha.
10. Paper-incubate at least 3 months with identical code; kill strategies where live slippage is more than 1.5× the backtest's.

## Strategy families recommended next
- Multi-lookback Donchian/TSMOM ensemble with vol targeting.
- Noise-area intraday momentum (done: F48).
- Liquidation-cascade reversal with market entry (partly covered by F34/F35).
- Funding-crowding overlay.
- BTC intraday momentum (Shen et al.).

Full report text: the session transcript; sources with URLs are listed there.
