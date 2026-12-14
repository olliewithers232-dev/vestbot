# Vest Capital (Vest Markets funded program): third-party and community evidence

Compiled 2026-12-14. Scope: review sites, Trustpilot, Reddit (through secondary citations), YouTube/X mentions.
Vest's own docs, terms and API are covered elsewhere in /brain. Anything below that "quotes the terms" is
a third party's reading of them; check it against the primary source before relying on it.

## 0. TL;DR for the bot project

1. **API trading is disabled on all Vest Capital accounts (evaluation, funded, Instant).** Every review site agrees
   (damnpropfirms, tradetanto, luxalgo, propifycompare, propfirmreviews.net, phidias, tradzu, thegodfunded,
   proptradingvibes). thegodfunded says "external bots cannot connect". No source documents anyone running a bot,
   TradingView webhook or API automation on a Vest Capital account. No source reports a ban specifically for bot use.
   One X post (26 Nov 2026, cited by bestprops) lists "automation tools" as a perk for users who complete the optional
   profile. That probably refers to Vest's built-in multi-account trading, which sends one order to up to 10 accounts. It is not an API.
2. **No documented pattern of denied payouts.** BestProps read the 40 newest Trustpilot reviews and found none
   describing "a refused or missing claim". damnpropfirms says "There's no payout-denial pattern". One Reddit comment about a
   denied first payout could not be traced (proptradingvibes).
3. **The terms give Vest the levers to deny or claw back payouts** (as quoted by bestprops, thegodfunded and propifycompare).
   Vest can withhold compensation during an "eligibility, error, or prohibited conduct review" and "may deny or recover
   compensation attributable to the conduct". Prohibited conduct includes exploiting **"technical errors, latency, risk limits,
   payout calculations, or differences among trading venues"**, front-running or trading against Vest's hedges,
   self-matching, multiple identities, collusion, VPN evasion and price/funding/oracle manipulation. A Dec 8, 2026 "program
   abuse" clause also covers exploiting fees, discounts, referrals and "payout structures", and multi-account setups that
   "exploit the economic structure of the Program". **A bot that arbitrages Vest perps against CME or spot, or that
   harvests stale prices or wicks, falls inside these clauses.**
4. **Execution quality is the number-one complaint.** About 10 of the 40 newest Trustpilot reviews cite slippage or bad stop/TP fills.
   Another 10 say prices don't track CME or the feed lags (bestprops count). Terms section 8 reportedly lets Vest "design and adjust simulated
   slippage, spreads, latency, partial fills, rejected orders and liquidity at its discretion" (propifycompare).
5. **All accounts are "simulated" under the prop terms (Oct 14 and Nov 23, 2026 versions)**, while the docs and marketing say "real Vest
   capital". Every serious reviewer flags this. Payouts reportedly come from "general corporate funds" (phidias).

## 1. Current rules as reported by third parties (Dec 2026)

