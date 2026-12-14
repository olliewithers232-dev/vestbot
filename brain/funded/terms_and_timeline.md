# Vest Capital: legal terms, official notices and 2026 rule-change timeline

Researched 2026-12-14. Scope: Vest's own legal documents and official announcements. Vest Capital product pages on docs.vestmarkets.com are covered in another file and are cited here only to cross-check.

## 0. Where the documents are (all verified 2026-12-14)

| Document | Location | Last-updated date shown | Issuing entity |
|---|---|---|---|
| **Vest Prop Trading Terms of Service** (governs Vest Capital) | https://next.vestmarkets.com/prop-terms-of-service | **December 8, 2026** | Vest Labs Inc., Delaware |
| Exchange Terms of Service (Primary Account / exchange) | https://next.vestmarkets.com/terms-of-service | October 6, 2026 | Vest Exchange Inc., Panama |
| Vest Exchange and Prop Trading Privacy Policy | https://next.vestmarkets.com/privacy-policy | **October 14, 2026** | Vest Exchange Inc. (covers the Program too) |
| Refund Policy | https://docs.vestmarkets.com/resources/terms-and-privacy-policies/refund-policy.md | November 16, 2026 | n/a |
| Exchange Notices (current platform) | https://docs.vestmarkets.com/platform/exchange-notices.md | dated entries | n/a |
| Exchange Notices (old trade.vestmarkets.com) | https://docs.vestmarkets.com/resources/resources/exchange-notices.md | dated entries | n/a |
| Incident Reports | https://docs.vestmarkets.com/resources/resources/incident-reports.md | dated entries | n/a |
| In-app FAQ (official, shipped in the web app) | https://next.vestmarkets.com/faq | undated, current build | n/a |

The legal pages are a single-page app. Their text is embedded in the JS bundle `https://next.vestmarkets.com/assets/index-Gd4478nU.js` (the build live on 2026-12-14). Plain curl returns only an empty HTML shell. I extracted the text from the bundle. Older versions could not be fetched: the Wayback Machine was unreachable through the proxy.

Official channels named in the app: X `https://x.com/vest`, Discord `discord.com/invite/vestmarkets` ("Our only official Discord"), LinkedIn `linkedin.com/company/vestlabs`, support@vestmarkets.com, and team@vest.exchange (the legal and dispute address). I could not read the X or Discord posts themselves (UNVERIFIED).

### About the "Oct 14" and "Nov 23" dates
- **Oct 14, 2026** is the current *Privacy Policy* date (verified). One third-party review (alexfirdaus.com) also cites a Prop Terms version "updated October 14, 2026". According to that review, that version named Vest Exchange Inc. (Panama), capped liability at 100 Panamanian Balboa and sent disputes to arbitration in Panama. **UNVERIFIED (secondary source).**
- **Nov 23, 2026**: on this date the Exchange Notice announced the Vest Capital changes, and third parties (damnpropfirms, phidiaspropfirm) report that the Prop Terms were rewritten and re-dated. They say the operator moved to Vest Labs Inc. (Delaware) and a KYC-circumvention clause was added. **The notice is verified; the terms-rewrite details are secondary.**
- **Dec 8, 2026**: the **current** Prop Terms carry this date (verified). It is a further revision after Nov 23 and is the version quoted below.
- Third parties also mention Prop Terms versions dated Sept 28, Oct 20, Oct 28 and Nov 12, 2026 (UNVERIFIED).
- Section 6(r) of the current terms promises "reasonable advance notice of material changes through your registration profile or email". The preamble, by contrast, says the terms "may be amended ... at any time and without prior notice". Re-check the date at the top of /prop-terms-of-service regularly.

---

## 1. Prop Trading Terms (Dec 8, 2026): clauses that matter for a bot

All quotes below are from https://next.vestmarkets.com/prop-terms-of-service, "Last updated: December 8, 2026", unless marked otherwise.

### 1.1 Automated trading, bots, EAs, API and third-party tools
**No clause in the Prop Terms bans bots, EAs, algorithmic or automated trading.** The words "algorithmic", "EA" and "copy trading" do not appear in the terms. Bots are mentioned only in three places:

