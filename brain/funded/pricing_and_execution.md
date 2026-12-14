# Vest Markets: pricing, fills and costs (for the backtester)

Researched 2026-12-14. Main sources: docs.vestmarkets.com (Markets, Order Types, Perpetual Contract
Specifications, Cross Margin & Leverage, Funding, TLL, Vest Capital Overview/Loss Limits, Exchange
Notices, Incident Reports), plus the strings and constants in the public web-app bundle at
next.vestmarkets.com (`/assets/index-*.js`, read offline). Third-party sources are marked as such.

> I could NOT pull live order-book or ticker data. The public gateway (`api-gateway.hz.vestmarkets.com/v3/...`)
> was blocked by this session's permission policy. So the spread and slippage numbers below are
> **estimates, not measurements**. Before trusting the cost model, get real snapshots (see the TODO at the end).

---

## 1. Headline corrections to project assumptions

| Assumption | Reality (current platform, next.vestmarkets.com) |
|---|---|
| "No trading fees" | **Wrong for takers.** Maker fees are 0 bp. Taker fees are **1 bp** on crypto, single stocks and ETFs, **0.25 bp** on index and commodity perps, and **0.15 bp** on FX (cut from a higher rate on 2026-10-30). The docs say: "The same maker and taker rates apply to API transactions." The TLL page says the "usual trading fee" also applies on Vest Capital accounts. A third-party blog (proptradingvibes, Dec 2026) states that fees are identical on evaluation, Instant and funded accounts. |
| VestAMM / zk price-impact model | **Gone.** That was the old "Vest Exchange" / Vest Classic (trade.vestmarkets.com). Its zkRisk engine had dynamic risk-based fees, "almost no price impact", per-second funding and ZK-verified risk. Vest started deprecating it on 2026-12-01, and balances move to next.vestmarkets.com by **2026-12-14**. The current venue is a **central limit order book (CLOB)**: "Orders match against the resting order book at the best available price", with price-time priority. Ignore any VestAMM-era cost numbers. |
| Bot can trade the funded account | **"API trading is not available on any Funded Account"** (Evaluation or Funded Phase). This matters even though it is outside my lane: a bot can only run on a Primary (self-funded) account through the API. |

Liquidity provenance: the Apr-15-2026 incident report blames "a configuration update to **market-making
parameters**". That implies Vest runs, or tightly configures, its own market maker quoting around the index.
So the book probably behaves like an **index-anchored dealer quote on a CLOB**: spreads widen off-hours and
around news, and depth is set by Vest's market-making settings, not by organic flow.

## 2. How prices are formed

- **Index price**: "derived from prices aggregated from multiple trading venues and institutions" during market
  hours. The aggregation is not published. Index and mark are "constrained by threshold bands".
- **Mid price** = (best bid + best ask) / 2 on Vest's own book. The app FAQ says: "Charts, unrealized PnL,
  account values and **TP/SL triggers** use it. Orders fill at the bid or ask, so fills can differ slightly
  from the chart."
- **Mark price** is used **for liquidations only**. Funded accounts have no liquidation; their binding limit
  is the Max-Drawdown floor, which is checked against equity at mid.
- **Basis limits** stop trades printing outside index ± limit. The limit is ±25 bp for NAS100/SP500/RUS2000/DJ30,
  ±50 bp for GOLD/WTI/BTC/ETH and ±100 bp for NVDA. Resting orders can be "Cancelled by the exchange at the
  Basis Limit". On a sharp move, a stop's market order may therefore fill only partially, or wait for the band
  to move with the index.
- **Funding**: settled hourly and "not an exchange fee". The formula is
  `hourly = [P + clamp(I−P, −I, +I)] / H`:
  - Crypto: 10.95% APR base, H=24. With zero premium this is about 0.00125%/h (0.0125 bp/h) paid by longs.
  - Index: 0% base, H=48.
  - FX and eligible commodities: 0% base, H=120.
  - Other markets: 5% base, H=120.
  - Premium uses impact prices for a $100/IMR-sized order.
  - **Impact on minutes-long scalps: negligible (below 0.05 bp).** Model it pro-rata, or ignore it.
- Unrealized PnL is shown at mid. A fresh market entry therefore starts at about −(half-spread + fee).

## 3. Order types and fill mechanics

- **Market**: TIF IOC (default) or FOK. It sweeps the book. The UI shows "Est. Slippage" versus mid (half-spread
  plus depth impact) and warns when it exceeds **0.10%** (constant `jDe=1000` at 1e6 scale). There is a
  slippage-tolerance price check ("execution price moved past your limit") that rejects instead of filling badly.
- **Limit**: TIF GTC (default), IOC, FOK, or **ALO (post-only)**. Marketable limits execute immediately as taker.
  Resting limits pay 0 fee.
- **Scale**: a ladder of limit orders.
- **No standalone stop-entry or stop-limit entry orders.** Stops exist only as TP/SL on a position. Breakout or
  sweep entries must use market orders, or limits placed in advance.
