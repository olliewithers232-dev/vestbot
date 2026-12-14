# Vest Capital funded accounts: combined research summary (2026-12-14)

Detailed sources: research_vest.md (official docs and API), funded/terms_and_timeline.md, funded/pricing_and_execution.md, funded/reviews_and_payouts.md, funded/automation_options.md.

## Rules that bind the bot
| Topic | Fact | Source quality |
|---|---|---|
| Binding document | Prop Terms, next.vestmarkets.com/prop-terms-of-service, updated 2026-12-08. Discord/social/marketing statements can't be relied on | official |
| Account nature | All accounts, Instant included, are simulated. Vest may model slippage, latency, partial fills and price impact (§8) | official |
| Max drawdown | Static floor from the starting balance, on equity incl. open PnL at MID, checked at any moment. A breach closes the account permanently | official |
| Daily loss limit | None on accounts sold since 2026-11-23 (optional soft "personal limits") | official notices |
| Fees | Maker 0. Taker: crypto 1 bp, stocks 1 bp, index/commodity 0.25 bp, FX 0.15 bp. Hourly funding on top. All count toward drawdown | official + verified via API |
| Allowed | Scalping, HFT, news trading, hedging across your own accounts. No consistency rule, no minimum days or hold time, no position-size cap | official |
| Banned | Self-matching (permanent ban); exploiting latency, pricing errors, risk limits, payout calculations or venue price differences; payout-gaming hedges; multiple identities; VPN evasion | official |
| Automation | No API on any Vest Capital account. Bots/copiers = "Third-Party Tools", used at your own risk, and they "do not excuse any violation". Nothing published allows a funded-account order path for bots | official |
| Leverage cuts (TLL) | Around NFP/CPI/PPI/FOMC/NVDA earnings and from Fri 4:10pm ET: positions over the cap are cut | official |
| Weekend | Index, stocks and FX lock. Stops can't execute while locked, so gaps fill at the reopen | official |
| Claims | Profit above the starting balance; close positions first; paid ~24h later; no cap or schedule. The floor is static, so a claim leaves the original buffer intact | official + inferred |
| Payout record | No confirmed denials; $112–$15k+ reported, arriving in 24–48h | third-party |

## Execution facts for the bot
- Order book with price-time priority and a Vest-run market maker quoting around an index. The old AMM was retired in Dec 2026.
- No stop-ENTRY orders. TP/SL only on an open position (market or limit). You can't add to a position that has active TP/SL. Orders on the same market merge into one position => max ONE position per market.
- Stops trigger on the mid, then fill at market. Prints are capped at ±25 bp of the index (indices) and ±50 bp (gold/BTC/ETH).
- The top user complaint is slippage beyond the estimate (stops especially). Model stops pessimistically.
- 58 markets: 4 crypto, 7 FX, 11 index/commodity, 36 stocks.

## Automation routes (compliant, ranked)
1. **Signal mode** for the funded account: the bot finds setups and alerts with exact entry/TP/SL/size, and the user places the order (optionally across up to 10 accounts with Multi-Account Trading).
2. **Own-capital Primary account via API**: API is listed as "coming soon". Ask support for docs and permission.
3. **Written permission** from Vest support for automation on funded accounts.
4. **Prop firms that allow bots**, as a fallback: Propr (Hyperliquid, written bot permission), HyroTrader (Bybit/BloFin API), Velotrade.
NOT acceptable: browser/UI automation, reusing web-session tokens, copier tools on funded accounts, or arbitraging Vest vs CME.

## What paper trading can do now
Vest's public market data (REST candles/tickers/trades, WS order book) needs no login. So the paper bot can run on Vest's real prices, apply Vest's own rules (drawdown floor at mid, TLL windows, weekend locks, one position per market), and output signals in a format ready for signal mode.
