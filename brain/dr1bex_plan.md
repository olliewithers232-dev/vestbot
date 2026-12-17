# dr1bex plan: what to do with this research

Written 17 Dec 2026 from the user's laptop, after reading the repo at commit 0e62f43. `brain/PROTOCOL.md` still applies; this plan adds to it.
Closes queue items 23 and 24 (the data has arrived) and replaces them with the steps below.

## Where things stand

**Question to answer:** is there a mechanical rule in this trader's method that beats random entries after costs, and where could it be traded?

**Already done on the laptop, do not redo from scratch:**

| Check | Result |
|---|---|
| 63 trades collected, 4 to 16 Dec 2026 | points and R match the trader's claimed totals on all 9 days |
| Entry price traded in the stated minute (Dukascopy NDX 1m, basis removed) | **63 of 63** (the same prices at shifted times: 14%) |
| Claimed targets reached before the stop | 44 of 54 exact, **50 of 54** allowing 5 points for the CFD proxy |
| Claimed stops really hit | **8 of 8** exact; 7 of 8 if price must go 5 points past (on 14 Dec #4 it went only about 4.5 past) |
| Random entries with the same stops and targets | win about 22% to 27% (he claims 87%) |
| His session levels | Asia = 18:00 to 03:00 ET, London = 03:00 to 09:30 ET; the 9 highs/lows tested match within about 7 points |

**What that means.** The log fits real prices. It does **not** prove the trades were taken: a log written with hindsight would pass the same test, and no post was found that gives an entry before its outcome. Treat the 63 trades as *labelled examples of what he looks for*, never as evidence of an edge.

**Three warnings**
1. He says himself that taking every absorption at every HVN loses. Level grading is the filter, and it is in his paid course. Our rule will be ours, not his.
2. Nine days, hand-picked by the trader. Nothing may be tuned and scored on these 63 trades.
3. Prior odds are poor: F1, F8, F10, F46 to F50 and F57 found no edge in level fades or candle conditions. What is new here is aggressor flow at the level, which those tests did not have on NQ. `flowflip.py` (F33/F34) had it on BTC/ETH and failed.

## Step 0. File it (first session, no research)

- [x] Unpack the files (see the top of the handoff), commit. (done on the laptop, commit ba3f01c)
- [x] In `brain/RESEARCH_QUEUE.md`: mark 23 and 24 done, add steps 1 to 6 below as new items. (items 26-31)
- [x] Add the finding at the bottom of this file to `brain/BRAIN.md` (next free number; F58 if unused). (F58)
- [x] (2026-12-17: matches exactly after extending NDX data to Dec 16) Run `python scripts/dr1bex_check.py`. Expected: 63 of 63 entries; 44 of 54 targets and 8 of 8 stops exact; 50 of 54 targets with the 5-point allowance. If it differs, stop and find out why.

## Step 1. Fix `trade_forensics.py` before trusting it

Run as it stands on this file, it reports 37 stops and 26 targets and says 25 entries never traded. That is the tool, not the trades:

- [x] (2026-12-17: per-trade `basis` column, else per-day dict; `--dr1bex-basis` loads scripts/dr1bex_check.py BASIS) **Basis.** It compares NQ futures with the NDX CFD directly. March-contract days are about 280 points off. Add an optional basis per trade or per day (values in `scripts/dr1bex_check.py`).
- [x] (2026-12-17: enters at the stated price minus basis, checks from the next minute, `--stop-tol`, target within 1 pt, stop wins ties, 180 min) **Entry.** `replay()` enters at the close of the entry minute. With 5 to 50 point stops, use the stated entry price minus basis, start from the next minute, and allow a stop tolerance.
- [x] (2026-12-17: context uses only bars that started before the entry minute; tested) **Look-ahead.** `context()` includes the entry minute's own bar, up to 60 seconds after the entry. Use the bar before. This matters: several trades moved 20 to 80 points in the first minute.
- [x] (2026-12-17: ET trading day; Asia 18:00-03:00, London 03:00-09:30, previous day = previous RTH, VWAP from 09:30; crypto keeps UTC) **Sessions.** It uses UTC days, Asia 00:00 to 06:00 UTC and London 07:00 to 12:00 UTC. Add the ET definitions above.
- [x] Add one offline test with a synthetic basis and a known outcome. (tests/test_trade_forensics.py: 3 tests, basis 250, target + stop, entry-bar look-ahead, ET windows)

**Done when** the tool agrees with `dr1bex_check.py`. Then read its "distinctive" output as description only.

**Step 1 result (2026-12-17):** agrees exactly: 63/63 entered; stop tol 0: 44/54 targets, 8/8 stops; stop tol 5: 50/54, 7/8 (was 37 stops / 26 targets, 25 'never traded'). Description vs 3,000 random same-ET-time entries (not evidence): longs come after a short down-push (5m move at the 15th percentile, 15m at the 17th), shorts after a short up-push (5m at the 81st); last-hour volume LOW vs normal (18th-24th percentile; Dukascopy tick volume, not CME); volatility above median (64th-70th); 30-36% of his trades came within 60 min of a sweep of the Asia high vs 14% of random entries.

## Step 2. Rebuild his levels

- [x] (2026-12-17, scripts/dr1bex_levels_check.py) Compute Asia/London high/low, previous-day high/low, and previous-day VAH/POC/VAL, and compare with `dr1bex_levels.csv`.
- [x] (12 of 13 within 4 pts; Dec 8 London low 21 off; Dec 11 PDL misfit left alone) Session highs/lows should land within about 10 points. Known misfit: previous day low on 11 Dec (posted 25,882; our data says about 25,947). Leave it unexplained rather than bending the definition.
- [x] (RTH mean |err| POC 29 / VAH 50 / VAL 42 pts vs full session 233 / 104 / 186. FROZEN 2026-12-17: previous day = RTH 09:30-16:00 ET; value area = RTH profile, 1-pt bins, bar volume spread over its range, 70%) Value area depends on volume, and Dukascopy volume is not CME volume. Try RTH and full-session profiles, report the error, pick one, freeze it.
- [x] (left out; noted in brain/strategies/dr1bex.md) Leave out options and dark pool levels unless a free historical source exists. Say so in the write-up: many of his best trades used them.

## Step 3. Cheap test on data we already have

A 1-minute proxy on NDX. **This is our approximation, not his rule.** Use `research_common` (dev 2025-01 to 2026-06) and the standard gate.

Pre-registered, 12 configs, no additions after seeing results:
- Levels: those frozen in step 2.
- Trigger: a 1-minute bar trades into a level and closes back on the side it came from. Enter at the next open.
- Window: 09:30 to 11:00 ET. No entries from 2 minutes before a 10:00 release until 10:05.
- Stop: beyond the level or bar extreme, whichever is further, plus buffer. Target: next level at least 1.5R away.
- Grid: levels within 10 points needed {1, 2} × volume vs the same time of day {any, ≥2×, ≥3×} × stop buffer {2bp, 4bp}.

**Step 3 result (2026-12-17):** 0 of 12 pass (brain/strategies/dr1bex.md, data/results_dr1bex.csv). Gross +0.05 to +0.09R but no better than random (−0.06 to +0.06R); net −0.25 to −0.54R on 6–9bp stops. Volume ≥2× almost never fires on Dukascopy tick volume (3–20 trades), ≥3× never.

**Read the result correctly.** A fail is the expected outcome and says nothing about his real method, because the trigger is missing. A pass is suspicious: check for look-ahead first (the F57 lesson).

## Step 4. Order flow: can we reproduce his absorption number?

This is the real test, and it needs NQ trades with aggressor side (Databento).

- [ ] **Ask the user before spending anything.** They need to supply the key. Start with one window: 10 Dec 2026, 09:30 to 11:41 ET, December contract. Earlier note: about $1. It overlaps the ATAS tape they already exported (`brain/nq_orderflow_session.md`).
- [ ] Targets to match, 10 Dec, all in or just before the entry bar: 158 and 241 sold (09:35), 124, 567 and 614 sold (09:40), 166, 213, 173 and 135 bought (09:43), 391 and 147 bought (09:52), 157 bought (09:56), 501 sold (10:02), 113 and 179 sold (10:05). More with prices in `dr1bex_prints.csv`.
- [ ] **New information that should unblock the old project.** It failed to match ATAS with 1,512 settings based on the size of *single* prints. He states the number is **not** single orders: it is everyone's aggressive volume in one spot that price did not follow. The chart header reads `Absorption: NY | min 100`.
- [ ] So test in this order, at most 20 formulas in total:
  1. aggressor volume per side within a 30-second bar, in the last N ticks at the bar's extreme;
  2. aggressor volume at one price or price cluster, reset when price moves X ticks away;
  3. only then the old idea of grouping by order (`ts_event`).
- [ ] His one numeric hint for "price did not follow": 400 sold with a 10-point drop does **not** count.

**Go:** one formula gets at least 80% of those sizes within 5%. **Stop cloning:** nothing gets above 50%. Then use a plain definition (per-side volume at the bar extreme, at least 100 contracts) and call it ours.

## Step 5. Which signals does he skip?

Only if step 4 gives a usable detector.

- [ ] Price up the trades for the 9 days, ask the user, then list every absorption event at every level.
- [ ] Mark the 63 he took. On 11 Dec he counted 62 prints in 90 minutes and took 10.
- [ ] Compare taken with skipped: stacked levels, distance from the day's extreme, with or against the move, inside or outside the prior value area, time of day.
- [ ] Write **one** rule from this, at most 4 conditions, and freeze it in this file with the date. His stated ideas to prefer: stacked levels; the print bar closes back off its extreme; entry on the next bar; a close target when against the move.

## Step 6. Judge the frozen rule

- [ ] Test on data **outside 4 to 16 Dec 2026**. The old project's Sep to Nov 2026 order-flow run (76 trades, +$377 on 1 MNQ, no clear edge) is the baseline to beat.
- [ ] Needs at least 300 trades, positive at 2× costs, better than random entries at the same times by more than 0.1R, and t above about 4 given our number of trials (`brain/research_backtest_failure.md`).
- [ ] Then forward: each day, save the detector's signals **before** reading his recap. That is the only clean test of whether we see what he sees.

**If it fails, write the finding and stop.** Queue item 25 (trend ensemble) has better evidence behind it and should not wait on this.

## Where it could be traded

- **Not Vest, as things stand.** Median stop is 24.75 points, about 9bp. At 1.4 to 3bp round trip, costs take 0.15 to 0.3R per trade. The protocol wants stops of 30bp or more. Many trades last 1 to 5 minutes on CME flow, which is close to the latency and venue-gap trading that is banned, and funded accounts cannot be automated.
- **IBKR/CME (MNQ), paper first**, is the natural place, as in the user's other project.
- A slower Vest version would need to work on Vest's own prices with wider stops. Treat it as a separate idea.

## Ask the user, do not assume

1. OK to buy the 10 Dec Databento window, and is the key available? (step 4)
2. Where is the code from the separate NQ project? It is not in this repo.
3. New recaps after 16 Dec: they would have to paste them in. He posts in Discord, which needs their login.

## Do not

- Buy or recommend the paid membership, or his "patched" ATAS build.
- Scrape Instagram, Discord or TikTok from the cloud.
- Tune on the 63 trades, or quote his win rate as a result of ours.
- Add a live or paper bot for this before step 6 passes.

## Paste into BRAIN.md

- **F58 (2026-12-17, dr1bex trade log, 63 NQ trades 4–16 Dec 2026; brain/dr1bex.md, scripts/dr1bex_check.py):** the log fits real prices: 63/63 entries traded in the stated minute (14% at shifted times), on Dukascopy NDX with the futures basis removed, 44/54 targets and 8/8 stops confirmed exactly (50/54 and 7/8 with a 5-point allowance). This does NOT show the trades were taken (posted after the outcome, days chosen by the trader) and is not an edge. `trade_forensics.py` gave the wrong answer (37 stops / 26 targets) because it ignored the NQ–NDX basis and entered at the minute's close. The method is one setup: 100+ contracts of aggressive volume at a pre-marked level, the 30s bar closes back, enter on the next bar. It needs CME aggressor data; the level-grading filter is not public. Next: brain/dr1bex_plan.md.
