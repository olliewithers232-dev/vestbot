# dr1bex: trading rules and trade log (for vestbot backtesting)

> **For the cloud session:** save this file as `brain/dr1bex.md` in vestbot, then commit it.
> Collected 17 Dec 2026, read-only, from Instagram (all 16 trading reels, including captions, replies and on-chart markup), the trader's YouTube channel @absorbedtrading (lessons and shorts), TikTok, Threads, absorbedtrading.com, Gumroad, the public Telegram preview and the free channels of the ABSORBED Discord (recaps, daily plans, guides 2 and 3, the trader's own replies). Discord links need a member login.
> The 6 personal Instagram posts were skipped. This is source material, not evidence of an edge.

**Tags:** `[stated]` = said, written or drawn by the trader. `[inferred]` = read off charts or worked out from the trades by the person compiling this.

**Read first: four things that decide the backtest**

1. There is **one setup**, not several: *a level marked beforehand + heavy aggressive orders into it + price does not move*. The trader calls it the same trade every time.
2. The trigger is **order flow on 30-second bars** (contracts bought/sold aggressively). **1-minute OHLCV cannot reproduce it.** You need trades tagged by aggressor side. Any OHLCV version is a proxy that the trader never taught.
3. HVN, LVN and absorption come from paid, closed indicators. The trader declines to give the formulas. Section 5 lists what is missing.
4. **The trader says the naive backtest fails.** Asked about one in Discord, they replied that taking every absorption at every HVN will lose, because most of those are not trades; level quality is the bigger filter, and ranges suit the setup better than trend days. `[stated]` ([#chart-talk, 16 Dec](https://discord.com/channels/1579013211166875788/1579014486420099072)) The grading method is in the paid course. So a losing naive test would not contradict them, and a winning one needs extra scrutiny.

**Closest thing to a mechanical version, all `[stated]`:** price runs into a marked level → 100+ contracts hit it on a 30-second bar → that bar closes back away from the level → enter on the next bar → stop behind the level → exit at the next level.

---

## 1. Market and style

- **Market:** NQ futures only; results quoted for 1 NQ mini ($20/point). Says ES works the same way but slower, and does not trade it. No BTC/ETH material found. `[stated]` ([reel replies](https://www.instagram.com/dr1bex/reel/DgvOnuigBY6/))
- **Timeframes:** 5-minute for levels, 30-second for entries. `[stated]` ([reel replies](https://www.instagram.com/dr1bex/reel/Dg57bJDhVuj/), [lesson F.4](https://www.youtube.com/watch?v=De5alUvmO8E))
- **Session:** New York open. Intraday scalps to short swings, held from about 1 minute to 1 h 40 min. `[stated]` + `[inferred]`
- **Tools:** ATAS with three custom indicators (absorption, HVN, imbalance), plus options levels. Sells a course and indicators and trades prop-firm accounts, so there is a commercial interest in the results shown.

---

## 2. Setup rules

### Setup A (the only setup): absorption at a pre-marked level

**Session window and time zone**
- Trade 09:30 to 11:00 New York time. No new trades after 11:00. `[stated]` ([F.9](https://www.youtube.com/watch?v=mHz0-89VR70))
- ⚠️ The trader breaks this rule: 12 of the 63 logged trades were entered at or after 11:00, some as late as 14:03. `[inferred]` (section 3)

**Reference levels, marked before price arrives**
- High volume node (HVN): a price where many contracts traded; built from a volume profile. One reply says it is intraday, from that session's volume. `[stated]` ([reel replies](https://www.instagram.com/dr1bex/reel/Dg373p2usJ3/)) On Dec 7 one HVN is described as the most traded price of the first 10 minutes. `[stated]` ([Threads](https://www.threads.com/@dr1bex/post/Dgp7Mp3EnW6))
- Low volume node (LVN): thin price area, drawn on the 5-minute chart. `[stated]` ([reel](https://www.instagram.com/dr1bex/reel/Dg-2n2wxNBh/))
- Imbalance zone: prices where one side was much stronger. Chart labels read `5x`, `6x`, `7x`, `10x`. `[stated]` ([Dec 4 recap](https://www.youtube.com/shorts/2aPLvApbs6c))
- Options strikes converted to NQ prices: big QQQ strikes (635, 640, 645, 650, 655) and NDX strikes (26000, 26500, 27000), put wall, call wall, max pain, gamma flip. Zone = 10 points either side of a big strike. `[stated]` ([site](https://absorbedtrading.com/))
- Dark pool level. `[stated]` ([Dec 8 video](https://www.youtube.com/watch?v=gGkIHKcnl2c))
- Previous day: low, value area high (VAH), value area low (VAL), point of control (POC). `[stated]` (Dec 4, 8 and 9 recaps)
- London low/high (London = 03:00 to 09:30 ET) and Asia low/high. `[stated]` ([F.2](https://www.youtube.com/watch?v=dpSyr7YcgKM))
- High or low of the morning/day. `[stated]` ([reel](https://www.instagram.com/dr1bex/reel/DhBiYbXTyFH/))
- The levels are fixed at 09:00 ET for the day. Options zones are the strike ±10 points; also drawn are yesterday's VAH/POC/VAL and a five-day composite POC and VAL. `[stated]` ([#daily-plan](https://discord.com/channels/1579013211166875788/1579014481269231718))
- Stacked levels (two or more at the same price) are preferred, and required on negative-gamma days. `[stated]` (day plan for 11 Dec, [site](https://absorbedtrading.com/))

**Pre-condition**
- Price must travel to the level; do not chase at the open. `[stated]` ([F.9](https://www.youtube.com/watch?v=mHz0-89VR70))
- Practice card checklist, in this order: trend, level, absorption. `[stated]` ([#trade-or-skip](https://discord.com/channels/1579013211166875788/1579374799011053642))
- No level = no trade, however big the print. Example: 895 sold with no level below and price fell 48 more points; 819 sold into an HVN was the low. `[stated]` ([reel](https://www.instagram.com/dr1bex/reel/Dg373p2usJ3/))

**Trigger**
- Long: heavy aggressive **selling** into a level below price, and price stops falling. Short: heavy aggressive **buying** into a level above price, and price stops rising. `[stated]` ([reel](https://www.instagram.com/dr1bex/reel/DhBiYbXTyFH/))
- Size threshold: the chart header in the Dec 4 recap reads `NQ · 30s` / `Heavy: NY | min 100`, so a minimum of **100 contracts** in the NY session. `[stated, on chart]` ([recap](https://www.youtube.com/shorts/2aPLvApbs6c))
- ⚠️ An [84-contract](https://www.instagram.com/dr1bex/reel/DhAnB2jtxfT/) print is traded and a [95-contract](https://www.youtube.com/shorts/p1Ni_ZuZD8g) one is shown as an example, so 100 is not fixed across charts. `[stated]`
- Descriptions usually mention a fast run into the level first, about 35 to 100+ points. `[stated]` as description; no minimum is given.
- The number is not one big order; it is total heavy volume that price did not follow. `[stated]` ([reel replies](https://www.instagram.com/dr1bex/reel/Dg57bJDhVuj/))
- What does **not** count: 400 contracts sold and price drops 10 points means sellers won. Compare how much traded with how far price moved. `[stated]` ([guide 2](https://discord.com/channels/1579013211166875788/1579365188518551552)) This is the only number given for "price doesn't move".
- The indicator header still reads `Absorption: NY | min 100` on the Dec 15 and 16 charts. `[stated, on chart]` ([#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931))
- Bigger is not better: an 824 print failed, a 243 print at the same level worked. `[stated]` (same reel)

**Entry**
- Sequence shown on chart: level → absorption → confirmation → entry. `[stated]` ([3-trade short](https://www.youtube.com/shorts/oXgP9Q_o7R4))
- **Confirmation = the candle with the heavy print closes back off its extreme** (long: closes back up; short: closes back down). 13 short descriptions say this, e.g. [319 sold](https://www.youtube.com/shorts/LOj-MB28qpA), [306 sold](https://www.youtube.com/shorts/vH31cBGsHL0), [228 sold](https://www.youtube.com/shorts/4DLWN27bw7o), and [111 bought](https://www.youtube.com/shorts/kl8VMz2n9Q8) for a short. `[stated]`
- Looser wordings also appear: the bar made [no lower low](https://www.youtube.com/shorts/YC-x0lJo1Vc), or the low simply [held](https://www.youtube.com/shorts/CVofhEczmhQ). `[stated]`
- **Entry = the next candle.** Stated in four short descriptions and on the Dec 4 closing card ("absorption at HVN or an imbalance, entry next candle"). `[stated]` ([TikTok](https://www.tiktok.com/@dr1bex/video/7715550525902589223))
- Variant: wait for price to come back to the trapped orders and enter there (Dec 15 #1). `[stated]` ([#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931))
- Order type: either a limit already waiting at the level, or a market order on the first candle that reacts there. `[stated]` ([F.5](https://www.youtube.com/watch?v=okzeKSFWZ4g))
- Do not judge a candle before it closes. `[stated]` ([F.4](https://www.youtube.com/watch?v=De5alUvmO8E))
- Count a limit as filled only if price trades at least one tick through it. `[stated]` (F.5)
- In the logged trades the fill is on the print candle or within about 1 to 2 candles, back on the trade side of the print. `[inferred]`

**Stop**
- Beyond the **level**, not beyond the signal candle. `[stated]` ([reel](https://www.instagram.com/dr1bex/reel/DhBMCjQMf8k/))
- Also described as: over the high / under the POC / under the node. `[stated]` ([Dec 8 video](https://www.youtube.com/watch?v=gGkIHKcnl2c))
- Behind the level, not on it. `[stated]` ([Dec 7 recap](https://www.threads.com/@dr1bex/post/Dgp7Mp3EnW6))
- ⚠️ Not always behind the level: on Dec 16 #3 the stop was under the signal candle, and on Dec 16 #10 only 5 points away. `[stated]` ([#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931))
- No fixed buffer is given. Measured distances are in section 3. `[inferred]`
- Real resting order from the moment of fill; never moved further away. `[stated]` ([F.7](https://www.youtube.com/watch?v=0j5aSipD0F4))

**Target**
- One full exit at the next significant level: next options strike, next HVN, prior-day POC, or high/low of the move. `[stated]` (Dec 8, 9 and 10 recaps)
- Placed slightly before the level, not on it. `[inferred]` (e.g. target 26929.00 for a level at 26930)
- Trade against the current move = close target (Dec 14 #6, Dec 16 #6). `[stated]` ([#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931))
- Options flow against the trade = nearer target. Dec 4 #4 was cut to a scalp for this reason. `[stated]` ([Dec 4 recap](https://www.youtube.com/shorts/2aPLvApbs6c)) No threshold is given.
- The exit level is often the next entry in the opposite direction, if absorption shows there. `[stated]` (Dec 8 video)

**Management**
- Entry, stop and target sent together as a bracket (one cancels the other). `[stated]` (F.5)
- Once price moves in favour, the stop may move closer to entry. `[stated]` (F.5) No trigger distance is given.
- Seen in undated shorts `[inferred]`: stop raised to just above entry ([+$60 locked in](https://www.youtube.com/shorts/LOj-MB28qpA), [+$95](https://www.youtube.com/shorts/oXgP9Q_o7R4)); stop tightened from −$400 to about −$310 ([short](https://www.youtube.com/shorts/Pq-viWbVyj8)); target pulled in from 30754.50 to 30762.50 after a new node formed there ([short](https://www.youtube.com/shorts/Ja2MqA8R2fo)).
- How to tell a working trade from a failing one, from two near-identical shorts on Dec 16: in the loser (#4) the lows began rising a minute after entry; in the winner (#7) every candle made a lower high. `[stated]` ([#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931)) Described afterwards, not given as an exit rule.
- No partial exits seen in any trade. `[inferred]`
- If heavy orders keep coming in against the position, get out. `[stated]` ([reel](https://www.instagram.com/dr1bex/reel/DhBEnLQTftA/)) Not followed in the example given, which took the full stop.

**News filter**
- Read the calendar first. Before a big US number: flat, with no working orders, 2 minutes early (09:58 for a 10:00 release). `[stated]` ([F.9](https://www.youtube.com/watch?v=mHz0-89VR70))
- No entry until the 5-minute bar containing the release has closed (10:05 for a 10:00 release). `[stated]` (F.9)
- 08:30 releases are before the session: watch only. `[stated]` (F.9)
- ⚠️ The trader took two trades inside this blackout on Dec 4 (+81.25 and −20.25 points) and says the course rule is stricter than their own practice. `[stated]` (F.9)

**Bias and context**
- Negative gamma day: moves run further, so targets can be further away, and only stacked levels with clear absorption are taken. `[stated]` ([Dec 8 video](https://www.youtube.com/watch?v=gGkIHKcnl2c), [site](https://absorbedtrading.com/))
- **Prior-day value area sets the side:** price inside it = no side, trade both ways from level to level. A **5-minute close** outside that holds gives a side; on Dec 16 price closed above twice and fell back in, so still no side. `[stated]` ([#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931), Dec 14 to 16)
- Example: on Dec 9 a close above Tuesday's VAH (26,742) meant longs. `[stated]` ([recap](https://www.youtube.com/shorts/y_Q_VAqkyYA)) ⚠️ Four shorts were still taken that day.
- Ranges suit the setup; on trend days absorption often gets run over. `[stated]` ([#chart-talk](https://discord.com/channels/1579013211166875788/1579014486420099072)) No way of telling the two apart in advance is given.
- Range gauge: with VIX near 24, a usual New York session is about 430 points. `[stated]` ([#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931))
- Dec 10 lesson: once the day's high has held twice, longs are against the day. `[stated]` ([recap](https://www.youtube.com/shorts/AfyyZ2UGxCI))
- No weekday rule found.

**Sizing and daily limits**
- Contracts = R ÷ ((stop in ticks + 2 ticks slippage) × tick value), rounded down. NQ $5/tick, MNQ $0.50/tick. `[stated]` ([F.7](https://www.youtube.com/watch?v=0j5aSipD0F4))
- Daily loss limit 3R: stop when the next loss could reach it. `[stated]` (F.7)

### Where the setup appears (same rules, different context)

| Context | What differs | Examples | Tag |
|---|---|---|---|
| Fade at a fresh level or day extreme | First or second test of a strike/HVN at the high or low | Dec 8 #1, Dec 10 #5, Dec 14 #3 | [stated] |
| Retest of a lost level | Price breaks a node, returns from the other side, cannot reclaim it | Dec 8 #2, Dec 9 #4, Dec 9 #7 | [stated] |
| First pullback in a trend | Price breaks up through levels, pulls back to one | Dec 10 #2, Dec 8 #6 | [stated] |
| Sweep of a session level | Price trades through previous-day low or VAL, absorption there, reverses | Dec 4 #1, Dec 4 #6 | [stated] |

---

## 3. Trade recaps

**Time zones:** all times below are **New York (ET)**. Some reels have a chart axis in UK time (ET + 5 h); these are already converted.
**Year:** 2026. Payout certificates are dated 2026, and 11 Dec 2026 is a Friday, matching the reel.
**Time precision:** the entry minute is the trader's own, from the Discord recaps (Dec 4: to the second, from the video). Bars are 30 seconds, so allow one minute.
**Prices:** read from on-chart order labels. `exit` is the actual exit; `target` is the resting target. `print` is contracts absorbed.
**Contract:** Dec 14 prices are the **December** contract; Dec 15 and 16 are **March**, about 270 points higher. `[stated]` ([#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931)) Dec 4 to 11 are taken to be December. `[inferred]` Comparing against the wrong contract, or a back-adjusted series, will make every trade look wrong.

Sources by date (all days except Dec 4 are also in [#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931), which is the source for times):
- Dec 4: https://www.youtube.com/shorts/2aPLvApbs6c
- Dec 7: https://www.threads.com/@dr1bex/post/Dgp7Mp3EnW6 and https://www.threads.com/@dr1bex/post/DgqCmIKjE9f
- Dec 8: https://www.instagram.com/dr1bex/reel/DgvOnuigBY6/ and https://www.youtube.com/watch?v=gGkIHKcnl2c (#1 also https://www.instagram.com/dr1bex/reel/Dg-nPT1Ne8p/)
- Dec 9: https://www.youtube.com/shorts/y_Q_VAqkyYA and https://www.youtube.com/shorts/CC2AjFk1rD8 (#1 also https://www.instagram.com/dr1bex/reel/Dg-2n2wxNBh/ and https://www.instagram.com/dr1bex/reel/Dg_FA7th2ZS/)
- Dec 10: https://www.youtube.com/shorts/tqku2EtfRZo, https://www.youtube.com/shorts/AfyyZ2UGxCI, times from https://absorbedtrading.com/ (#1 also https://www.instagram.com/dr1bex/reel/Dg_T3hiPW3-/, #5 also https://www.instagram.com/dr1bex/reel/Dg_ivwdhoMG/)
- Dec 11: https://www.instagram.com/dr1bex/reel/Dg57bJDhVuj/ (#5 also https://www.instagram.com/dr1bex/reel/DhBiYbXTyFH/)
- Dec 14: https://www.youtube.com/shorts/pzBRKGQGsdc (#1 also https://www.instagram.com/dr1bex/reel/DhBT5TRBSiW/, #3 also https://www.instagram.com/dr1bex/reel/DhA1t2FABeY/)
- Dec 15 and 16: [#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931) only, text plus chart images
- Stops on Dec 9 to 11 also in https://www.instagram.com/dr1bex/reel/DhBEnLQTftA/

```csv
date,n,contract,time_et,side,entry,stop,target,exit,points,print,level
2026-12-04,1,DEC,09:50:30,long,27024.25,26986.00,27185.75,27185.75,161.50,583,previous-day low sweep + 5x imbalance
2026-12-04,2,DEC,09:59:00,short,27136.75,27161.75,27055.50,27055.50,81.25,152,HVN 27153 under expected-move high
2026-12-04,3,DEC,10:00:30,long,27058.75,27038.50,27099.25,27038.50,-20.25,270,dark pool 27046 + 7x imbalance
2026-12-04,4,DEC,10:05:30,long,26962.75,26937.75,27012.75,27012.75,50.00,154,London low 26953 + 5x imbalance
2026-12-04,5,DEC,10:08:00,short,26967.50,26987.50,26914.75,26914.75,52.75,140,previous-day low rejected + 5x sell imbalance
2026-12-04,6,DEC,10:16:00,long,26934.50,26923.00,26992.00,26992.00,57.50,416,VAL sweep + HVN
2026-12-04,7,DEC,10:19:00,short,27015.25,27029.25,26945.25,26945.25,70.00,265/274/164,POC + previous-day low + HVN
2026-12-07,1,DEC,09:36,short,26519.00,26544.50,26442.50,26442.50,76.50,149,QQQ 645 + NDX 26500 zone (26529) from below
2026-12-07,2,DEC,09:42,long,26559.50,26514.50,26627.25,26627.25,67.75,581,QQQ 645 + NDX 26500 zone from above
2026-12-07,3,DEC,09:46,short,26609.75,26634.50,26494.75,26494.75,115.00,317,two HVNs + stacked 5x sell imbalance
2026-12-07,4,DEC,09:53,long,26524.25,26499.25,26639.25,26639.25,115.00,107,HVN (most traded price of first 10 min)
2026-12-07,5,DEC,11:00,long,26484.25,26461.00,26531.00,26531.00,46.75,161,QQQ 644 GEX level
2026-12-08,1,DEC,09:51,short,26807.75,26822.75,26657.75,26657.75,150.00,199,HVN at high of morning
2026-12-08,2,DEC,10:01,short,26652.25,26672.25,26532.25,26532.25,120.00,331/312,lost HVN 26662 retested from below
2026-12-08,3,DEC,10:43,long,26504.00,26489.00,26596.75,26596.75,92.75,302/259,two HVNs + Monday POC
2026-12-08,4,DEC,11:05,long,26498.75,26478.75,26558.75,26558.75,60.00,168,HVN 26481-26484 after POC broke
2026-12-08,5,DEC,11:42,short,26556.25,26571.25,26518.75,26518.75,37.50,312,HVN + Monday VAH
2026-12-08,6,DEC,11:50,long,26553.00,26542.75,26618.00,26618.00,65.00,189,two HVNs reclaimed
2026-12-09,1,DEC,09:48,long,26763.75,26738.75,26949.25,26949.25,185.50,137,LVN 26766-26775 + buy imbalance
2026-12-09,2,DEC,10:30,long,26797.50,26757.50,26877.50,26877.50,80.00,352,HVN
2026-12-09,3,DEC,10:46,short,26877.50,26895.00,26821.00,26895.00,-17.50,146,HVN
2026-12-09,4,DEC,11:35,short,26854.50,26869.50,26783.75,26783.75,70.75,141,HVN retested from below
2026-12-09,5,DEC,12:02,short,26757.50,26772.50,26727.50,26727.50,30.00,129,LVN 26766-26775 from below
2026-12-09,6,DEC,12:19,long,26738.75,26713.75,26826.25,26802.25,63.50,140,Tuesday VAH + dark pool 26740
2026-12-09,7,DEC,14:03,short,26771.75,26786.75,26682.75,26682.75,89.00,214,LVN 26766-26775 after Fed release
2026-12-10,1,DEC,09:35,long,26764.00,26749.00,26929.00,26929.00,165.00,158/241,QQQ 651 (26766) + HVN
2026-12-10,2,DEC,09:40,long,26922.75,26881.50,27026.50,27026.50,103.75,124/567/614,QQQ 654 (26889) first pullback
2026-12-10,3,DEC,09:43,short,27009.25,27044.00,26852.25,26852.25,157.00,166/213/173/135,NDX 27000 (27026)
2026-12-10,4,DEC,09:52,short,26973.00,26993.50,26920.00,26920.00,53.00,391/147,HVN
2026-12-10,5,DEC,09:56,short,27017.25,27042.25,26919.75,26919.75,97.50,157,NDX 27000 (27026) second test
2026-12-10,6,DEC,10:02,long,26816.25,26789.75,26922.25,26789.75,-26.50,501,about 26800; no options level there
2026-12-10,7,DEC,10:05,long,26753.00,26702.75,26920.50,26702.75,-50.25,113/179,above put wall + max pain 26725
2026-12-11,1,DEC,09:30,long,26041.25,26016.25,26131.25,26131.25,90.00,481,NDX 26000 (26018)
2026-12-11,2,DEC,09:34,short,26145.75,26162.25,25994.00,25994.00,151.75,152/163,round trip of the open move; no level named
2026-12-11,3,DEC,09:38,long,25986.25,25961.00,26099.25,26099.25,113.00,412,low of morning 25974
2026-12-11,4,DEC,09:51,short,26107.00,26132.25,26017.00,26132.25,-25.25,824,QQQ 635
2026-12-11,5,DEC,10:00,long,25982.25,25957.25,26102.75,26102.75,120.50,150/511,low of morning
2026-12-11,6,DEC,10:04,short,26094.25,26111.00,26049.00,26049.00,45.25,243,QQQ 635
2026-12-11,7,DEC,10:07,long,26056.50,26041.50,26117.00,26117.00,60.50,294,not named
2026-12-11,8,DEC,10:14,short,26140.75,26175.75,26027.75,26027.75,113.00,217,HVN
2026-12-11,9,DEC,10:20,long,26047.00,26002.00,26297.00,26297.00,250.00,152,NDX 26000
2026-12-11,10,DEC,10:58,long,26278.25,26258.25,26505.00,26505.00,226.75,133,pullback after QQQ 640 tag
2026-12-14,1,DEC,09:30,long,26357.50,26332.75,26509.75,26509.75,152.25,232,HVN 26340
2026-12-14,2,DEC,09:35,short,26521.00,26546.00,26409.25,26546.00,-25.00,142,QQQ 645 + NDX 26500
2026-12-14,3,DEC,09:49,short,26703.75,26729.00,26521.50,26521.50,182.25,159/133,QQQ 650 (26713) at high of day
2026-12-14,4,DEC,11:17,short,26537.50,26562.50,26475.75,26562.50,-25.00,100/201,HVN 26540 + max pain 26548 under London high 26560
2026-12-14,5,DEC,11:47,short,26321.00,26336.25,26291.25,26291.25,29.75,143,Friday POC 26325 from below
2026-12-14,6,DEC,12:18,long,26145.50,26120.25,26179.75,26179.75,34.25,164,Friday VAL 26140
2026-12-14,7,DEC,12:20,short,26181.00,26196.00,26103.00,26103.00,78.00,139,stacked sell imbalance 26186
2026-12-15,1,MAR,09:30,short,26507.00,26557.00,26296.50,26296.50,210.50,917,NDX 26200 (26490)
2026-12-15,2,MAR,10:00,long,26300.25,26275.25,26362.75,26362.75,62.50,670,NDX 26000 (26288)
2026-12-16,1,MAR,09:30,short,26403.25,26418.75,26332.75,26332.75,70.50,137,HVN 26405
2026-12-16,2,MAR,09:31,long,26335.50,26310.00,26396.25,26396.25,60.75,429,exit area of #1; no level named
2026-12-16,3,MAR,10:03,long,26238.00,26212.50,26299.00,26299.00,61.00,199,dark pool 26230
2026-12-16,4,MAR,10:06,short,26337.25,26377.25,26273.25,26377.25,-40.00,322,QQQ 635 (26360)
2026-12-16,5,MAR,10:19,short,26388.50,26408.50,26358.50,26358.50,30.00,128,HVN 26400 under London high
2026-12-16,6,MAR,10:25,long,26335.00,26315.00,26355.00,26355.00,20.00,245,stacked buy imbalance 26305
2026-12-16,7,MAR,10:28,short,26343.00,26358.00,26292.75,26292.75,50.25,127,QQQ 635 (26360)
2026-12-16,8,MAR,10:31,long,26292.75,26275.75,26318.25,26318.25,25.50,178/102,NDX 26000 (26283)
2026-12-16,9,MAR,10:35,long,26247.75,26232.75,26277.75,26277.75,30.00,311,HVN 26240
2026-12-16,10,MAR,10:38,long,26253.00,26248.00,26268.00,26268.00,15.00,137,HVN 26240
2026-12-16,11,MAR,10:43,long,26216.50,26191.50,26281.25,26281.25,64.75,163/329,HVN at London low 26210
2026-12-16,12,MAR,10:57,short,26276.25,26286.25,26155.50,26155.50,120.75,179,NDX 26000 (26283) from below
```

Row notes:
- Dec 7 #5: the chart low was 26461.25, one tick above the stop. A good test of data alignment.
- Dec 9 #6: two versions of the recap show different targets (26826.25 and 26802.25). Closed by hand one minute before the 14:00 Fed release.
- Dec 8 #1: the Instagram reel says 09:50, the Discord recap 09:51.
- Dec 16 stops were matched from price tags on the chart axis. #1 and #5 were measured off the image instead (about ±1 point). Target of #4 is the one unclaimed target tag and fits the text.

**Computed from the CSV** `[inferred]`: 63 trades, 55 winners, 33 long / 30 short. Stop distance 5 to 50.25 points, median 24.75. Planned reward:risk 1.0 to 12.1, median 3.5. 12 trades entered at or after 11:00 ET. Points × $20 match the trader's claimed total on all nine days, and so does total R. That shows the log was copied correctly and is self-consistent. **It does not show the trades happened.**

### Levels the trader marked (use these to check your own level maths)

**Full plan for Mon 7 Dec**, NQ at 26,630 at 09:05 ET, December contract. Negative gamma, expected move 538 points, VIX 21.7. `[stated]` ([#daily-plan](https://discord.com/channels/1579013211166875788/1579014481269231718))

```csv
level,price
call wall,27966
dark pool,27393
max pain,27349
Asia high,27120
dark pool,27090
previous VAH,27084
London high,26952
previous POC,26946
previous VAL,26904
previous day low,26819
dark pool,26765
put wall,26732
Asia low,26622
London low,26581
```

**Other days** `[stated]` (daily plans, recaps, [site](https://absorbedtrading.com/))

| Date | NQ before the open | Session and value levels | Options and dark pool levels |
|---|---|---|---|
| Dec 8 | 26,604 at 08:35, about 114 above Monday's close | London low 26,585 | QQQ 645 + NDX 26500 at 26,529; QQQ 650 at 26,731; dark pool 26,755 |
| Dec 9 | 26,608 at 09:07, about 108 below Tuesday's close | London high 26,657; Tuesday VAH 26,742, POC 26,728; LVN 26,766 to 26,775 | QQQ 650 + NDX 26700 at 26,728; dark pool 26,740 |
| Dec 10 | not posted | none given | QQQ 651 at 26,766; QQQ 654 at 26,889; QQQ 655 at 26,930; NDX 27000 at 27,026; put wall + max pain 26,725 |
| Dec 11 | 26,070 at 08:35 | Asia high 26,012; London high 26,199, low 25,638; previous day low 25,882; previous VAH 26,570 | NDX 26000 at 26,018; QQQ 635 at 26,100; QQQ 640 at 26,305; max pain 26,921; put wall 25,482 |
| Dec 14 | 26,349 at 08:35 | Asia low 26,329; London high 26,560; Friday POC 26,325, VAL 26,140 | QQQ 650 at 26,713; QQQ 645 + NDX 26500 at 26,512; QQQ 640 at 26,302; QQQ 635 at 26,096; max pain 26,548 |
| Dec 15 (March) | 26,475 at 08:35, about 236 above Monday's close | Asia high 26,524 | NDX 26200 at 26,490; NDX 26000 at 26,288 |
| Dec 16 (March) | 26,353 at 08:35, about 348 above Tuesday's close | Asia high 26,363; London low 26,210; Tuesday value 26,190 to 26,372 | QQQ 635 at 26,360; NDX 26000 at 26,283; dark pool 26,261 and 26,230 |

**Dated single trades (not part of a full-day log)**

| Date | Time ET | Side | Entry | Stop | Target = exit | Points | Print, level | Source |
|---|---|---|---|---|---|---|---|---|
| Sep 1 | 09:36 (exact) | short | 29118.75 | 29142.25 | 29065.75 | +53.00 | 730 bought, HVN | [reel](https://www.instagram.com/dr1bex/reel/DhBbQkRBwvs/) |
| Sep 23 | 10:15 (exact) | short | 30733.50 | 30744.75 | 30700.50 | +33.00 | 218 bought, under HVN | [reel](https://www.instagram.com/dr1bex/reel/DhBMCjQMf8k/) |

The Sep 23 chart looks like 10-second candles, and the Sep 1 bar timer shows more than 30 seconds left, so neither is the usual 30-second chart. `[inferred]`

**Undated trades (cannot be checked until a date is found)**

| Side | Entry | Stop | Target | Result shown | Print, level | Source |
|---|---|---|---|---|---|---|
| short | 29112.50 | 29125.25 | 29075.75 | +36.75 | 160, HVN | [reel](https://www.instagram.com/dr1bex/reel/DhBpza4tjqZ/) |
| long | 29591.00 | 29571.00 | 29643.00 | +52.00 | 84, HVN, about 09:45 ET | [reel](https://www.instagram.com/dr1bex/reel/DhAnB2jtxfT/) |
| long | 29199.00 | 29176.00 | 29238.25 (first shown as 29245.75) | +39.25 | 819, HVN | [reel](https://www.instagram.com/dr1bex/reel/Dg373p2usJ3/) |
| short | 29843.50 | 29871.75 | 29788.25 | +55.25 | 180, 5x imbalance | [short](https://www.youtube.com/shorts/j34U4nYRlA8) |
| short | 30786.00 | 30801.50 | 30762.50 (first 30754.50) | +23.50 | 299, HVN | [short](https://www.youtube.com/shorts/Ja2MqA8R2fo) |
| long | 29624.50 | 29611.50 | 29649.50 | +25.00 | 141, HVN | [short](https://www.youtube.com/shorts/EDXx28BKNRI) |

**Skipped signals:** on Dec 11 the trader counts 62 absorption prints in 90 minutes and took 10. `[stated]` ([reel](https://www.instagram.com/dr1bex/reel/DhBiYbXTyFH/)) A backtest that takes every print is testing something else.

---

## 4. Claims (all unverified)

| Claim | Source |
|---|---|
| Dec 4: 6 of 7 hit target, +452.75 points, $9,055, 21.1R | [short](https://www.youtube.com/shorts/2aPLvApbs6c) |
| Dec 7: 5 of 5, +421 points, 15.75R. Telegram the same night says 4 of 4 and +14.1R; the first four trades work out at 13.75R | [Threads](https://www.threads.com/@dr1bex/post/Dgp7Mp3EnW6), [Telegram](https://t.me/s/dr1bex) |
| Dec 8: 6 of 6, +525.25 points, $10,505, 34R | [video](https://www.youtube.com/watch?v=gGkIHKcnl2c) |
| Dec 9: 6 of 7, +$10,025, 23.6R | [short](https://www.youtube.com/shorts/y_Q_VAqkyYA) |
| Dec 10: 5 of 7, +$9,990 | [short](https://www.youtube.com/shorts/AfyyZ2UGxCI) |
| Dec 11: 9 of 10, +1,145.5 points, +$22,910 | [reel](https://www.instagram.com/dr1bex/reel/Dg57bJDhVuj/) |
| Dec 14: 5 of 7, +$8,530 | [short](https://www.youtube.com/shorts/pzBRKGQGsdc) |
| Dec 15: 2 of 2, +273 points, $5,460, 6.7R | [#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931) |
| Dec 16: 11 of 12, +508.5 points, $10,170, 35.3R | [#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931) |
| $27k+ in prop payouts (Instagram bio); Telegram bio says $21k+ | [profile](https://www.instagram.com/dr1bex/), [Telegram](https://t.me/s/dr1bex) |
| Certificates shown: $3,285.40 (My Funded Futures), $2,700 (Lucid), $2,000 (Tradeify). The site says fees are not deducted | [site](https://absorbedtrading.com/) |

Reasons for caution:
- The reels say the charts were **redrawn after the session, with entries and exits added afterwards**. No broker statement or live order record was seen.
- All results are for 1 NQ before fees and slippage.
- The days shown are the trader's own selection. No full-day recap from before Dec 4 turned up in the material read.
- **In the trader's favour:** Discord timestamps show results posted the same day, sometimes within minutes. On Dec 7 "4/4" went up at 10:29 ET, and a written recap with entry prices was first posted at 10:47 ET (edited an hour later). On Dec 10 "5 wins, 2 losses" went up at 10:11 ET, four minutes after the last stop. ([#recaps](https://discord.com/channels/1579013211166875788/1579518883109539931))
- **But** no post was found that gives an entry *before* its outcome was known, so this does not prove the fills.
- The trader says of Dec 16 that three trades came within 2 points of the stop, and of Dec 15 that #1 would have lost with a 25-point stop. Results are sensitive to a few ticks.
- Payouts of this size are far below the roughly $95,000 the nine logged days would add up to on one NQ. Account rules may explain some of that gap, but it is not explained.

---

## 5. What is ambiguous

Ordered by how much each would change a backtest.

1. **"Price doesn't move" is only partly defined.** "The candle closes back off its extreme" is usable, but how far back, and how far past the level price may go first, are not given. The only anchor is guide 2: 400 sold with a 10-point drop is too much movement.
2. **How absorption is counted.** Minimum 100 is shown, but not the price range or time over which contracts are added up, or whether it scales with volume. The counts grow while a bar is open, so using the final count early would be look-ahead.
3. **HVN and LVN construction.** Bin size, lookback, node threshold and zone width are all withheld. Replies say HVNs come from the 5-minute chart and from that session's volume, yet some are on the chart right at the open.
4. **Level selection, probably the biggest gap.** Dozens of levels are on the chart and 10 of 62 prints were traded. The trader calls level strength the main filter and keeps the scoring in the paid course (modules 4 and 5). Stacking (two or more levels at one price) is the only usable stand-in.
5. **Confirmation is applied loosely.** "Closed back", "no lower low" and "held" are different tests. Run them separately.
6. **Stop buffer.** "Beyond the level" with no distance. Logged stops run from 5 to about 50 points.
7. **Which target.** Sometimes the next level, sometimes one several levels away, with no rule for choosing.
8. **Options levels need outside data** (QQQ/NDX open interest, gamma, dark pool) and a QQQ-to-NQ conversion. The charts imply about 41.1 × QQQ, and NDX strike + about 12 to 29 points, on the December contract up to Dec 14; on March about 41.5 × QQQ and NDX strike + about 285. `[inferred]` Recalculate daily.
9. **Taught rules and actual trades differ** on the 11:00 cut-off and the news blackout. Test both versions.
10. **Break-even/trailing.** Used in some undated shorts, no trigger given. The nine December days look like fixed stop and target, apart from Dec 9 #6.
11. **Imbalance zones.** `5x` is probably the bid/ask ratio, and the second number is unexplained.
12. **Range or trend day.** Said to matter, with no test for it.
13. **Transfer to BTC/ETH/ES.** Nothing supports it. 100 contracts is an NQ New York-session number and has no meaning on another market.

**Not read:** the paid course and member-only trade log (these hold the level scoring, confirmation and stop rules); Discord guides 1, 4 and 5 and the course PDFs (beginner, prop-firm and sizing topics already covered by the videos); older TikTok clips. The /try page shows a losing trade from 5 Oct 2026 at approximate prices only, so it is left out. Voice-over was not transcribed for Instagram reels. The @dr1bex YouTube channel has one old gaming video; the real one is [@absorbedtrading](https://www.youtube.com/@absorbedtrading).

**What to do with this:** see `brain/dr1bex_plan.md`. The same trades, levels and prints are in `brain/dr1bex_trades.csv`, `dr1bex_levels.csv` and `dr1bex_prints.csv`.
