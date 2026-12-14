# Vest Markets / Vest Capital: platform research

Researched 2026-12-14 (about 12:50 to 13:30 UTC). Sources are the official docs (docs.vestmarkets.com `.md` pages), the live web app bundle at next.vestmarkets.com (`/assets/index-Gd4478nU.js`, which embeds the FAQ and both Terms of Service as text), the live API gateway, and a few third-party GitHub repos.
Tags: **[OFFICIAL]** means quoted from official docs, Terms or app text. **[TESTED]** means I called it myself from this container. **[INFERRED]** means my reading of code or data. **[UNVERIFIED]** means third-party or not checked.

## Summary for decisions

1. **Funded (Vest Capital) accounts cannot trade by API.** The docs, the FAQ and the Overview all say so. A bot can only paper-trade or produce signals for a human to place, unless it trades a Primary (own-capital) account.
2. **Trading is not fee-free.** Maker fee is 0. Taker fees are charged on every market and on funded/evaluation accounts too: 1 bp on crypto and stocks, 0.25 bp on indices and commodities, 0.15 bp on FX. Funding is charged on top. So the user's "no fees, only slippage" is wrong for taker orders. It is close to true for limit orders that rest on the book (maker).
3. **Funded accounts are simulated.** The Prop Terms (updated 2026-12-08) say every account, Instant included, is simulated. Vest may model spread, slippage, price impact, latency, partial fills and rejections in its own way. The docs' line "Real Vest capital. Not simulated" contradicts the Terms, and the Terms are the binding text.
4. **Vest market data is public and free.** There is a REST gateway at `https://api-gateway.hz.vestmarkets.com` and a websocket at `wss://ws.hz.vestmarkets.com/ws`. Both work from this container with no auth. They give exchangeInfo, klines (history back to 2024-08 for BTC 1d), tickers, trades, open interest, market hours and a 20 to 40 level order book. The old hosts (server-prod.hz…, trade.vestmarkets.com) are retired: old infra was shut down 2026-12-11 and all users were migrated to next.vestmarkets.com by 2026-12-14.
5. **There is no documented, key-based trading API for Primary accounts either.** The docs show "API Documentation: Coming soon". Trading goes through the web app's private `/v3/positions/*` endpoints, which use a Privy/wallet login and short-lived JWTs.

---

## 1. Funded account rules (official)

### 1.1 What a funded account legally is
- **[OFFICIAL] Prop Terms of Service**, "Last updated: December 8, 2026". The text is embedded in the app and served at https://next.vestmarkets.com/prop-terms-of-service. The entity is Vest Labs Inc. (Delaware).
  > "**IMPORTANT PROGRAM DISCLOSURE.** All Accounts, including Instant Funded Accounts, are simulated. No real trading capital, assets, margin, or collateral are credited or entrusted to you."
  >
  > §6(a) "The Program is a virtual trading and signal generation platform … Users do not execute live trades … A Trade Idea is an input to the simulation, not an instruction requiring a live transaction."
  >
  > §6(d) "Compensation is paid from our general corporate funds … we do not represent that payouts are funded by profitable live trading."
- **[OFFICIAL] Docs** (vest-capital/overview.md) say the opposite: "**Real Vest capital.** Not simulated, actual platform capital backing your positions." This conflicts with the Terms. Treat the Terms as binding.
- **[TESTED]** `/v3/ticker/24hr` splits volume into `live` (Primary), `funded` and `eval`. For example, BTC-PERP 24h volume was live 5,755, funded 27,454 and eval 39,291 BTC. The total `volume` field equals live + funded and leaves eval out. **[INFERRED]** Funded and eval fills are recorded separately from the real (live) order book. They are most likely simulated fills priced off that book.

### 1.2 Fees: NOT zero
- **[OFFICIAL]** trading/markets.md:
  > "Maker fees are always 0 bps (0%) across all markets and trading sessions. Taker fees vary by market. Index and commodity markets carry a flat taker fee of 0.0025% (0.25 bps), in every session. FX markets carry a flat taker fee of 0.0015% (0.15 bps), in every session. A flat taker fee of 0.01% (1 bp) applies across all other markets, in every session. The same maker and taker rates apply to API transactions."
- **[OFFICIAL] FAQ** (in the app bundle), "Are fees charged in the Evaluation Phase?":
  > "Yes. The standard trading fees for each market apply in the Evaluation Phase, the same as once Live. Fees reduce your account balance and count toward Max. Drawdown…"
- **[OFFICIAL] FAQ** (instantVsEvaluation): "Claim Profit, market access, leverage and fees are the same on both."
- **[OFFICIAL] Prop Terms §6(o):** "Simulated commissions, funding charges, or other modeled trading costs are performance inputs under Section 8".
- **[TESTED]** `/v3/exchangeInfo` gives per-symbol `takerFee`/`makerFee`. Crypto and stocks are 0.0001. BRENT/WTI/NATGAS/GOLD/SILVER/COPPER/PLATINUM and SP500/NAS100/RUS2000/DJ30 are 0.000025. FX is 0.000015. `makerFee` is 0 everywhere. There is no separate funded fee field.
- **Funding** is also a cost (§2.5 below). It settles hourly, and the crypto base rate alone is 10.95%/yr paid by longs when the premium is zero.
- **Backtest cost model:** taker fee per fill (by asset class) + spread/impact (§1.3) + hourly funding. Maker (limit) fills pay 0 fee.

