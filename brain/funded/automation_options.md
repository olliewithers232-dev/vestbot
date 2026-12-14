# Vest Capital: automation and integration options

Researched 2026-12-14 (automation and integrations lane). Only public pages were used. No accounts were created and no credentials were sent.
Primary sources are Vest's GitBook docs (docs.vestmarkets.com, fetched as .md on 2026-12-14), the Vest Prop Trading Terms of Service (next.vestmarkets.com/prop-terms-of-service, "Last updated: December 8, 2026", whose text is embedded in the app bundle `next.vestmarkets.com/assets/index-Gd4478nU.js`), and the in-app Vest Capital FAQ, which is in the same bundle.

---

## 1. Bottom line

- **API trading is officially forbidden on every Vest Capital account**, in the Evaluation Phase and the Funded Phase, Instant accounts included. The ban appears in three official places (quoted below). No exception process is published.
- **There is no official public API documentation today.** The docs home page shows "API Documentation: *Coming soon*". The old developer docs at `docs.vest.exchange/vest-api` are offline (Cloudflare error 1014). The trading backend is a signed REST/WS API, and the Markets page says "The same maker and taker rates apply to API transactions", so API trading exists for **Primary (own-capital) accounts**.
- **The terms do not ban bots as such.** Section 9 calls "software, bots, scripts, browser extensions, APIs, … trade copiers" Third-Party Tools, used "entirely at your own risk", with "use of a Third-Party Tool does not excuse any violation". In practice the explicit "no API trading on Funded Accounts" rule leaves an automated bot **no sanctioned way to reach a funded account**. Anything that drives the web UI or extracts the web session's keys would be circumventing that rule, which is out of bounds for us.
- **Compliant automation on Vest Capital = semi-automation.** Our bot detects the setup and computes entry, stop, TP and size, then alerts a human. The human places the order in Vest's own UI, using native tools: limit order with attached TP/SL, Multi-Account Trading, and Personal Limits.
- **For fully hands-off automation on a funded account, use a different prop firm whose rules allow it.** Propr (Hyperliquid, API-first, bots written into its terms), HyroTrader (Bybit/BloFin demo API, own-strategy bots allowed) and Velotrade (DXtrade API) qualify. Kraken Prop (ex-Breakout) does **not**: it has no API.

---

## 2. What Vest's official sources say (verbatim)

| Source | Quote |
|---|---|
| Vest Capital Overview, "Requirements & limits", https://docs.vestmarkets.com/vest-capital/overview (fetched 2026-12-14) | "**API trading is not currently available** on any Vest Capital account, in the Evaluation Phase or the Funded Phase." |
| Markets, "Restrictions on Funded Accounts", https://docs.vestmarkets.com/trading/markets | "Vest Capital restrictions: XRP is not available on Vest Capital accounts … API trading is not available on any Funded Account." |
| In-app Vest Capital FAQ (`apiTradingFunded`, in the next.vestmarkets.com bundle, 2026-12-14) | Q: "Is API trading supported on Funded Accounts?" A: "No. API trading is not available in the Evaluation Phase or on Live Funded Accounts, including Instant Accounts." |
| In-app FAQ (`prohibitedStrategies`) | "Scalping, news trading and high-frequency trading are allowed, and so is cross-account trading, same or multi asset. Self-matching isn't allowed…" |
| Markets, Fees, https://docs.vestmarkets.com/trading/markets | "Maker fees are always 0 bps … A flat taker fee of 0.01% (1 bp) applies across all other markets [crypto] … The same maker and taker rates apply to API transactions." (implies API trading exists on Primary accounts) |
| Docs home, https://docs.vestmarkets.com/homes | Card "API Documentation: Coming soon." Card "Technical: Coming soon." |
| Prop ToS §9 Third-Party Tools (Dec 8, 2026) | "Third parties, including members of the Vest community, may develop … software, bots, scripts, browser extensions, APIs, analytics, trade copiers, indicators, account management tools … ("Third-Party Tools"). … We do not develop, control, endorse, warrant, or support any Third-Party Tool … Your use of any Third-Party Tool is entirely at your own risk, and you are solely responsible for evaluating its … compliance with this Agreement and the Program Rules. … [we are not responsible for any] Account suspension or termination, … reduced or denied compensation … Use of a Third-Party Tool does not excuse any violation of this Agreement or the Program Rules." |
| Prop ToS §5 Prohibited Uses (relevant items) | (l) wash trading, Self-Matching, spoofing, layering … "whether directly or indirectly through other accounts, **bots**, entities under your control…"; (m) "…exploit technical errors, **latency**, risk limits, payout calculations, or differences among trading venues to circumvent Program Rules…"; (o) no VPN or anonymisation "to circumvent … restrictions"; (k) no trading on Vest Exchange or elsewhere to front-run or profit from Vest's hedging of Trade Ideas. |
| Prop ToS §2A Institutional accounts | "We may require an Institutional User to execute a separate institutional addendum or other supplemental terms as a condition to access certain features (**including APIs**)." This is the only contractual hint of a path to API access, and it covers entities (funds and companies) under a separate addendum. |
| Prop ToS §6A | "Program participation does not authorize you to control an account on Vest Exchange or any other venue or bypass its separate access requirements." |
| Prop ToS §8 Simulation Methodology | Funded accounts are simulated. Vest "may … design, apply, and adjust … slippage, liquidity and market depth, … execution latency, sequencing and queue priority, partial fills, rejected or unfilled orders … price impact." **This matters for backtest realism, because fills on funded accounts are modelled by Vest.** |
| Multi-Account Trading page | "Each account follows the Vest Prop Trading Terms of Service and Program Rules on its own, including its Max. Drawdown and section 5, Prohibited Uses." |