| Item | Reported value | Notes / disagreement |
|---|---|---|
| Programs | 1-Step evaluation (preset or Customizer) and Instant. 2-Step removed from sale on 23 Nov 2026 (may return as "Vest Experimental") | Legacy 2-Step and legacy daily-loss-limit accounts keep their old rules |
| Eval sizes | $1K–$100K, plus a whitelist-only $500K (damnpropfirms). Tiers: Silver 5K, Gold 10K, Platinum 25K, Emerald 50K | luxalgo and thegodfunded still say a $50K max. $100K evals added 10 Dec 2026 (propfirmreviews.net) |
| Eval prices (default 10% target / 6% DD / 80% split) | $22 (1K), $180 (10K), $430 (25K), $850 (50K), $1,790 (100K), $8,920 (500K) | damnpropfirms, checked 10 Dec 2026. Customizer range $13–$5,200 (phidias). Older 2-Step: $15/35/90/175 for 5/10/25/50K |
| Eval options | Target 5/10/15/20%. Max DD 6/7/8%. Split 70/80/90/95% | |
| Instant | $500–$100K. Price = drawdown amount: 2% on $500 ($10), 4% otherwise (e.g. $200 for 5K, $1,000 for 25K). 95% split | Several sites say Instant goes up to $50K only |
| Drawdown | **Static**, from starting capital, never trails. Checked on **equity including open P&L**. Breach closes the account "immediately and permanently, no warning, no grace period, no appeal" | thegodfunded: help centre and FAQ conflict on whether touching the floor exactly counts as a breach |
| Daily loss limit | None on accounts sold since 23 Nov 2026. Legacy accounts: 3% or 4% of balance at 8:00 PM ET (excludes open P&L) | Optional free "Personal Limits" (soft DLL or profit target) flatten the account and pause it until 6:00 PM ET without failing it |
| Consistency / min days / time limit | None / none / none | Everyone agrees |
| Leverage (funded) | FX majors 100x, SP500-PERP (ES) 75x, NAS100-PERP (NQ) 50x, BTC/gold/NVDA 25x, ETH/silver 15x, SOL/WTI/TSLA 10x, most stocks and ETFs 5x | Temporary Leverage Limit: index and FX drop to 5x, gold and silver to 3x, from 5 min before to 1 min after NFP/CPI/PPI/FOMC/NVDA earnings, and from Fri 4:10 PM ET to reopen. Single stocks go to 1x around their own earnings. Oversized positions are auto-reduced, or closed if more than 1% below start (thegodfunded). Older reviews say "up to 75x" or "50x" |
| Fees | Maker 0%. Taker 0.0025% (index/commodity), 0.0015% (FX), 0.01% (stocks/crypto). Funding hourly | Evaluation fees are simulated but count toward loss limits |
| Banned instruments | XRP (and HYPE per some sources) on Vest Capital accounts | |
| Limits | Up to 10 live funded accounts (including Instant) and 100 evaluations per user. One profile per person | |
| Claim process | Close all positions and orders, then Claim Profit (irrevocable). Credited to the Primary Account "within 24h". Then withdraw USDC (min 1 USDC, no fee) on Base or Arbitrum One. Instant until a $50K rolling 24h total is reached, then 24h processing | Docs say 24h processing for all withdrawals; homepage says "immediately". Traders report about 24–48h end to end in practice |
| KYC | None required up to $50K. Required for $100K/$500K. Vest "may ask anyone at any time" | |
| Refunds | Card only, within 3 days, only if no trade has been placed (one trade voids the refund for a multi-account purchase). Crypto and payout-balance purchases are final | tradzu says 28 days, which is an outlier and probably wrong |
| Strategies | Scalping, HFT, news trading (subject to leverage caps), overnight and weekend holding allowed. Cross-account opposite positions allowed since 23 Nov 2026; **self-matching = ban** | |
| Order types | Market, Limit, Scale, Reduce-Only, GTC/IOC/FOK, post-only, TP/SL. **No stop-entry orders** | Stops trigger on **mid price**, then fill **at market** (damnpropfirms) |
| Entity / law | Prop terms: Vest Labs Inc. (Delaware), AAA arbitration. Exchange: Vest Exchange Inc. (Panama) | thegodfunded and tradzu say Panama law and arbitration, so sources conflict. Liability is capped at the greater of fees paid or US$100. No regulator named |
| Restricted countries | Cuba, N. Korea, Iran, Russia, Syria, Philippines, Venezuela govt. US/UK listed in the exchange ToS (Primary Account), not in the prop terms | Unresolved whether US/UK users can withdraw from the Primary Account (bestprops) |

## 2. Real trader experiences

### 2a. Payouts received (positive)
- Trustpilot (vestmarkets.com, 2.9/5, 51 reviews; 51% 1-star, 43% 5-star; Vest has not invited reviews), read 2026-12-14:
  - "v Paul" (DE, 20 Nov 2026): over $10k in payouts, "never anything denied". Notes slippage "sometimes hits the daily DD".
  - "Kyle Ganse" (US, 20 Nov): more than 100 evaluations, $10k+ net payouts.
  - "Liviu Florin Mitea" (RO, 20 Nov): 15k+ payouts. Payouts took about 48h (24h claim + 24h withdrawal), then became same-day after about $10k paid.
  - "ivan CD" (NL, 20 Nov): $2k paid in one day.
  - "Archit" (AU, 9 Dec): two payouts, about $550 and $112.
  - "Frank" (GB, 6 Dec): two payouts.
  - "customer" (US, 24 Oct): $1,400 withdrawn within 24h of buying a $200 live account.
  - "RKING FX" (PH, 31 Oct): two payouts in one day on a $5K account.
  - "S M" (US, 13 Nov): "paid out every time", fills good.