- §9 Third-Party Tools: they are acknowledged but not endorsed, and you carry all the risk:
  > "Third parties, including members of the Vest community, may develop, provide, or make available software, bots, scripts, browser extensions, APIs, analytics, trade copiers, indicators, account management tools, or other products or services that interact with or are used in connection with the Program (collectively, "Third-Party Tools"). ... We do not develop, control, endorse, warrant, or support any Third-Party Tool ... Your use of any Third-Party Tool is entirely at your own risk ... we are not responsible for any ... loss, Account suspension or termination, failed or unintended virtual trade, loss of data, credentials or access, reduced or denied compensation ... Use of a Third-Party Tool does not excuse any violation of this Agreement or the Program Rules, and you remain responsible for all activity submitted through or associated with your Account."
- §5(l): bots are named only as a *channel* for manipulation:
  > "engage in wash trading, Self-Matching, spoofing, layering, matched or prearranged trading, marking the close, pump-and-dump schemes, or manipulation of price feeds, oracles, funding rates, or liquidation triggers in connection with the Program, whether directly or indirectly through other accounts, bots, entities under your control, or coordinated Persons;"
- §2A, institutional users only:
  > "We may require an Institutional User to execute a separate institutional addendum or other supplemental terms as a condition to access certain features (including APIs)."

**API trading is a product restriction rather than a terms clause, and it is explicit.** From the in-app FAQ (next.vestmarkets.com/faq, current build):
  > "Is API trading supported on Funded Accounts? No. API trading is not available in the Evaluation Phase or on Live Funded Accounts, including Instant Accounts."