### 1.3 Pricing, fills and slippage model
- **Order book with price-time priority. Market orders take liquidity at bid/ask.** [OFFICIAL] order-types.md: "Orders match against the resting order book at the best available price… Price-time priority… Partial fills". FAQ: "Orders fill at the bid or ask, so fills can differ slightly from the chart."
- **Three prices.** [OFFICIAL] FAQ (midMarkPrice):
  > "Mid Price is the midpoint between the best bid and ask. Charts, unrealized PnL, account values and TP/SL triggers use it. … Mark Price is used for liquidations only."

  Contract specs add: "Mark Price is used for liquidation. Mid Price is used for unrealized PnL and account balances." The Index Price is aggregated "from multiple trading venues and institutions". Mark and Index are "constrained by threshold bands".
  - **Drawdown therefore runs on MID-price equity.** Account Value includes unrealized PnL at mid.
- **Basis limits** stop trades from printing too far from index. NAS100/SP500/RUS2000/DJ30: ±25 bps. GOLD, WTI, BTC, ETH: ±50 bps. NVDA: ±100 bps (perpetual-contract-specifications.md).
- **Stops and TP/SL.** [OFFICIAL] FAQ (adjustSlTp):
  > "SL and TP trigger on the mid price and execute as market orders by default. With limit execution, they only fill at your price or better, so they may not fill in a fast move."

  App changelog string: "Stop losses now trigger on the mid price instead of the best bid/ask". stopLossFillPrice: "executes at market at the best available bid or ask. In fast markets, the fill can be past your level." Trading locks (weekends, closed sessions) can stop execution.
- **Market-order slippage tolerance.** App error text: "Order rejected - the execution price moved past your limit. Increase your slippage tolerance or use a limit order." **[INFERRED]** Market orders carry a protective price limit. The bundle config has `VITE_EST_FILL_PRICE_SPREAD_PCT:"0.5"`, which looks like a 0.5% default band. The UI estimates slippage from the visible book for funded/eval accounts as well (`isFundedOrEval ? longSlippageAmount : …`).
- **Simulation discretion.** [OFFICIAL] Prop Terms §8:
  > "We may … design, apply, and adjust simulated market facts … These may include volatility, price gaps, spreads, favorable or unfavorable slippage, liquidity and market depth, order size and concentration, execution latency, sequencing and queue priority, partial fills, rejected or unfilled orders, trading interruptions, funding charges, commissions … We may model temporary or lasting price impact … and may take account of related Accounts or aggregate activity." … "Reference prices are not guaranteed fill prices" … "We will not selectively worsen a user's fills or results merely because the user is profitable".
- **[TESTED] Live top-of-book snapshot.** Taken 2026-12-14 13:05 UTC (Monday 08:05 ET, US stocks in pre-market), 20 s sample over the public `@depth` websocket. Spread is the full bid-ask in bps. Half the spread is the cost of one market fill, before impact.

  | Symbol (API) | Median spread (bps) | $ depth within 10 bps of mid (bid / ask) |
  |---|---|---|
  | BTC-PERP | 0.9 | 1.9M / 1.7M |
  | ETH-PERP | 1.2 | 0.53M / 0.83M |
  | SOL-PERP | 5.6 | 0.37M / 0.47M |
  | NDX-USD-PERP (NAS100) | 1.0 | 22M / 34M |
  | SPX-USD-PERP (SP500) | 1.1 | 20M / 18M |
  | YM-USD-PERP (DJ30) | 1.0 | 7.5M / 5.8M |
  | RTY-USD-PERP (RUS2000) | 1.9 | 7.3M / 8.4M |
  | GC-PERP (GOLD) | 1.6 | 4.3M / 6.0M |
  | SI-PERP (SILVER) | 5.8 | 1.3M / 1.4M |
  | CL-PERP (WTI) | 5.1 | 0.5M / 0.8M |
  | EUR-USD-PERP | 0.7 | 5.6M / 7.3M |
  | GBP-USD-PERP | 1.2 | 5.1M / 6.5M |
  | JPY-USD-PERP | 3.2 | 25M / 12M |
  | NVDA-USD-PERP (pre-market) | 9.4 | 0.39M / 0.39M |
  | TSLA-USD-PERP (pre-market) | 18.7 | 28k / 28k |
  | AAPL-USD-PERP (pre-market) | 8.2 | 1.1M / 1.1M |
  | QQQ-USD-PERP (pre-market) | 5.2 | 71k / 71k |

  - **[INFERRED]** The books are smooth ladders with repeating sizes (e.g. 0.3281/0.6562/1.1483 BTC), so they look like a Vest market maker. The 2026-04-15 incident report blames "a configuration update to market-making parameters", which fits. Spreads widen around opens and outside regular hours. App text: "Stock market opens soon: Trading is live, but expect wider spreads until the open."
  - **Suggested backtest model:** fill a market order at mid ± (spread/2) + taker fee, plus extra impact if the size exceeds the depth above. Fill limit orders only when price trades through. Run stops off mid and fill them at market with extra slippage.

