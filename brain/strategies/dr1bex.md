# dr1bex family: steps 2–3 of brain/dr1bex_plan.md (2026-12-17)

**This is our approximation, not his rule.** His trigger, aggressor flow on 30-second CME bars, is not in this data, and his level grading is private.

## Step 2: his levels rebuilt (vestbot/strats/dr1bex.py, scripts/dr1bex_levels_check.py)

Comparison with brain/dr1bex_levels.csv, in futures terms (ours + the per-day basis from scripts/dr1bex_check.py):

| level | mean abs error, RTH | mean abs error, full session |
|---|---|---|
| Asia high / low (18:00–03:00 ET) | 2.8 / 1.3 pts | same |
| London high / low (03:00–09:30 ET) | 2.1 / 6.8 pts | same |
| previous-day low | 39.6 pts | 32.4 pts |
| previous VAH / POC / VAL | 50.1 / 28.6 / 41.8 pts | 103.7 / 232.6 / 185.5 pts |

- **Session levels:** 12 of 13 within 4 points. Dec 8 London low is 21 points off.
- **Previous-day low:** Dec 7 is exact. Dec 11 is the known misfit (posted 25,882; ours +64 to +79). Left unexplained, as the plan says.
- **Value area:**
  - Usually within about 2–25 points.
  - Dec 11 VAH is −150 points off; Dec 14 POC/VAL are +59/+112.
  - Dukascopy tick volume is not CME volume, so day-to-day errors like these are expected.

**FROZEN (2026-12-17):**
- Session levels as above (ET).
- Previous day = the previous RTH session, 09:30–16:00 ET.
- Value area = the RTH volume profile: 1-point bins, each 1m bar's tick volume spread evenly over its range, 70% around the POC.

**Left out:** options levels (walls, max pain, QQQ strikes), dark-pool levels, round numbers, HVN/LVN and the 5-day composite. There is no free historical source. Many of his best trades used these levels.

## Step 3: pre-registered 1m proxy (vestbot/research_dr1bex.py, data/results_dr1bex.csv)

**Rules:**
- Trigger: a 1m bar trades into one of the frozen levels and closes back on the side it came from. Enter at the next open, against the poke.
- Window: trigger bars 09:30–11:00 ET. No entries 09:58–10:05 ET; this blackout is applied every day, since we have no release calendar.
- Stop: beyond the further of the level and the bar extreme, plus a buffer.
- Target: the nearest level at least 1.5R away; if none, no trade. Flat by 15:59 ET.
- Data: NDX dev only (2025-01 to 2026-06, research_common).
- Grid: levels within 10 pts {1, 2} × volume vs the same minute's 20-session mean {any, ≥2×, ≥3×} × stop buffer {2bp, 4bp} = 12 configs.

| min levels | volume | buffer | n | IS avgR | OOS avgR | gross | 2× costs | vs random | median risk |
|---|---|---|---|---|---|---|---|---|---|
| 1 | any | 2bp | 2,060 | −0.47 | −0.33 | +0.09 | −0.72 | +0.02 | 7.2bp |
| 1 | any | 4bp | 1,721 | −0.37 | −0.25 | +0.06 | −0.57 | +0.00 | 9.2bp |
| 1 | ≥2× | 2bp | 20 | −0.27 | −1.39 | −0.25 | −1.09 | −0.69 | 7.8bp |
| 1 | ≥2× | 4bp | 15 | −0.72 | −1.31 | −0.55 | −1.28 | −0.42 | 9.9bp |
| 1 | ≥3× | either | 0 | | | | | | |
| 2 | any | 2bp | 533 | −0.54 | −0.27 | +0.07 | −0.78 | +0.06 | 6.4bp |
| 2 | any | 4bp | 420 | −0.37 | −0.29 | +0.05 | −0.60 | −0.06 | 8.5bp |
| 2 | ≥2× | 2bp / 4bp | 3 / 3 | | | | | | |
| 2 | ≥3× | either | 0 | | | | | | |

**Result: 0 of 12 pass. FINALISTS = [].**
- Before costs it is slightly positive (+0.05 to +0.09R). Random entries with the same geometry do as well (edge −0.06 to +0.06R).
- After costs it is −0.25 to −0.54R, because the stops are 6–9bp and Vest's costs are a large fraction of that. This is the same finding as F8/F10/F16.
- The volume filter is degenerate on Dukascopy tick volume (≥2× almost never, ≥3× never). The free data cannot stand in for his order flow.
- As the plan says, this fail is the expected outcome and says nothing about his real method. The trigger is missing, so the next real test is step 4 (aggressor data).