- damnpropfirms on-site reviews (6 reviews, all 4.5–5, affiliate site): only one reports a payout ("Sterling", $25K funded, paid same day). Complaints there: spreads ("Shock"), wicks and volatility ("Mr Monopoly").
- Reddit (cited by bestprops, threads read 26 Oct 2026; I could not fetch Reddit directly):
  - r/DamnPropFirms, 1 Oct 2026, /comments/1wv3vz8: 13 claims from 30 Sep to 1 Oct on $25K 90% accounts, $9,781.95 completed and $12,326.76 processing. **The poster is a paid Vest referral affiliate.**
  - r/DamnPropFirms, 4 Oct 2026, /comments/1wx7erj: 41,483.07 USDC withdrawn to Kraken and Robinhood on 2–3 Oct. Same affiliate.
  - r/VestProp, 16 Oct 2026, /comments/1x7srfx: claims "still showing as processing 23.5 hours after my requests". Later: three four-figure payouts "approved 10 minutes shy of 24 hours".
  - r/PropFirmTester, 22 Oct 2026: con listed as perp prices that "can decouple from CME futures". USDC only, no fiat.
  - r/LucidProp, 11 Oct 2026: commenter asking for non-affiliate payout proof.
- Affiliate authors: damnpropfirms claims 30 withdrawals totalling $636,126 (largest $71,172.70 on 21 Oct, 10.8h). Its own figures are internally inconsistent. proptradingvibes reports 4 payouts Oct–Nov 2026, each faster than 24h (no amounts). A Kyle Kozlowski YouTube video reportedly shows $60k USDC withdrawn in 3 days (cited only by damnpropfirms). PropFirmMatch: "payout data unavailable". Tradzu cites a tracker showing over $45M paid in the 30 days to 21 Nov 2026 (unverified).

### 2b. Payouts denied, accounts terminated, account problems
- **No verified payout denial found anywhere.** One untraced Reddit comment about a "denied first payout" (proptradingvibes, 5 Dec 2026).
- **Bans without explanation after slippage:** Trustpilot "KjfxG"/"nischith nischi" (IN, 18 Nov and 25 Nov 2026, likely the same person) bought 3 accounts; estimated slippage was $8–10 and actual was about 3x higher; "accounts were banned without explanation"; support did not resolve it. The stated reason is unknown. The likely ground is multi-account or self-matching enforcement, but that is speculation.
- "customer" (CA, 9 Nov): account "taken over"; trades filled below the TP price and the TP did not trigger.
- "SG" (US, 2 Nov): **two GBPUSD short limit orders merged into one position, and the second order's stop overwrote the first's**, causing a larger loss. Refund denied; the trader says the behaviour is undocumented. Relevant for the bot: Vest appears to keep **one position per market with one TP/SL**, not per-order brackets.
- "Josh" (US, 12 Nov): a platform issue caused losses; support said affected accounts would be replaced, and the replacement arrived in about 15 minutes.
- "hamza chibi" (MA, 12 Nov): paid account never delivered; support told them to stop contacting.
- "June Wong" (US, 2–5 Nov): unexplained charge; "Payment Issue" tickets got only an AI bot ("Fin") reply and a greeting from a human. Plans a chargeback. A Dutch Trustpilot reviewer reports the same unanswered-ticket experience.
- "Jean Luc VYIZIGIRO" (BI, 3 Nov): NQ stop filled at 28194 against a stop at 28186 (8 points of slippage, no news). Support took 2 days and suggested buying again.