The docs say the same (https://docs.vestmarkets.com/vest-capital/overview.md): "**API trading is not currently available** on any Vest Capital account, in the Evaluation Phase or the Funded Phase."

**Implication for the bot:** the terms do not forbid automation as such. However, Vest does not offer an official API path for funded accounts. A bot that drives the web app's private endpoints or browser session is a "Third-Party Tool" used at your own risk. It could also fall under the catch-all clauses: §3(iv) on reverse engineering, §5 "exploit technical errors, latency", and "Program Abuse". **No Vest statement explicitly permits or forbids UI automation (UNVERIFIED either way).** Get written confirmation from support before running it.

### 1.2 Strategies explicitly allowed (official FAQ, current build)
> "Are any trading strategies prohibited? Scalping, news trading and high-frequency trading are allowed, and so is cross-account trading, same or multi asset. Self-matching isn't allowed: you can't knowingly cause orders on your own accounts to fill against each other. Abuse of the program in other ways is also prohibited under the Prop Trading Terms."

> "Is there a consistency rule? No. There's no cap on how much of your profit can come from a single day and no requirement to spread profits evenly."

> "Are there restrictions on trading during news events? You can trade before, during and after news releases. Around major news events and over weekends, maximum leverage on some markets may be temporarily reduced (the Temporary Leverage Limit)."

> "Is there a minimum number of trading days? No. There is no minimum number of trading days in the Evaluation Phase or on a Live Funded Account, and no time limit."

> "Is there a maximum position size or leverage cap? On Funded Accounts, maximum leverage varies by market and is shown in the order form. ... There's no separate position size limit: your exposure is limited by your account's Max. Drawdown and, on accounts that have one, the Daily Loss Limit."

Topics with **no rule found** in the terms or FAQ: minimum hold time, tick scalping, latency arbitrage as a named strategy, news straddling as a named strategy, gambling or "all-in" behaviour, maximum risk per trade. The only hooks for these are the catch-alls in §5 (see 1.4).

### 1.3 Hedging, multiple accounts and self-matching
§5 (current):
> "Notwithstanding the foregoing, you may maintain offsetting positions across permitted Accounts, including long and short positions in the same instrument (for example, NAS100-PERP) or correlated instruments (for example, long NAS100-PERP and short SP500-PERP). Such hedging, without more, is not a Prohibited Use. However, you may not knowingly cause, arrange, or attempt to cause opposing buy and sell orders submitted through Accounts or other accounts you control, or Persons acting in concert with you, to execute against one another through Vest Exchange or any actual or simulated order book or matching mechanism ("Self-Matching"). This includes activity you know or reasonably should know will result in such a match. ... If we reasonably determine you engaged in Self-Matching, we will permanently ban you from the Program ..."

FAQ example of self-matching: "for example by placing a resting limit order to be filled when another of your accounts is closed out."

These limits sit on top of the hedging permission, in "Program Abuse; Economic Exploitation and Circumvention":
> "(ii) engaging in hedging, offsetting positions, coordinated trading activity, correlated strategies or other arrangements that exploit the economic structure of the Program ..., artificially reduce or eliminate aggregate economic exposure through such exploitation, or improperly shift risk or losses to us or our Affiliates. The permission to maintain offsetting positions described above does not authorize such conduct;"
> "(iii) creating, accessing, using, coordinating or otherwise utilizing multiple Accounts, including Accounts held or operated by other Persons or accounts maintained on other platforms, to exploit the Program ..."
> "we may consider the overall economic substance, purpose and effect of the relevant activity ... rather than evaluating individual Accounts ... in isolation."

**Implication:** opposite-side "account flipping" across your own funded accounts, or hedging against another firm or your own exchange account, is the textbook case of (ii) and (iii). A legitimate long and short hedge is fine. Hedging designed to game the drawdown and payout structure is not.

Account limits (§2): "You may maintain only one user registration profile, but may open ... up to ten (10) Instant Funded Accounts and up to one hundred (100) Evaluation Accounts at any one time ... These limits apply per user, not per email address, device, wallet, payment method, or set of credentials."

### 1.4 Other prohibited uses relevant to a bot (§5)
> "(i) use an Account ... or submit, sequence, size, or coordinate Trade Ideas to manipulate or attempt to manipulate the price, liquidity, trading volume, funding rate, reference price, benchmark, oracle, or settlement value of any asset ..."
> "(j) submit Trade Ideas in a manner intended to cause, or that you know or reasonably should know is likely to cause, us ... to place, route, hedge, rebalance, liquidate, or unwind live trades in a way that distorts markets ... including where you expect our Hedging Transactions on Vest Exchange or elsewhere to produce that effect;"
> "(k) trade on Vest Exchange or any other venue ... to anticipate, induce, front run, trade against, or profit from the actual or expected market impact of our or our Affiliates' use of Trade Ideas or Hedging Transactions;"
> "(m) collude with another Person, use multiple identities or misuse multiple Accounts, or exploit technical errors, latency, risk limits, payout calculations, or differences among trading venues to circumvent Program Rules or obtain compensation based on artificial or distorted virtual results;"
> "(o) use any virtual private network (VPN) or other privacy or anonymization tools ... to circumvent ... the restrictions"
> "(vi) exploiting any error, omission, ambiguity, discrepancy, vulnerability, loophole, limitation or unintended interaction in or between the rules, systems, pricing, features ..."

These catch-alls are what would cover latency or stale-price arbitrage. That includes exploiting the gap between Vest's perp mid and CME or Binance prices, and exploiting pricing bugs (see the incident reports in §3). "Conduct may constitute a violation ... notwithstanding that ... such conduct is not expressly prohibited elsewhere".

### 1.5 Firm discretion: denying payouts and terminating
- §2: "We may suspend or terminate the provision of Services to you or your Account at our sole discretion, as required by applicable Laws, where we determine that you have violated ..."
- §5: "If we determine or reasonably suspect that you have engaged in any Prohibited Use, we may, in our sole discretion, suspend access or related payouts while we investigate ... If we reasonably determine that a Prohibited Use occurred, we may invalidate affected virtual trades or performance, deny or recover compensation attributable to the conduct, suspend or terminate ..."
- Preamble: "We may modify, suspend, or terminate any aspect of the Program, including evaluation criteria, compensation structures, or eligibility requirements, at any time in our sole discretion."
- Protections for the trader, §6(r): "We will not retroactively apply newly introduced conditions or simulation methods to otherwise valid completed activity, or use a later rule change to deny or reduce compensation earned under the rules in effect for that activity." Also: "Suspension or termination does not, by itself, forfeit compensation already earned". Review requests go to team@vest.exchange.
- §6(q) Non-reliance: you may not rely on "any statements made on social media, Discord, or marketing materials" that are not in the Agreement. **Discord or X assurances (for example "bots are fine") carry no contractual weight.**

### 1.6 What "simulated" means
- Preamble: "**All Accounts, including Instant Funded Accounts, are simulated.** No real trading capital, assets, margin, or collateral are credited or entrusted to you. Fees purchase access to the applicable Program services, not assets or a live trading account."
- §6(a): "Users do not execute live trades ... A Trade Idea is an input to the simulation, not an instruction requiring a live transaction." Under §16, Vest may "record a Trade Idea internally and simulate or calculate a hypothetical outcome without executing any transaction" or "execute, modify, or hedge a transaction based on a Trade Idea using our own capital".
- §6(d): "Compensation is paid from our general corporate funds ... we do not represent that payouts are funded by profitable live trading."
- **Contradiction:** the docs say "**Real Vest capital.** Not simulated, actual platform capital backing your positions." (docs.vestmarkets.com/vest-capital/overview.md), and the in-app marketing FAQ says "Once you pass and claim your Funded Account, it goes live". The terms control (§6(q), §19).

### 1.7 How execution prices are determined (§8 Simulation Methodology)
> "We may, in our sole discretion ... design, apply, and adjust simulated market facts, assumptions, and variables ... These may include volatility, price gaps, spreads, favorable or unfavorable slippage, liquidity and market depth, order size and concentration, execution latency, sequencing and queue priority, partial fills, rejected or unfilled orders, trading interruptions, funding charges, commissions, and other hypothetical transaction costs. We may model temporary or lasting price impact and other downstream effects of your simulated activity ... These effects may influence later simulated prices, fills, available liquidity, performance, or risk calculations and **may take account of related Accounts or aggregate activity**."
> "Simulation inputs may use market data, proprietary models, or actual execution data, but need not reproduce an available quote or an actual trade. ... **Reference prices are not guaranteed fill prices**"
> Good faith: "We will not selectively worsen a user's fills or results merely because the user is profitable ... Different treatment based on relevant factors such as instrument, timing, size, liquidity, strategy, Account type, or identified abuse is permitted; identical outcomes across Accounts are not promised."
> Corrections: "We may correct or invalidate affected virtual trades or recalculate results to remedy identifiable material market data, pricing, processing, or calculation errors ..."

The Privacy Policy (Oct 14, 2026) adds that personal data is used for "testing, calibrating and improving simulation and risk models, such as models of slippage, volatility, liquidity and downstream price impact". It also says "common identity or device signals may be used to flag associated Accounts".

Operational pricing rules (in-app FAQ):
- "Mid Price is the midpoint between the best bid and ask. Charts, unrealized PnL, account values and TP/SL triggers use it. Orders fill at the bid or ask, so fills can differ slightly from the chart. Mark Price is used for liquidations only."
- "A stop loss triggers when the mid price reaches your level, then executes at market at the best available bid or ask. In fast markets, the fill can be past your level."
- App tooltip: "Fail Price: The estimated **Mid Price** at which this account would reach its Drawdown Limit."

**Implication:** in backtests, model fills at bid/ask plus slippage, and expect worse fills for larger size. Assume size-dependent impact may be applied *across all your accounts in aggregate*.

### 1.8 Fees: Vest DOES charge trading fees on funded accounts
The user's assumption that there are "no fees, only slippage" is **contradicted**:
- FAQ: "Are fees charged in the Evaluation Phase? Yes. The standard trading fees for each market apply in the Evaluation Phase, the same as once Live. Fees reduce your account balance and count toward Max. Drawdown and, on accounts that have one, the Daily Loss Limit."
- FAQ: "Maker fees are 0% on all markets. Taker fees vary by market and are shown in the order form ... For example, 0.0025% on NAS100-PERP, SP500-PERP and GOLD-PERP, 0.0015% on FX, and 0.01% on crypto."
- FAQ (instant vs evaluation): "Claim Profit, market access, leverage and fees are the same on both."
- Exchange Notice 10/30/2026: FX "Taker fees on these markets are also reduced to 0.15 bps."
- Terms §6(o): "Simulated commissions, funding charges, or other modeled trading costs are performance inputs under Section 8, not separately payable live trading commissions".
- Funding is charged hourly: "It is shown in the trading interface as a 1-hour average and settles hourly."
- No fee on the profit split ("Applied flat ... with no further fees or deductions") and none on withdrawals ("Vest doesn't charge withdrawal fees").

**So the costs are: taker fee (zero if you only make), funding, spread and slippage, and any modelled impact.** Taker fees are tiny on indices and FX but 1 bp on crypto. Use ALO (post-only) to pay no fees.

### 1.9 Drawdown definition and monitoring (official FAQ and docs)
- "Max. Drawdown ... **Static.** It is set when the account is created and never moves. It does not trail your profits and is not recalculated at the end of the day. ... If your account value, **including unrealized PnL**, falls below the floor **at any point**, the account closes immediately and permanently."
- Docs (loss-limits.md): "Account equity" here means the same thing as **Account Value** as labelled on UI. ... equality alone does not breach a limit." The FAQ wording "falls below" agrees. One third-party source says "touches", so treat the floor itself as the breach for safety.
- Account value is marked on the **Mid price** (app tooltip: mid price is "Used to mark your unrealized PnL and account balance"). One third-party review says "mark price" (UNVERIFIED; it contradicts the app).
- Measurement frequency: "at any point", meaning continuous and intraday. The exact tick or poll interval is not documented (UNVERIFIED).
- Hard Daily Loss Limit (only on pre-Nov-23 accounts and Vest Experimental accounts): "resets each day at 8:00 PM ET based on your account balance at that moment".
- Personal Limits (soft): "trading day runs from 6:00 PM to 6:00 PM ET, measured from your account value at 6:00 PM ET, unrealized PnL included". When hit, positions are closed at market and the account stays open. Execution at your exact level is not guaranteed.
- Breach: "closes the account immediately and permanently. There's no warning or grace period".
- Positions cannot be closed while a market is closed, so a weekend gap can breach the floor at the reopen. The 7/29/2026 notice says: "Traders holding positions over the weekend are exposed to greater risk".

### 1.10 Claim and payout conditions
- FAQ: "Close any open positions and orders on the account, then submit a Claim Profit request ... The minimum claim is $1. Your profit share is credited to your Primary Account 24 hours later. A claim can't be cancelled once submitted."
- "As often as you like. There is no cap on how frequently you can claim and no cap on the amount."
- Split: evaluation accounts 70/80/90/95% chosen at purchase; Instant 95% flat. (The claiming-profit docs page still says "80% or 90%", which is stale.)
- Terms §6(d): compensation depends on "eligible simulated activity and satisfaction of the applicable Program Rules ... subject to verification and the permitted reviews and corrections". §6(s) adds: "Payments must be made to a bank account, wallet, or payment account held or lawfully controlled by the registered user".
- Withdrawals from the Primary Account to an external wallet: 24-hour processing and a $50k rolling 24-hour limit. These do not apply to Claim Profit.

### 1.11 KYC
- FAQ: "Not to get started. You can buy and trade Funded Accounts up to $50,000 without verification. $100,000 accounts, and some higher account limits, require you to complete your profile (identity verification) first. **Vest may ask for verification at any time.**"
- Terms §2: "complete any verification we reasonably require before purchase, access, or payment of compensation, and on an ongoing basis ... We may decline access or suspend affected Accounts or payments while required checks remain incomplete". Spoofing KYC leads to a permanent ban and possible denial of unpaid compensation.
- Prohibited jurisdictions (prop terms): Cuba, North Korea, Iran, Russia, Syria, Philippines, plus the Government of Venezuela and sanctioned persons. The *exchange* ToS (Oct 6, 2026) also lists the **United States and United Kingdom**. That list affects Primary Account trading, not the prop program.

### 1.12 Account management by third parties and copy trading
- §6(s): "You may not sell participation in your Accounts or operate them for undisclosed third parties." Rights are "personal to the registered user".
- §5 Program Abuse (iii): you may not use "Accounts held or operated by other Persons" to exploit the program.
- Copy trading or signal *services* are not named. Trade copiers are covered only as "Third-Party Tools", at your own risk. Vest's own docs offer **Multi-Account Trading**: "Place one order across up to 10 of your Vest accounts" (docs.vestmarkets.com/trading/multi-account-trading.md). That is an official in-house way to mirror orders across your own accounts.

### 1.13 Refunds (Refund Policy, Nov 16, 2026, and Terms §6(p))
Card, Apple Pay and Google Pay purchases are refundable within 3 days **only if no trade has been opened**. Purchases with crypto or with the Vest or payout balance are never refundable. In a batch purchase, one trade on any account makes the whole batch non-refundable. **Do not let the bot place a test trade on a freshly bought account if you might want a refund.**

### 1.14 Liability and disputes (current)
Liability is capped at "the amount you paid to us ... or US$100, whichever is greater". Disputes go to AAA arbitration in Wilmington, Delaware, under Delaware law, with a class-action waiver. §12 adds that Vest is "not ... liable for any losses arising from the operational and infrastructure risks described in Section 8, including any resulting liquidations, pricing errors".

---

## 2. Timeline of Vest Capital and exchange rule changes in 2026

V = verified on Vest's own Exchange Notices, FAQ or legal pages. S = secondary source only (proptradingvibes changelog, thegodfunded, phidiaspropfirm, damnpropfirms, alexfirdaus). Treat S items as unverified.

| Date (2026) | Change | Source |
|---|---|---|
| Feb 12 | ~250 low-volume markets set to reduce-only from Feb 13; closed Mar 13 | V (old exchange notices) |
| Apr 15 | Pricing incident: ~10% of accounts hit wrong prices and ~90 erroneous liquidations; platform rolled back to a 14:30 UTC snapshot | V (incident reports) |
| May 13 | ~140 single-stock perps set to reduce-only from May 15; closed May 29 | V |
| Jun 8 | Sunday-overnight pricing bug (SP500-PERP): large orders moved price abnormally and caused liquidations, later compensated | V |
| Jun 30 | EWY pricing bug at the 9:30 ET open: erroneous PnL on ~20 accounts was adjusted | V |
| Jul 29 | Weekend pause for non-crypto from Fri Jul 31 8 PM ET (24/5). Positions are not force-closed | V |
| Sep 26 | Instant Account launched (95% split, price = max drawdown). 1-Step became build-your-own. 2-Step launched (10% then 5% target, 3% DLL, 6% DD, 80% split) | S |
| Sep 28 | Prop Terms version | S |
| Oct 6 | Exchange ToS current version | V |
| Oct 10 | Per-market leverage on funded accounts (ES 75x, NQ/RTY 50x; previously 5x across the board) | S |
| Oct 14 | Privacy Policy current version (V). A Prop Terms version dated Oct 14 named Vest Exchange Inc. (Panama), with Panama arbitration and a 100-Balboa liability cap (S) | V/S |
| Oct 14 | 5 markets (CRSR, NOK FX, SEK, SIL, TSEM) set to reduce-only from Oct 19; closed Oct 30 | V |
| Oct (pre-Nov 23) | FAQ called opposite positions across your own accounts "abuse", and "coordinating across funded accounts" was banned | S (phidias, damnpropfirms) |
| Oct 20, Oct 28, Nov 12 | Further Prop Terms versions reported | S |
| Oct 23 | 20 single-stock markets set to reduce-only from Oct 26; closed Oct 30 | V |
| Oct 30 | Funded FX leverage raised from 5x to 75x; FX taker fee cut to 0.15 bps | V |
| Nov 4 | Funded SILVER-PERP leverage raised from 5x to 15x | V |
| Nov 5 | 1-Step options widened (5/15% targets, 7/8% DD, 70/95% splits); $50k Instant and $50k 1-Step added | S |
| Nov 16 | Funded FX leverage raised from 75x to 100x. AMAT, GDX, GLD, IBM, MRVL, SLV and XRP-PERP set to reduce-only from Nov 20; closed Nov 27. Refund Policy re-dated | V |
| **Nov 23** | **Hard-breach DLL accounts removed from sale (existing ones keep their rules). 2-Step pulled from the Customizer (returns via Vest Experimental). Personal Limits (soft) added on every funded account. $1k and $2.5k sizes added. "Trading across your own accounts, in the same or different assets, is allowed. Self-matching is not allowed."** Prop Terms rewritten (operator moved to Vest Labs Inc., Delaware; KYC-circumvention clause added; offsetting-positions permission and Self-Matching ban added) | V (notice) / S (terms diff) |
| Nov 25 | Thanksgiving hours. Weekend TLL on Vest Capital accounts started at 12:10 PM ET on Nov 27 instead of 4:10 PM | V |
| Dec 1 | Old platform (trade.vestmarkets.com) deprecated; reduce-only from Dec 4; remaining positions closed Dec 11 4 PM ET; balances migrated to next.vestmarkets.com by Dec 14 | V |
| Dec 4 | 1-Step list prices raised 14 to 22% | S |
| Dec 6 | Affiliate commissions now post after 24 hours; abusive activity is not eligible | V |
| **Dec 8** | **Prop Terms current version** (Program Abuse / Economic Exploitation section, §9 Third-Party Tools, and the §8 simulation methodology are all present) | V (date). Which clauses changed vs Nov 23 is UNVERIFIED |
| Dec 13 | Weekend leverage on INTC, MU, NVDA, SNDK, SPCX and TSLA capped at 1x from Fri 4:10 PM ET | S (not yet on the Exchange Notices page when checked) |

Temporary Leverage Limit (FAQ, current): weekends (Fri 4:10 PM ET until reopen) cap index perps and FX at 5x and GOLD/SILVER at 3x. The same caps apply from 5 minutes before to 1 minute after NFP, CPI, PPI, FOMC and NVIDIA earnings. A single stock is capped at 1x around its own earnings. Orders more than 2% over the cap are cancelled and positions are reduced. If the account is more than 1% below starting capital, over-limit positions are **closed in full**.

---

## 3. Bot-relevant takeaways

1. **No official API for funded accounts** (FAQ and docs, explicit). Automation itself is not banned in the terms, but any non-API automation is an unendorsed "Third-Party Tool" used entirely at your own risk. Ask support in writing before going live, and keep the answer (§6(q) makes Discord or chat statements non-binding).
2. **Fees exist:** taker fees (0.15 to 1 bp) plus hourly funding count against drawdown. Maker fee is 0%.
3. **Drawdown** is a static floor on mid-marked equity including unrealized PnL, checked continuously. Breach ends the account permanently. Weekend gaps and TLL forced reductions are real breach risks.
4. **Fills are simulated.** Vest may model slippage, latency, partial fills, rejections and price impact, including aggregated across your related accounts. Reference price does not equal fill price.
5. **Allowed:** scalping, HFT, news trading, no consistency rule, no minimum days or hold time, and cross-account hedging. **Banned:** self-matching (permanent ban), exploiting latency, pricing errors or venue differences, and hedging designed to exploit the payout structure (judged on "economic substance").
6. Vest has broad discretion to invalidate trades or deny payouts for suspected Prohibited Use. Earned compensation is protected against retroactive rule changes (§6(r)).
7. Weekend or holiday closures, reduce-only delistings with forced closes, and TLL windows must be wired into the bot's calendar. Watch the Exchange Notices page.