### 1.4 Account types, sizes and prices (docs updated 2026-11-23)
[OFFICIAL] vest-capital/overview.md and account-tiers.md. The live pricing pages are the source of record: next.vestmarkets.com/vest-capital/evaluation and /instant.

**Instant (no evaluation, Live from purchase, 95% split, no profit target):**

| Capital | Price = Max DD | Floor |
|---|---|---|
| $500 | $10 (2%) | $490 |
| $1,000 | $40 (4%) | $960 |
| $2,500 | $100 (4%) | $2,400 |
| $5,000 | $200 (4%) | $4,800 |
| $10,000 | $400 (4%) | $9,600 |
| $25,000 | $1,000 (4%) | $24,000 |
| $50,000 | $2,000 (4%) | $48,000 |
| $100,000 | $4,000 (4%) | $96,000 (requires completed profile/KYC) |

**Evaluation ("Customizer", 1-Step):**
- Size: $1k, 2.5k, 5k, 10k, 25k, 50k or 100k.
- Profit Target: 5, 10, 15 or 20%.
- Max DD: 6, 7 or 8%.
- Split: 70, 80, 90 or 95%.
- Example list prices: 20% target / 6% DD / 70% split costs $13 ($1k) … $270 ($25k) … $1,110 ($100k). 10% / 6% / 80% costs $22 … $430 … $1,790. 5% / 8% / 95% costs $65 … $1,260 … $5,200.
- 2-Step accounts are not sold now and return "in limited quantities through Vest Experimental".
- Hard-breach DLL accounts are no longer sold.
- The docs disagree with each other on the split. The Claiming-Profit page says "80% or 90% with evaluation". Overview and Tiers say 70/80/90/95.

**Limits** [OFFICIAL] Overview and Prop Terms §2:
- Max 10 Live Funded (Instant + passed eval) and 100 Evaluation accounts per user.
- One registration profile per user.
- Funded accounts cannot receive deposits.
- Refund only within 3 days and only if no trade was placed. Crypto and Payout-Balance purchases are non-refundable.

**Other FAQ facts [OFFICIAL]:**
- "There is no minimum number of trading days … and no time limit."
- "Is there a consistency rule? No."
- KYC is not required up to $50k accounts.

### 1.5 Loss limits and how they are measured
- **Max Drawdown: static, on equity including unrealized PnL at mid, checked continuously (intraday).** [OFFICIAL] loss-limits.md:
  > "A **fixed floor**, set once when your account is created. It never moves. Profits don't raise it. Losses don't lower it further. Calculated as a percentage of your **starting capital** … If your account equity drops below the floor at any point, intraday or otherwise, the account closes immediately." "'Account equity' here means the same thing as **Account Value** as labelled on UI."
- **[OFFICIAL] FAQ (drawdownLimit):**
  > "Static. It is set when the account is created and never moves. It does not trail your profits and is not recalculated at the end of the day. … If your account value, including unrealized PnL, falls below the floor at any point, the account closes immediately and permanently."
- "Equity falling below either applicable floor closes the account; equality alone does not breach a limit."
- **Fees count against drawdown.** FAQ: "Fees reduce your account balance and count toward Max. Drawdown". **[INFERRED]** Funding payments also change balance, so they count too.
- **Breach** [OFFICIAL]: "closes the account immediately and permanently. No warning, no grace period."
- **Hard-breach Daily Loss Limit** applies only to legacy accounts bought with one before 2026-11-23, and to Vest Experimental accounts.
  - Rate is 3% or 4% of the reset balance.
  - Reset is at 20:00 ET.
  - Reset balance includes reserved collateral and excludes unrealized PnL.
  - Floor = reset balance × (1 − rate) + net non-trading transfers.
  - Current equity, including uPnL, is checked against the floor.
  - Instant and Customizer accounts have none.
- **Personal Limits (soft breach, optional, user-set)** [OFFICIAL]:
  - The day runs 6:00 PM to 6:00 PM ET, measured from account value at 6 PM including uPnL.
  - On hitting the daily loss limit or profit target, "all positions on open markets are closed at market, and orders that could open or add to a position are cancelled. The account stays open". Closed-market positions stay open.
- **Profit target (eval only)**: 5, 10, 15 or 20% of capital. FAQ: "When you reach the Profit Target, the evaluation closes and a Live Funded Account of the same size is created … Max. Drawdown stays at the same fixed floor". **[UNVERIFIED]** The docs do not say whether the target is measured on balance or on equity including uPnL.

### 1.6 Claims and the drawdown floor (no trailing component)
- **Claiming profit** [OFFICIAL] claiming-profit.md and FAQ:
  - "Close any open positions and orders on the account, then submit a Claim Profit request … The minimum claim is $1. Your profit share is credited to your Primary Account 24 hours later. A claim can't be cancelled once submitted."
  - "Claim as often as you like. There's no cap on frequency and no cap on the amount".
  - The $50k rolling withdrawal limit does not apply to claims.