### 2c. Execution-quality complaints (slippage, spreads, stops, price feed, wicks)
- **Slippage beyond the on-screen estimate.** Vest shows an "estimated slippage" and an estimated "Fail Price" on the order ticket. Several traders report actual slippage about 3x the estimate. "Michal" (PL, 10 Dec) calls it the "worst slippage ever". "something something" (JP, 10 Dec) says it is the worst they've seen and that **scalpers are disadvantaged**. "Joshua Cook" (US, 1 Dec), "Serban Alexandru" (NL, 26 Nov: "slippage and fees are high"), "Giovanni" (IT, 27 Oct: "slippage and commission are insane"), "yourex" (CA, 7 Dec: entry slippage up to about $0.50 on liquid stock perps).
- **Stops and TPs filling worse than set.** "Berkay" (UK, 14 Oct: "all fill are different than what you choose", frozen charts, SL/TP filled at worse levels). "ShotPath" (US, 3 Nov: NQ stop hit at 10x when other firms' NQ didn't move that far). damnpropfirms explains the mechanism: stops trigger on mid and execute at market.
- **Prices don't match CME / "not real price".** "Giuseppe Calamia" (CA, 3 Nov: price action doesn't match NQ), "Fossil" (DE, 21 Oct: "does not provide genuine futures market prices"; calls it a CFD), "donttrust" (US, 15 Oct: "candles do not equate to anything"), "customer" (US, 4 Dec: not real CME data), "Rushil Sharma" (CA, 4 Dec: data lag blew two $10 accounts). damnpropfirms concedes Vest perps "can print moves CME doesn't, especially overnight and around the Friday close". Tradzu: weekend perp prices come from oracles and models.
- **Spreads:** tight on NAS100/SP500 perps in regular hours, wider elsewhere, overnight and in the 5–6 PM ET maintenance hour (damnpropfirms). "Shock" (damnpropfirms review) dislikes the spreads.
- **Wicks:** "Mr Monopoly" (damnpropfirms) dislikes wicks and volatility.
- **Counter-evidence:** "S M" (good fills), "ivan CD" (good execution), "joe no milk" (SG, 14 Dec: notes slippage but manages it with limit orders), "Cashbox_ i" (blames internet lag), and the proptradingvibes author (slippage "in line with the market" on NQ/ES at the NY open; an impression, not measured). bestprops counted 3 of 40 reviews praising fills.
- **Vest's response pattern:** asks for account ID and order timestamps by email and suggests limit orders (0% maker). No reviewer reports a refund or adjustment for slippage.

### 2d. Platform incidents (exchange-wide, 2026)
- 15 Apr 2026: a pricing issue caused erroneous liquidations on about 10% of active accounts; platform rolled back to a snapshot.
- 8 Jun 2026: a large order (ES) moved price enough to liquidate users; compensated.
- 30 Jun 2026: EWY mispricing hit about 20 accounts; P&L adjusted.
- No incident report published since (damnpropfirms). A ~12 Nov platform issue was handled by replacing accounts (Trustpilot "Josh").
- Sources: damnpropfirms, tradzu, phidias, propfirmreviews.net. None independently verified.

### 2e. Bots / automation / TradingView
- No third-party or community report of anyone running a bot, API script, TradingView alert bridge or EA on a Vest Capital account, and no report of a ban for it.
- All reviewers state that API is disabled on Vest Capital accounts. Third-party trade copiers exist "at your own risk"; Vest "doesn't build, endorse or support them" (damnpropfirms). A first-party copy-trading tool is "being prepared".
- Built-in multi-account trading (one order to up to 10 accounts) requires a completed profile (bestprops, citing Vest docs).
- Implication: any bot would have to drive the web UI (browser automation) or use the Primary-account API, which is not a Vest Capital account. Neither route is endorsed, and the first may breach the anti-latency and "technical errors" clauses if it is used to exploit pricing. **Clarify with Vest in writing before deploying.**

## 3. Where sources disagree
- Real vs simulated capital: docs and marketing say real; prop terms (Oct 14 and Nov 23) say "All Accounts, including Instant Funded Accounts, are simulated". The terms govern.
- Max account size: $50K (luxalgo, thegodfunded, older pages) vs $100K and a $500K whitelist (damnpropfirms, propifycompare).
- Max leverage: 50x / 75x / 100x depending on page and date.
- Instant DD: "2% or 4%". It is 2% only on the $500 size and 4% on all others.
- Governing entity and law: Delaware/AAA (proptradingvibes, damnpropfirms) vs Panama (thegodfunded, tradzu).
- Payout speed: "immediately" (homepage) vs 24h claim + 24h withdrawal (FAQ and traders).
- Minimum claim: "no minimum" vs $1.
- Legacy DLL reset is 8:00 PM ET, while Personal Limits and the trading day reset at 6:00 PM ET.
- Trustpilot score: 3.1 (19–27 reviews, Oct–Nov) falling to 2.9 (51 reviews, Dec 14).