**Interpretation.** Vest calls the API ban a current *availability* restriction ("not currently available") rather than a prohibited strategy. Bots in general are not named as prohibited. Even so, no permitted channel exists for a program to submit orders to a funded account. Driving the web app with a script, or reusing the web session's signing key or API key, would deliberately get around a stated restriction. That risks §5(c)/(p) and termination with no payout. **Do not do it.** If we want an official answer, email support@vestmarkets.com or use in-app Intercom and ask in writing: "Is a signal tool that alerts me, with me placing every order by hand in the Vest UI, permitted on Vest Capital accounts? Is there any API route (e.g. §2A institutional addendum) for funded accounts?" Keep the reply on file.

**Note for BRAIN cost model (outside this lane):** official docs say crypto taker fee = **1 bp** and maker = **0**, and the FAQ says "standard trading fees … apply in the Evaluation Phase, the same as once Live". That contradicts the "Vest charges NO fees" note in BRAIN.md. Fees are zero only for maker/limit fills.

### Public discussion and ban reports
- I found no public Discord, X or Reddit thread where Vest staff rule on bots or semi-automation. I also found no reports of traders banned for automation. Vest's Discord is `discord.com/invite/vestmarkets` (linked in the app) and its X account is `x.com/vest`. Neither is indexed in a way I could search.
- Third-party summaries all agree with the official text:
  - Phidias (18 Nov 2026): https://phidiaspropfirm.com/education/vest-markets-copy-trading. "API documentation card … 'Coming soon'", trade copiers are Third-Party Tools, no built-in copier.
  - roya-trading (updated Sep–Dec 2026): https://roya-trading.com/blog/best-prop-firm-trading-bots-api/. Vest has no API on funded accounts, "a bot has nothing to connect to".
  - whichprop.co lists Vest's bot policy as "Unclear".