- **TP/SL**:
  - Each can be **market** ("Slippage may occur, and a full fill is not guaranteed") or **limit** ("may fill
    immediately, partially, or remain unfilled").
  - **The trigger is Vest's book mid**, not last trade, not mark, and not an external price.
  - TP/SL can be attached at entry or added later. Several TP/SL targets with partial closing sizes are allowed.
  - Constraint: **you cannot add to a position while it has active TP/SL** (error `increaseWithSlTp`).
    Scaling in requires removing the stops first.
- **Reduce Only** exists. Orders that would not reduce are rejected.
- **Minimum order value**: $1 in the UI (constant `ax=1`). The server-side per-market minimum notional is unknown.
- **Tick sizes**: these are the web-app fallback defaults (`defaultTickSize`). The server's `minTickSize` per
  market comes from `/v3/exchangeInfo` and was not fetched.

  | Market | Default tick |
  |---|---|
  | BTC | $1 (≈0.1 bp at $100k) |
  | ETH | $0.01 |
  | SOL | $0.001 |
  | HYPE | 0.001 |
  | US stocks and ETFs | $0.01 |
  | FX | 1e-6 (0.01 pip) |
  | GOLD, NAS100, SP500 | not in the fallback map |

  Ticks can change (orders get "canceled because its price is invalid for the new tick size").
- **Position limits**: the docs say "No position or order size limits". A per-market OI cap exists (`oiCapExceeded`).
- **Max leverage, Primary / Funded**:

  | Market | Primary | Funded |
  |---|---|---|
  | BTC | 50x | 25x |
  | ETH | 50x | 15x |
  | SOL | 20x | 10x |
  | HYPE | 5x | 5x |
  | NAS100 | 50x | 50x |
  | SP500 | 75x | 75x |
  | DJ30 | 50x | 50x |
  | RUS2000 | 50x | 50x |
  | GOLD | 25x | 25x |
  | SILVER | 25x | 15x |
  | WTI | 10x | 10x |
  | FX majors | 100x | 100x |
  | Most single stocks (NVDA is the exception) | 25x | 5x |
  | NVDA | 25x | 25x |

  XRP is not available on funded accounts.
- **Temporary Leverage Limits** apply on Vest Capital accounts only:
  - Weekends from Friday 4:10 PM ET, and from 5 minutes before to 1 minute after NFP, CPI, PPI, FOMC and NVDA earnings.
  - Index and FX are cut to 5x, GOLD and SILVER to 3x, and some stocks to 1x.
  - Positions more than 2% above the cap are **force-reduced at market**, or closed in full if the account is
    more than 1% in drawdown. Over-cap limit orders are cancelled. TP/SL orders shrink with the position.
  - Single-stock earnings bring a 1x cap.
  - The backtester must flatten (or size within the cap) before these windows.

## 4. Trading hours, and stops over closed hours

| Class | Schedule |
|---|---|
| Crypto | 24/7 |
| Index & commodity | Trade through the 5–6 PM ET maintenance hour. **Locked Friday 5 PM ET to Sunday 6 PM ET.** |
| Single stocks | Regular, Pre-Market, Extended and Overnight sessions Mon–Fri. **Locked Friday 8 PM ET to Sunday 8 PM ET.** |
| FX | Regular hours Mon–Fri, locked over the weekend |

The holiday schedule is in Exchange Notices.

- The app says: "Liquidity and execution quality are highest during Regular Hours. During other sessions, expect
  **wider spreads and higher slippage**." The 2026 weekend-trading shutdown was justified by traders "taking on
  unnecessarily large slippage".
- While a market is locked, positions stay open and **cannot be adjusted or closed**. "Trading locks can prevent
  [TP/SL] execution." At the reopen, a stop whose level was gapped through triggers on the first mid and fills
  at market, so **the fill is at the gap price, not the stop price**. Personal Limits likewise skip closed
  markets. For non-crypto markets: flat before the lock, or model gap fills.

## 5. Published or reported spread and slippage numbers (sparse)

- **Vest publishes no typical spreads.**
- CoinGecko "Vest Exchange futures": average bid-ask **0.107%**. This is old infra with an unknown pair mix,
  so it is not usable for majors.
- proptradingvibes (affiliate, Dec 2026):
  - Assumes a 0.5-point NQ spread (about 0.2 bp).
  - Author judges NQ/ES perp slippage "in line with the market" from about 3 months of intraday trading, but
    did not measure it.
  - Stress case is +1 NQ point per side (about 0.4 bp).
  - Cites a Trustpilot review (3.0/5, 41 reviews) of slippage about **3× the shown $8–10 estimate**, and
    another review of slippage pushing a trader through drawdown.
  - Says the Prop Terms let Vest **model spreads, slippage, latency, partial fills and own-order price impact
    on simulated (evaluation) fills**. I could not verify this; the terms page is rendered from the API.
- Incidents on old infra:
  - Apr-15-2026: a market-making configuration bug caused bad prices and liquidations. Rolled back.
  - Jun-8-2026: large orders moved SP500-PERP abnormally in the Sunday overnight session.
  - Jun-30-2026: EWY fills dislocated at the 9:30 open.
  - Takeaway: **the open, the Sunday reopen and thin sessions are where fills go wrong.**

## 6. Backtest cost model recommendation

Conventions:
- Costs are per side and in bp of notional, measured from the **Vest mid at signal time**.
- Model the trigger on mid. If you backtest on reference data (Binance or CME), treat that price as a proxy
  for Vest mid.
- "Base" is regular hours and normal volatility. "Stress" is for news, the first 5 minutes after an
  open/reopen, off-hours sessions, and sweep candles with range above 3× ATR.
- Run every strategy at **base and at 2× base**. If it dies at 2×, it is not robust on a dealer-quoted book.

| Class (examples) | Taker fee | Assumed half-spread | Market entry (base / stress) | Stop exit, market TP/SL (base / stress) | Target exit as resting limit | Target exit as market TP |
|---|---|---|---|---|---|---|
| Crypto majors (BTC, ETH) | 1.0 | 0.5–1 | **2 / 5** | **3 / 10** (BTC), **4 / 12** (ETH) | 0 fee; fill only on trade-through (below) | same as entry |
| Crypto alts (SOL, HYPE) | 1.0 | 2–4 | **4 / 10** | **6 / 20** | as above | same as entry |
| Index (NAS100, SP500, DJ30, RUS2000), RTH | 0.25 | 0.3–0.5 | **0.75 / 2** | **1.5 / 4** (open/news: 5) | as above | same as entry |
| Index, overnight / Sunday reopen / 5–6 PM | 0.25 | 1–3 | **2.5 / 6** | **4 / 10**; gaps fill at reopen mid | as above | |
| GOLD, SILVER, WTI | 0.25 | 0.5–1.5 | **1.5 / 4** | **3 / 8** | as above | |
| FX majors (EURUSD, etc.) | 0.15 | 0.3–0.5 | **0.6 / 1.5** | **1.2 / 3** | as above | |
| US single stocks, RTH | 1.0 | 2–5 | **4 / 10** | **8 / 25** (pre/post/overnight: ×3) | as above | |

How to apply:
1. **Entry (market)**: fill = mid ± (half-spread + impact), plus the taker fee. Impact for small size
   (under $50k notional on majors and index) is about 0. Add a 1-tick latency penalty for a bot that reacts
   to a closed candle.
2. **Stop exit**:
   - Trigger when **mid** crosses the stop.
   - Fill = stop ∓ (half-spread + overshoot), plus the taker fee. The overshoot is the stop-column number
     minus fee and half-spread.
   - On a gap (the bar opens beyond the stop) or a market reopen, fill at the open ∓ half-spread, plus the fee.
   - Always use market-type SL. A limit SL can be skipped entirely, and the Max-Drawdown floor is a hard
     account kill.
   - Count a 0.5 probability of partial fill only near basis-limit moves. Otherwise assume full fill.
3. **Target exit**:
   - A resting reduce-only GTC/ALO limit pays 0 fee and fills at the limit price.
   - Require **trade-through**: reference price ≥ target + half-spread + 1 tick (longs). A touch is not a fill.
   - If the strategy needs certainty, use a market TP and charge the entry-column cost.
4. **Limit entries on sweeps (fade the sweep with a resting limit at or beyond the liquidity level)**:
   - Realistic only with **trade-through fills**: require penetration ≥ half-spread + 1 tick past the limit.
   - Expect strong adverse selection. A deep sweep fills you, then keeps going; a shallow wick that just
     touches the level is the trade you will **miss**.
   - Haircut the fill rate further (about 20% of trade-through fills dropped) on index and crypto alts until
     live data confirms queue position. The book is price-time and Vest's own market maker likely sits ahead
     at the same price.
   - Post-only (ALO) avoids accidentally paying the taker fee.
5. **Funding**: ignore for holds under 1 h. Otherwise charge the crypto base of about 0.0125 bp/h to longs.
6. **Hard filters**:
   - No new non-crypto positions within 15 min of the weekend lock.
   - Flat, or within TLL leverage caps, from 5 minutes before to 1 minute after NFP/CPI/PPI/FOMC/NVDA earnings.
   - No index or stock entries in the first 5 min after the 9:30 open or the Sunday reopen (incident history).
7. **Funded vs Primary**: same fee schedule. The funded Evaluation phase may use **modeled** fills
   (third-party claim). Assume costs at least as bad as Primary.

### TODO to replace the estimates with measurements
When permission allows, snapshot the public endpoints the web app uses:
- `GET https://api-gateway.hz.vestmarkets.com/v3/exchangeInfo` (tickSizes, takerFee, makerFee, IMR)
- the order-book / depth stream for BTC-PERP, ETH-PERP, SOL-PERP, NAS100-PERP, SP500-PERP, GOLD-PERP and EUR-USD-PERP

Log the top-of-book spread and the cost to fill $5k/$25k/$100k every minute for about 1 week across sessions.
Then replace the half-spread column with p50 and p90 values by session. Also place a few $10–50 live market
round trips and record fill minus mid.