- **What is claimable** [OFFICIAL] app text: "Profit above your starting balance of {{startingBalance}}, counted from unlocked collateral only. Margin backing open positions and orders, and unrealized PnL, isn't claimable - close them to claim it." The bundle code computes gross = balance − startingBalance, net = gross × split.
- **Effect on the floor [INFERRED from the static-floor rule]:** the floor is fixed at start × (1 − DD%) and "never moves". A claim takes the balance back down to the starting balance, so the full original drawdown buffer is available again after every claim. Profit left unclaimed acts as an extra buffer above the floor. No official page says claiming moves the floor, and the FAQ says there is no trailing at all.
- Payouts are "Program compensation" under the Terms. Vest may withhold them during reviews (§6(r)).

### 1.7 Leverage caps and Temporary Leverage Limits (TLL)
- Funded max leverage per market is in §2.2 below. Examples: BTC 25x, ETH 15x, SOL 10x, most stocks 5x, NVDA 25x, SP500 75x, NAS100/DJ30/RUS2000 50x, FX 100x, GOLD 25x, SILVER 15x.
- **Weekend TLL**, from Fri 4:10 PM ET to reopen:
  - Indices and FX are capped at 5x.
  - GOLD and SILVER at 3x.
  - INTC, MU, NVDA, SNDK, SPCX and TSLA at 1x.
- **News TLL** runs from 5 min before to 1 min after NFP, CPI, PPI, FOMC and NVDA earnings, with the same caps.
- **Single-stock earnings**: that stock is capped at 1x. For after-close reports the window starts at 3:55 PM ET.
- **Enforcement:**
  - Positions more than 2% above the cap are cut down to the cap.
  - They are closed in full if the account is more than 1% below starting capital.
  - Nothing is cut if the account can cover the margin needed at the new cap.
  - Limit orders above the cap are cancelled.
  - Applies to Vest Capital accounts only.
- **[TESTED]** `/v3/exchangeInfo/leverageLimits` returns `{"runs":[],"scheduledRuns":[]}`. **[INFERRED]** This is a machine-readable TLL schedule that was empty at test time; poll it.

### 1.8 Prohibited practices
- **API / automation.**
  - [OFFICIAL] Overview: "**API trading is not currently available** on any Vest Capital account, in the Evaluation Phase or the Funded Phase."
  - Markets page: "API trading is not available on any Funded Account."
  - FAQ: "No. API trading is not available in the Evaluation Phase or on Live Funded Accounts, including Instant Accounts."
  - No Terms clause bans bots or automation as such. Bots are named only inside the manipulation clause §5(l): "…whether directly or indirectly through other accounts, bots, entities under your control…".
  - §9 Third-Party Tools: "software, bots, scripts, browser extensions, APIs, analytics, trade copiers, indicators, account management tools … Your use of any Third-Party Tool is entirely at your own risk … Use of a Third-Party Tool does not excuse any violation".
  - **[INFERRED]** Tools are not banned outright, but they carry all the risk, and there is no API path for funded accounts. Driving the web UI or its private endpoints with a script would be against the stated "API trading not available" policy and could be read as abuse.
- **Strategies explicitly allowed.** [OFFICIAL] FAQ (prohibitedStrategies):
  > "Scalping, news trading and high-frequency trading are allowed, and so is cross-account trading, same or multi asset. Self-matching isn't allowed…"
  - Weekend holding is allowed.
  - No consistency rule.
  - No minimum hold time: neither the docs nor the Terms mention one.
  - "There's no separate position size limit" (FAQ leverageCap). Exchange specs: "No position or order size limits".
- **Hedging across own accounts.** [OFFICIAL] Terms §5:
  > "you may maintain offsetting positions across permitted Accounts, including long and short positions in the same instrument … Such hedging, without more, is not a Prohibited Use. However, you may not knowingly cause … opposing buy and sell orders … to execute against one another … ('**Self-Matching**')."

  Self-matching earns a permanent ban. "Program Abuse" (ii) forbids "hedging, offsetting positions, coordinated trading activity, correlated strategies or other arrangements that exploit the economic structure of the Program … artificially reduce or eliminate aggregate economic exposure". Vest judges "overall economic substance … rather than evaluating individual Accounts … in isolation". Opposite positions across funded accounts to farm payouts would fall here.
- **Other prohibited uses (Terms §5):**
  - (i) manipulating price, funding, oracle or reference prices.
  - (j) Trade Ideas meant to trigger Vest's hedges or liquidations.
  - (k) front-running Vest's hedging on Vest Exchange.
  - (l) wash trading, spoofing, layering, marking the close.
  - (m) "exploit technical errors, latency, risk limits, payout calculations, or differences among trading venues". This is the latency/stale-price arbitrage ban.
  - (o) VPNs to get around restrictions.
  - "Program Abuse" (i)–(vi): exploiting fees, tiers, promos, multi-account schemes, timing purchases/payouts, loopholes.
- **Copy trading.** It is not banned by name. Multi-account copying across your own accounts is an official feature (§1.9). Trade copiers count as "Third-Party Tools" at the user's risk.
- **Markets.** The docs say XRP is unavailable on Vest Capital, but XRP-PERP is delisted anyway. The FAQ says "All listed markets are available on Funded Accounts".