## 4. Affiliate / bias status of sources
| Source | Status |
|---|---|
| damnpropfirms.com | **Affiliate** (code DGT, earns on referrals). The author trades Vest. Most detailed source, and critical on the terms |
| proptradingvibes.com | **Affiliate** (code YPPROPTRADINGVIBES). The author trades Vest |
| propfirmreviews.net | **Affiliate** (code 3HPROPFIRMREVIEWS) |
| funded.now | **Affiliate** (FTC disclosure) |
| thegodfunded.com | Affiliate links ("firm may pay commission") |
| propifycompare.com | Undisclosed, but uses a referral-style link and auto-applies a 10% code, so probably an affiliate |
| tradetanto.com | No disclosure; has an "Affiliate Program" footer |
| luxalgo.com | Not stated |
| phidiaspropfirm.com | **Competitor** (Phidias CMO) |
| tradzu.com | Says it is "not a Vest partner" but promotes its own partner credits |
| bestprops.com | States no affiliate relationships, no codes. Most neutral aggregator |
| tradeinformer.com (David Kimberley) | Independent editorial, skeptical |
| Reddit payout-proof poster | Paid Vest affiliate (self-disclosed) |
| Trustpilot | Unsolicited. Reviewers allege influencers get free accounts and retainers; some 1-star reviews push rival firms ("VINE HASH", Lucid, Tradeify), so possible competitor astroturf too |

## 5. Sources (accessed 2026-12-14 unless noted)
- https://www.trustpilot.com/review/vestmarkets.com (pages 1–3) — 2.9/5, 51 reviews
- https://nl.trustpilot.com/review/vestmarkets.com — earlier 3.1/27 snapshot
- https://damnpropfirms.com/prop-firms/vest-markets-review/ (updated Dec 2026; prices checked 10 Dec, payouts synced 14 Dec)
- https://damnpropfirms.com/perpetual-futures-prop-firms/vest-markets/reviews/ (6 reviews, Oct–Nov 2026)
- https://tradetanto.com/learn/vest-markets-rules (updated 2 Dec 2026)
- https://bestprops.com/payouts/vest-markets-payouts/ (checked 12 Dec 2026; Reddit read 26 Oct 2026)
- https://propifycompare.com/firm/vest-markets (8 Dec 2026)
- https://propfirmreviews.net/reviews/vest-markets/ (Oct 8 to Dec 13, 2026)
- https://proptradingvibes.com/de/blog/is-vest-markets-legit (5 Dec 2026)
- https://thegodfunded.com/en/firms/vestmarkets/ (12 Dec 2026)
- https://www.luxalgo.com/prop-firms/vest-markets/ (undated, 2026)
- https://phidiaspropfirm.com/vest-markets-review (read 10 Dec 2026)
- https://funded.now/guides/vest-markets-payouts (18 Oct 2026)
- https://tradzu.com/blogs/vest-markets-review-2026 (28 Oct 2026, updated 3 Dec 2026)
- https://tradeinformer.com/prop-weekly/is-vest-markets-just-an-offshore-cfd-broker (David Kimberley, 6 Nov 2026)
- Reddit, via bestprops (not fetched directly; reddit.com blocked from this environment):
  - https://www.reddit.com/r/DamnPropFirms/comments/1wv3vz8/vest_markets_prop_firm_payout_proof_13_requests/
  - https://www.reddit.com/r/DamnPropFirms/comments/1wx7erj/vest_markets_payout_proof_41483_in_usdc_withdrawn/
  - https://www.reddit.com/r/VestProp/comments/1x7srfx/vest_markets_rules_fees_payout_times/
  - https://www.reddit.com/r/PropFirmTester/comments/1xcfg9a/vest_markets_added_50k_emerald_account/
- Not retrievable: propfirmmatch.com (403), proptraderz.com (403), propfirmtrading.net (429), reddit.com (blocked). No X/Twitter threads or YouTube transcripts were found beyond the single Kozlowski video mention.

## 6. Gaps / to-do
- Reddit was not read first-hand. If access becomes possible, read r/VestProp in full (it is the firm-specific sub) and search r/Daytrading for "vest" (21 Oct 2026 Instant-account debate).
- No quantitative slippage data exists. The bot should log its own (expected vs fill, mid at trigger vs stop fill) from day one.
- Ask Vest in writing: is UI automation or the Primary-account API allowed for Vest Capital accounts? What exactly is "exploiting latency / differences among trading venues"?