- **Warning.** A third-party desktop app, PerpsCopier (https://perpscopier.com/vest-markets-api.html, "Powered by SignalTradeApp", not affiliated with Vest), advertises TradingView-webhook and copy automation "on the Vest API". You log in with Vest's email code; no API key is needed. On a Vest Capital account this is exactly what the API ban excludes, so it is not a compliant route for funded accounts. Its own risk note says "check that your firm allows copy trading".

---

## 3. Vest integrations inventory (as of 2026-12-14)

| Item | Status | Evidence |
|---|---|---|
| Public API for Primary (own-capital) accounts | **Exists, undocumented today.** Signed REST/WS: wallet links a "randomly generated signing key and an API key". Endpoints include `/v3/auth/challenge` and `/v3/auth/register` (EIP-712), and the session carries an `isFunded` flag. Public market data: `server-prod.hz.vestmarkets.com/v2` (`/exchangeInfo`, `/klines`), WS `wss://ws-prod.hz.vestmarkets.com/ws` (`SYMBOL@depth`, `@ticker`, `@trades`; klines do not stream). App REST base is `api-gateway.hz.vestmarkets.com`. | App bundle strings; fees page; github.com/Dxnn-s/vest-takehome README (verified Oct 17–18 2026). The old docs (`docs.vest.exchange/vest-api`) are dead (Cloudflare 1014); Wayback has a 2025-10-14 snapshot, which was unreachable from this container. Note: `server-prod.hz.vestmarkets.com` returns 502 (unreachable) from **this** container. |
| Official SDKs (PyPI/npm) | **None found.** PyPI: `vest-exchange`, `vestmarkets`, `vest-sdk`, `vest-markets` all 404 (`vest` is an unrelated package). npm: `vest-sdk`, `@vestmarkets/sdk`, `vest-exchange` all 404. | registry checks 2026-12-14 |
| Community clients | `0xikarus/vest_exchange_api` (TS wrapper: createOrder, getAccount, tickerLatest), `yannickul/vest-exchange-python-code`, `Dxnn-s/vest-takehome` (market-data chart). All unofficial. | GitHub search |
| CCXT | **Not supported** (no `vest` in exchanges.cfg or README) | raw.githubusercontent.com/ccxt/ccxt |
| Hummingbot | **No connector** (`connector/derivative/vest_perpetual` → 404; not on hummingbot.org) | |
| TradingView | Vest **embeds** the TradingView Charting Library (CL v28.1.0) in its web app. It is **not** a TradingView broker integration (no `broker_VEST` on tradingview.com/brokers), so you cannot trade from tradingview.com and there are no TV-webhook-to-Vest routes. | bundle; tradingview.com/brokers |
| Webhooks / alerts | No webhook feature. In-app notification categories include **"Price Alerts"** and "Orders & Fills". | bundle i18n |
| Copy trading / trade copier | No built-in copier. Multi-Account Trading (below) is the native multi-account tool. | docs |
| Trading bots / grid bots | None native. | |
| Telegram bot | None. Telegram appears only as a field in the affiliate application. | bundle |
| Mobile | No native app found. The web app is an installable **PWA** (manifest `display: standalone`) and has phone layouts. | next.vestmarkets.com/manifest.webmanifest |
| Status page | https://vestmarkets.statuspage.io/ | bundle |
| Native order tools | Market, Limit, **Scale** orders; Reduce Only; **TP/SL attached at entry** (limit or market), editable from Portfolio or chart; TIF options. Available on Funded Accounts. | docs/trading/order-types |
| **Personal Limits** (soft breach) | User-set daily loss limit and/or daily profit target per funded account. When hit, Vest closes positions at market and cancels opening orders; resets 6:00 PM ET. A native risk automation. | docs/vest-capital/loss-limits |

### Multi-Account Trading (https://docs.vestmarkets.com/trading/multi-account-trading)
- One order from the order form or chart goes to **up to 10 of your own accounts**. Each account gets its own order and position.
- Needs a completed profile (identity verification). It is off by default: Settings → Trading → Enable Multi-Account Trading.
- **Funded accounts can be included**, but "You can pick one kind of account per order: your Primary Account, Evaluation accounts or Funded accounts. They cannot be mixed."
- Sizing modes: **Copy** (each account orders the typed size, or its max if it can't afford it) or **Proportional** (the typed size is the total, split by trading power; this is the default).
- Market and limit orders fan out to all picked accounts. **Scale orders go only to the active account.** TP/SL in the form applies to every account at the same price. TP/SL can also be group-edited from Open Positions (Group by Market) or by dragging on the chart.
- Each account succeeds or fails independently, with no automatic retry. On server timeout the notice "may have gone through", so check before retrying.
- Flatten / Flatten All / Close All. **Close All and Flatten All hit every account even if the table is filtered.**
- It is a manual UI feature, not an API. It is the sanctioned way to scale one human decision across up to 10 funded accounts (max 10 Funded Phase accounts per user).

---

## 4. Comparable prop programs that DO allow bots/API on funded accounts (fallback)

| Firm | Bot/API policy (primary source) | Venue / data | Cost / split / payouts | Notes and risks |
|---|---|---|---|---|
| **Propr** (propr.xyz, Propr Ltd, BVI) | Terms §8.11 and Funded Terms §8.8: "The use of automated trading software and AI-driven bots is permitted, provided that such tools do not interfere with the Platform's technical stability or involve Prohibited Conduct." FAQ: "Yes, with no restrictions. Propr is API-first." REST API `api.propr.xyz/v1`, `X-API-Key: pk_live_…`, 1,200 req/min, 1 key/user, Python and JS SDKs, Beta env (https://www.propr.xyz/developers). | Hyperliquid perps (crypto, stocks, index, commodity, FX). Accounts are "100% simulated"; some flow is routed to Hyperliquid. | 2-Step: $10k $100, $25k $250, $50k $450, $100k $749, $200k $1,499 (5% daily, 8% **trailing** max DD). 1-Step variants (e.g. Classic 1-Step 3% daily / 6% max); entry from about $25. Split **80%**. On-demand payouts in USDC, minimum $20, within 24 h, all positions must be closed, full profit sweep. Max $300k funded in aggregate. Fees = Hyperliquid pass-through (1-Step Max: 0.001%/fill). | Forbidden: latency/glitch exploitation, account sharing. "Off-the-shelf bots without individual customization may be flagged as coordinated trading." Trustpilot about 4.1–4.4 (53–75 reviews; third-party figures). On-chain payout transparency page. **Best fit for a hands-off bot.** Trailing DD on 2-Step is worse than Vest's static DD. |
| **HyroTrader** (hyrotrader.com) | FAQ: "Yes. HyroTrader allows trading bots, as long as the strategy is your own." Bybit challenge: "connect your bot directly to the Bybit demo API"; Hyro platform: "connect your bot to the Hyro platform"; BloFin: "BloFin demo API". Copy-trading services, account mirroring and external signals are prohibited. (https://www.hyrotrader.com/faq/hyrotrader-account/can-i-use-trading-bots-or-signal-bots-during-the-challenge-or-on-a-funded-account/) | Bybit demo (700+ USDT perps), BloFin demo, own Hyro platform (Bybit data, TradingView charts) | Hyro Core from $9 (5% max, 3% daily, 80%); One-Step from $69 (8% max / 4% daily, refundable fee); Two-Step from $59 (10% / 5%); Instant from $169 (5% / 3%, max 2% loss per trade). Split 80%, up to 90%. Payouts USDT/USDC, minimum $25, usually within 24 h. Site claims $9M+ paid, 1.7k+ funded. | 40% best-day consistency rule in evaluations. No martingale, no hedging across accounts, low-cap exposure cap. Bybit access is geo-restricted (no VPN; Tealstreet/Tiger terminals not for US). Note: Bybit returns 403 from this container. Trustpilot about 4.1 (mixed; third-party). |
| **Velotrade** (velotrade.com, Velotrade Re Ltd, HK) | https://velotrade.com/api-access: "Run algo strategies, bots, and automated systems with no extra fee and no approval process." API on evaluation **and** funded accounts. | DXtrade (dx.velotrade.com) REST + WebSocket push, no FIX. Rate limits 10 trade req/s per session. Simulated funds. | "Get funded from $40". Payouts "within 24 hours in USDC or USDT". Split not stated on that page. | Newer and less established; no independent payout record checked. Venue/data source not named. |
| **Kraken Prop** (ex-Breakout, kraken.com/pro/prop) | **No API.** Kraken support: Kraken Prop "does not currently offer API access", evaluation and funded; orders are manual. | Kraken Pro UI | From $20; split 80–90%; payouts about 24 h to your Kraken account; 3% daily loss; 3/5/6% max DD. | Not an automation fallback. The same situation as Vest. |
| Hypernova, Carrot Funding, FundingPips (via roya-trading) | Hypernova: own bot on one account allowed, no public API yet. Carrot: bots forbidden. FundingPips: own-built EA only (CFD firm). | | | Lower priority. |

All comparables are simulated-capital programs like Vest. Payout reputation figures are mostly from affiliate review sites; verify before paying.

---

## 5. Ranked compliant routes to automation

1. **Vest Capital, semi-automated signal mode (recommended now).** Our bot watches public market data (Binance/OKX/Hyperliquid in this container; Vest's public WS where reachable) and detects the sweep. It sends us an alert (Telegram/desktop to ourselves) with the exact entry, stop, TP and size for the account's static DD. A human places the order in the Vest UI as a **limit order with TP/SL attached**, which is 0 bp maker and survives the human going away. Optionally use **Multi-Account Trading** to apply one decision across up to 10 funded accounts, and **Personal Limits** as an automatic daily stop. The bot never touches Vest. This fits every official rule, with one open point: ask support in writing whether signal tools plus manual entry are fine.
2. **Fully automated bot on a Vest Primary (own-capital) account through Vest's own API.** API trading on Primary accounts is acknowledged ("same … rates apply to API transactions"), but the docs are "Coming soon" and no official SDK exists. Before building, ask Vest support for current API docs and confirm Primary-account API use is permitted. It uses our own money, so size it small. It is also the ideal way to measure real Vest slippage for the funded-account model. Do **not** run it against funded accounts, and don't mirror its signals into them automatically.
3. **Written permission or official API from Vest for funded accounts.** Ask support. The only contractual hook is the ToS §2A institutional addendum ("access certain features (including APIs)"), which applies to entities. Wait for an explicit, written yes before automating anything on a funded account.
4. **Fully automated bot at a bot-friendly perps prop firm.** First choice is **Propr** (Hyperliquid, API-first, bots written into its terms, 80% split, fast USDC payouts; watch the trailing DD). Then **HyroTrader** (Bybit/BloFin demo API, own-strategy bots only, 80–90%, consistency rule in evaluations, check geo-eligibility). Then **Velotrade** (DXtrade API, younger firm). Run the same strategy there while Vest stays manual. Read each firm's current terms before buying.
5. **Not allowed:** UI or browser automation of next.vestmarkets.com; reusing the web session's signing key or API key against funded accounts; third-party copiers or webhook bridges (e.g. PerpsCopier) on Vest Capital accounts; VPN or geo tricks (ToS §5(o)); anything that games latency or cross-venue pricing (§5(m)).