### 1.9 Multi-Account Trading (official feature)
[OFFICIAL] trading/multi-account-trading.md:
- "Place one order across up to 10 of your Vest accounts at once… each account you pick gets its own order and its own position."
- It needs a completed profile and is off by default (Settings → Trading).
- You can pick only one kind of account per order (Primary, Evaluation or Funded, not mixed).
- Sizing is **Copy** (each account gets the typed size) or **Proportional** (the size is split by trading power; this is the default).
- Market and limit orders go to all picked accounts. Scale orders go to the active account only.
- TP/SL go on every account.
- "One account failing never stops the others… nothing is retried automatically."
- Flatten / Flatten All close at market.
- "Each account follows the Vest Prop Trading Terms of Service and Program Rules on its own".

### 1.10 Tools users can use
- The web app is a PWA (it has `manifest.webmanifest`). Email/Google or wallet login.
- In-app **"Price Alerts"** and notification settings (email channel).
- Chart trading with draggable TP/SL lines. TradingView-style charts.
- Multi-Account Trading.
- Personal Limits.
- **[TESTED/INFERRED]** The bundle has no "webhook" string and no TradingView-alert integration, and the docs mention no native mobile app. No webhook or alert-to-order route exists for funded accounts.

---

## 2. Markets and contract specs

### 2.1 Trading hours, fees, funding, order types [OFFICIAL]
- **Hours** (trading/markets.md and FAQ):
  - Crypto trades 24/7.
  - Single stocks have Regular, Pre-Market, Extended and Overnight sessions Mon–Fri. They are locked Fri 8:00 PM ET to Sun 8:00 PM ET.
  - Index and commodity markets stay tradable through the 5–6 PM ET maintenance window. They are locked Fri 5:00 PM ET to Sun 6:00 PM ET.
  - FX trades regular hours Mon–Fri and is locked weekends.
  - "Positions held into a weekend lock remain open. They cannot be adjusted, added to, or closed until the market resumes."
  - Holiday changes are posted in Exchange Notices.
  - [TESTED] There is a machine-readable session calendar at `/v4/market-hours` (§3.1).
- **Order types:**
  - Market (IOC or FOK, default IOC).
  - Limit and Scale (GTC, IOC, FOK or ALO post-only; default GTC).
  - Options: Reduce Only, TP, SL. TP/SL can each execute as market or limit, can be attached at entry, and a position can have several as long as they do not exceed its size.
  - There is no isolated margin. Cross margin only.
  - Maintenance margin is half of the initial margin.
- **Funding** (trading/funding-mechanism.md):
  - Settled **hourly**.
  - Hourly rate = [P + clamp(I − P, −I, +I)] / H, where I = annual rate × H / 8760 and P is the average premium over the hour.
  - Crypto: 10.95%/yr, H = 24h.
  - Equity indices: 0%, H = 48h.
  - Eligible FX and commodities: 0%, H = 120h.
  - All other markets (stocks/ETFs): 5%, H = 120h.
  - Paid on notional at **index price**.
  - Base interest keeps running during weekend locks when it is not zero.
  - [TESTED] The live rate is in the ticker field `oneHrFundingRate`.
- **Liquidation** uses Mark Price when equity falls below maintenance margin (Primary accounts). Funded accounts show a "Fail Price" (the drawdown floor) instead.
- **Stock splits:** the market goes reduce-only at 3:55 PM ET the day before, remaining positions are closed, and it reopens the next trading day.

### 2.2 Full market list [TESTED `/v3/exchangeInfo`, 58 symbols, all `tradingStatus=TRADING`]
**The API symbol differs from the display symbol for indices and commodities.** Bots must use the API symbol in REST and WS calls. Leverage = 1 / initMarginRatio. Taker fee is in bps.

| API symbol | Display | Class (API `asset`/category) | Size dec | Min tick | Primary max lev | Funded max lev | Taker bps |
|---|---|---|---|---|---|---|---|
| BTC-PERP | BTC-PERP | crypto | 4 | 0.1 | 50 | 25 | 1 |
| ETH-PERP | ETH-PERP | crypto | 3 | 0.01 | 50 | 15 | 1 |
| SOL-PERP | SOL-PERP | crypto | 2 | 0.001 | 20 | 10 | 1 |
| HYPE-PERP | HYPE-PERP | crypto | 2 | 0.001 | 5 | 5 | 1 |
| SPX-USD-PERP | SP500-PERP | index | 4 | 0.25 | 75 | 75 | 0.25 |
| NDX-USD-PERP | NAS100-PERP | index | 4 | 0.25 | 50 | 50 | 0.25 |
| YM-USD-PERP | DJ30-PERP | index | 4 | 1 | 50 | 50 | 0.25 |
| RTY-USD-PERP | RUS2000-PERP | index | 4 | 0.1 | 50 | 50 | 0.25 |
| GC-PERP | GOLD-PERP | commodity | 4 | 0.1 | 25 | 25 | 0.25 |
| SI-PERP | SILVER-PERP | commodity | 3 | 0.005 | 25 | 15 | 0.25 |
| HG-PERP | COPPER-PERP | commodity | 2 | 0.0005 | 25 | 5 | 0.25 |
| PL-PERP | PLATINUM-PERP | commodity | 4 | 0.1 | 25 | 5 | 0.25 |
| CL-PERP | WTI-PERP | commodity | 4 | 0.01 | 10 | 10 | 0.25 |
| BZ-PERP | BRENT-PERP | commodity | 4 | 0.01 | 10 | 5 | 0.25 |
| NG-PERP | NATGAS-PERP | commodity | 3 | 0.001 | 10 | 5 | 0.25 |
| EUR/GBP/AUD/NZD/CAD/CHF/JPY-USD-PERP | same | forex | 0 (whole units) | 0.000001 | 100 | 100 | 0.15 |
| QQQ-, SPY-USD-PERP | QQQ-PERP, SPY-PERP | etf | 4 | 0.01 | 50 | 5 | 1 |
| IWM-, SMH-, EWY-USD-PERP | … | etf | 4 | 0.01 | 25 | 5 | 1 |
| NVDA-USD-PERP | NVDA-PERP | stock | 4 | 0.01 | 25 | 25 | 1 |
| INTC-, MU-, TSLA-USD-PERP | … | stock | 4 | 0.01 | 25 | 10 | 1 |
| AAPL AMD AMZN AVGO COIN COST GOOGL HOOD LLY META MSFT MSTR NFLX NOW ORCL PLTR TSM (-USD-PERP) | … | stock | 4 | 0.01 | 25 | 5 | 1 |
| ASTS BABA CRWV HIMS IREN SKHY (-USD-PERP) | … | stock | 4 | 0.01 | 10 | 5 | 1 |
| SNDK-, SPCX-USD-PERP | … | stock | 4 | 0.01 | 10 | 10 | 1 |
| NBIS-USD-PERP, ANT-USD-PERP | … | stock | 4 | 0.01 | 5 | 5 | 1 |

Notes:
- Contracts are linear and USDC-margined, 1 contract = 1 unit of the underlying. There is no explicit min order size field. The size step is 10^-sizeDecimals.
- Index ticks are 0.25 (tickSizes `["0.25",…]`). The `tickSizes` arrays are the order-book aggregation levels.
- `ANT-USD-PERP` is listed in the API but not in the docs leverage table.
- Docs-table markets AMAT, GDX, GLD, IBM, MRVL, SLV and XRP were delisted (reduce-only from 2026-11-20, closed 2026-11-27) and are absent from the API.
- Vest's SP500 index price is around 7,083 and its GOLD around 3,729 (2026-12-14). Klines carry a `rollAdjustment` (e.g. SPX −66.75, GC −125.6). **[INFERRED]** The index/commodity perps track a futures-based reference that is roll-adjusted. Do not assume cash-index levels match exactly when using substitute data.

---

## 3. Vest public API (market data) and trading auth

### 3.1 Live endpoints
**[TESTED 2026-12-14, no auth.]** The hostnames come from the app bundle config: `VITE_REST_URL:"https://api-gateway.hz.vestmarkets.com/"` and `VITE_WS_URL:"wss://ws.hz.vestmarkets.com/ws"`.

Rate limits: response headers `x-ratelimit-limit: 200`, `x-ratelimit-reset` about 60 s, so roughly 200 requests per minute. The gateway sits behind CloudFront.

| Endpoint | Result | Shape (trimmed) |
|---|---|---|
| `GET /v3/exchangeInfo` | 200 | `{"symbols":[{"symbol":"AAPL-USD-PERP","displaySymbol":"AAPL-PERP","asset":"stock","sizeDecimals":4,"priceDecimals":2,"initMarginRatio":"0.04","maintMarginRatio":"0.02","fundedInitMarginRatio":"0.2","capitalInitMarginRatio":"0.2","takerFee":"0.0001","makerFee":"0","tradingStatus":"TRADING","capitalTradingStatus":"TRADING","tickSizes":["0.01","0.1","1"],"minTickSize":"0.01","categories":[],"lastMid":{"price":"339.665","time":…},"listedAt":…}],"exchange":{…},"system":{"tradingGlobalStatus":"TRADING"}}` |
| `GET /v2/klines?symbol=BTC-PERP&interval=1h` | 200 | `{"data":[[openTime,open,high,low,close,volume,closeTime,0,0],…], "rollAdjustment":"…"(non-crypto)}`. Returns the newest ~501 rows, **newest first**. `limit`/`startTime`/`endTime` are ignored. |
| `GET /v2/klines/history?symbol=…&interval=…&endTime=<ms>` | 200 | Same shape, 500 rows ending at endTime. Page backwards with this. |
| `GET /v3/ticker/latest` (optional `?symbols=BTC-PERP`) | 200 | `{"tickers":[{"symbol":"BTC-PERP","markPrice":"46796.3","marginMarkPrice":"…","indexPrice":"46838.2","oneHrFundingRate":"-0.00003086","status":"TRADING"}]}` |
| `GET /v3/ticker/24hr` | 200 | `{"tickers":[{"symbol","priceChange","priceChangePercent","volume","quoteVolume","volumeBreakdown":{"live":{…},"funded":{…},"eval":{…}}}]}` |
| `GET /v3/trades?symbol=BTC-PERP` | 200 | `[{"id":"prod:0:175582694:0","price":"46813.3","qty":"0.0001","quoteQty":"4.68","side":"buy","time":1797253271365},…]` |
| `GET /v3/oi` | 200 | `{"ois":[{"symbol":"BTC-PERP","longOi":"404.81","shortOi":"443.44"},…]}` |
| `GET /v3/exchangeInfo/ntp` | 200 | `{"timestamp":1797253278174}` (server time) |
| `GET /v3/exchangeInfo/leverageLimits` | 200 | `{"runs":[],"scheduledRuns":[]}` (TLL schedule, see §1.7) |
| `GET /v4/market-hours/{assetId}?fromMs=&toMs=` (assetId from exchangeInfo, e.g. AAPL = 108) | 200 | `[{"assetId":108,"key":{"exchange":"NASDAQ","assetType":"EQUITY"},"periods":[{"fromMs","toMs","state":{"session":"pre_market\|regular\|after_hours\|overnight","closure":"weekly\|…","tradingStatus":"OPEN\|CLOSE"}}]}]` |
| `POST /v4/market-hours` body `{"assetIds":[108],"fromMs":…,"toMs":…}` | 200 | same (read-only query) |
| `/v2/depth`, `/v3/depth`, `/v2/funding/history`, `/v2/exchangeInfo` | 404 | The order book is websocket-only. No public funding-history REST endpoint was found. |

- **Kline intervals [TESTED]:** 1m, 3m, 5m, 15m, 30m, 1h, 2h, 4h, 6h, 8h, 12h, 1d, 3d, 1w and 1M all return data. Bars are aligned to UTC and 1w starts Monday.
- **Kline history depth [TESTED]:**

  | Series | Oldest bar |
  |---|---|
  | BTC-PERP 1d | 2024-08-12 |
  | SPX-USD-PERP 1d | 2025-07-14 |
  | EUR-USD-PERP 1d | 2025-05-20 |
  | GC-PERP 1h | 2026-04-21 (about 4,700 bars) |
  | BTC 1m | more than 2,000 bars available (I only paged 4 pages) |

- **Symbol errors:** a display symbol is rejected, e.g. `SP500-PERP` gives `{"code":1121,"msg":"Symbol not tradeable"}`.
- **[UNVERIFIED, third-party]** The github.com/Dxnn-s/vest-takehome README (Oct 2026, old host) says Vest klines are built from the book mid. My test shows non-zero volume in klines, so treat this claim with caution.

**Public websocket [TESTED]:** `wss://ws.hz.vestmarkets.com/ws?version=1.0&xwebsocketserver=restserver0`
- Subscribe with `{"method":"SUBSCRIBE","params":["BTC-PERP@ticker","BTC-PERP@depth","BTC-PERP@trades_batch","BTC-PERP@kline_1m"],"id":1}`.
- The ack is `{"result":null,"subscription_outcomes":[{"requested":…,"stream":…,"status":"registered"}],"id":1}`.
- Messages are `{"channel":"BTC-PERP@depth","data":{…},"tsMs":…}`:
  - `@depth`: `{"bids":[["46750.4","0.3281"],…],"asks":[…]}` with 20–40 levels a side. `@depth_<tick>` gives an aggregated book.
  - `@ticker`: `{"symbol","oneHrFundingRate","cumFunding","imbalance","indexPrice","markPrice","marginMarkPrice","priceChange","priceChangePercent","status","capitalStatus"}`
  - `@trades_batch`: an array of trades.
  - `@kline_1m`: `{"previous":[t,o,h,l,c,v,T],"current":[…],"generation":0}` (it streamed in my test).
- **[UNVERIFIED, third-party]** Keepalive is `{"method":"PING","params":[],"id":n}` every ~15 s, and the server drops sockets silent for 60 s.

**Dead or wrong hosts:**
- `server-prod.hz.vestmarkets.com`, `api.vestmarkets.com` and `server-prod.vestmarkets.com` fail.
- `docs.vest.exchange` returns Cloudflare 1014.
- `trade.vestmarkets.com` now serves the same SPA as next.vestmarkets.com.
- Old infra notice [OFFICIAL] platform/exchange-notices.md, 12/1/2026: "Vest will begin deprecating our old platform (trade.vestmarkets.com) on 12/1/2026 and fully migrate users to our new infrastructure (next.vestmarkets.com) by 12/14/2026." Old positions were force-closed on 12/11.
- Status page: https://vestmarkets.statuspage.io/api/v2/summary.json (200).

### 3.2 Trading API and auth (Primary / own-capital accounts)
- **[OFFICIAL]** The docs homepage card says "API Documentation — Coming soon." The GitBook MCP (`searchDocumentation`) has no API reference. The Fees section still says "The same maker and taker rates apply to API transactions." Both ToS documents say "We may require an Institutional User to execute a separate institutional addendum … to access certain features (including APIs)." **[INFERRED]** API access may exist case by case for institutions only.
- **[OFFICIAL]** FAQ tradeOnPrimary: "Yes, in most regions … In some regions trading on the Primary Account is unavailable". Primary accounts are funded with USDC on Base or Arbitrum (minimum 1 USDC) and get up to 100x.
- **[INFERRED from bundle] How the web app trades.** These are private endpoints with no public contract and may change without notice. Not tested.
  - Login goes through Privy (email/Google/wallet). Then `POST /v3/auth/challenge` and `POST /v3/auth/register` with an EIP-712 signature (`signingAddr`, `primaryAddr`, `devicePublicKey`, domain `VestRouterV2Separate` v1.0.0, contract 0xB669ce7136883c6160C2ca350F4483c9e08Cf0aF). The wallet prompt reads "links your wallet to a randomly generated signing key and an API key".
  - That yields a user JWT. Per-account bearer tokens come from `POST /v3/auth/account-token {accountId}`.
  - Orders go to `POST /v3/positions/open`, `/append`, `/reduce`, `/close`, `/cancel-order`, `/leverage` and `/multi/*`, each with `Authorization: Bearer …`.
  - State: `/v3/accounts`, `/v3/positions/opened`, `/v3/positions/opened-orders`, `/v3/history/{orders,trades,funding,…}`.
  - A private websocket uses `{"method":"AUTH",…}` with channels `positions`, `orders`, `balances`, `capital_account`, `account_state`.
- **[UNVERIFIED, third-party]** github.com/hzminhzz/trading-connector `connectors/vest/README.md`: "Vest has no public trading API and no API key; the client uses the short-lived user JWT that the Vest page holds in memory." That connector is read-only on purpose.
- **Conclusion:** for own-capital trading, an unofficial automation path exists (scripting the web app's JWT endpoints) but it has no API keys, no docs and no stability promise. For funded accounts, API trading is explicitly not available.

---

## 4. Substitute / backfill data feeds
Vest's own data is public (§3), so substitutes are only needed for history older than what Vest serves or as a cross-check. All tested from this container on 2026-12-14.

| Asset class | Feed | Status | Notes |
|---|---|---|---|
| Crypto | `data.binance.vision` (e.g. `/data/futures/um/monthly/klines/BTCUSDT/1h/BTCUSDT-1h-2026-11.zip`) | ✅ 200 | Bulk zips, deep history |
| Crypto | OKX `GET https://www.okx.com/api/v5/market/history-candles?instId=BTC-USDT-SWAP&bar=1H` | ✅ 200 | REST, paginate with `after` |
| Crypto | Hyperliquid `POST https://api.hyperliquid.xyz/info {"type":"candleSnapshot","req":{"coin":"BTC","interval":"1h","startTime":…,"endTime":…}}` | ✅ 200 | 5000-bar cap per request |
| Crypto | fapi.binance.com | ❌ 451 geo-blocked | |
| Crypto | api.bybit.com | ❌ 403 CloudFront geo-block | |
| Stocks, index, metals, energy, FX (perps) | Hyperliquid HIP-3 `xyz` dex: same `candleSnapshot` with `"coin":"xyz:GOLD"` (list via `{"type":"meta","dex":"xyz"}`) | ✅ 200 | Has xyz:SP500, XYZ100 (Nasdaq-100 proxy), GOLD, SILVER, CL, BRENTOIL, NATGAS, COPPER, PLATINUM, EUR, JPY, GBP, TSLA, NVDA, AAPL, MSFT, META, AMZN, GOOGL, AMD, MU, INTC, PLTR, COIN, HOOD, MSTR, NFLX, COST, LLY, ORCL, TSM, BABA, CRWV, HIMS, SNDK, SPCX, EWY and more. These are the closest analogues to Vest perps (24/7 perps with funding). History is shorter. |
| Stocks / ETF / metals | OKX TradFi swaps: AAPL-, NVDA-, TSLA-, QQQ-, SPY-, SPX-, XAU-, XAG-USDT-SWAP | ✅ 200 | Same OKX candle endpoint |
| Index / metals / stocks | Yahoo chart API `query1/2.finance.yahoo.com/v8/finance/chart/^GSPC` and `GC=F` | ✅ 200 this time | Known to rate-limit, so cache aggressively |
| FX | Twelve Data `api.twelvedata.com/time_series?symbol=EUR/USD&interval=1h&apikey=demo` | ✅ 200 | The demo key is limited; a free key is needed for real use |
| FX (daily) | FRED `fred.stlouisfed.org/graph/fredgraph.csv?id=DEXUSEU` | ✅ 200 | Daily only, from 1999 |
| FX / metals (tick, 1m) | Dukascopy `datafeed.dukascopy.com/datafeed/EURUSD/YYYY/MM(0-based)/DD/BID_candles_min_1.bi5` | ⚠️ flaky | 1 of 8 attempts returned 200. The rest were connection resets or 503. Retry with backoff. |
| Any | stooq.com CSV | ❌ | Now returns a JavaScript bot-challenge page instead of CSV |

---

## 5. Open questions / unverified
- Whether the eval Profit Target is measured on balance or on equity including uPnL.
- The default market-order slippage tolerance. I guessed 0.5% from config and did not confirm it in the UI.
- Whether funded/eval fills reproduce the live book exactly or use Vest's own simulation adjustments. The Terms (§8) allow adjustments.
- Funded split options: the Claiming-Profit page says 80/90%, while Overview and Tiers say 70/80/90/95%.
- Whether Primary-account API keys exist for institutions (the ToS hint at an "institutional addendum … including APIs").
- How klines are built (trades vs mid) and what `rollAdjustment` means exactly for index/commodity history.
- Spread figures are one pre-market snapshot. Re-sample during US regular hours and around news before fixing cost parameters.
