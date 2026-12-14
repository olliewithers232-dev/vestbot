# User's NQ order-flow / absorption project (pasted summary, written 15 Dec 2026 Sydney)

Source: a separate project on the user's PC (IBKR paper, NQ signals → MNQ orders). Pasted into chat 2026-12-14 (UTC).

- Strategy, built from Instagram reels by a trader who uses ProfitPro indicators on ATAS:
  - Zones: HVNs from the prior and current day's volume profile.
  - Trigger: absorption at a zone (heavy aggressor volume at the bar extreme that fails to push through).
  - Trend filter: VWAP or an opening-range break of structure.
  - Exit: stop beyond the zone; at +1R trail to −0.4R; target the next zone ≥ 2R away or a round number.
- Backtest Sep–Nov 2026, 1 MNQ ($2/pt):
  | Variant | Trades | Net |
  |---|---|---|
  | Baseline longs | 29 | +$449 |
  | Shorts | 21 | −$34.50 |
  | Long and short | 48 | +$390.50 |
  | Reel-4 style (30s bars, all levels, both sides) | 76 | +$377.50 |
  | Reel-4 style, no confirmation | 123 | −$425.50 |
- Most profit came in September. No entry filter separated winners from losers. +1R/+2R/+3R were reached 49%/33%/24% of the time (coin-flip). Results track market direction.
- Forward test from 1 Dec (frozen rules): 2 trades (−$23, +$99). Not meaningful.
- BTC version: loses after fees; at 200x leverage, 12 of 30 trades were liquidated.
- Blocker: the rebuild of "Heavy Absorption" (prints ≥ mean + 2σ of print size over 100 bars, min volume 100) doesn't match the trader's ATAS screen. ATAS groups fills into larger "cumulative trades". 1,512 parameter combos failed to match.
- Data: an ATAS Smart Tape export (731 grouped trades ≥ 20 lots, 10 Dec 09:30–11:41 ET, no side). The Databento NQ trades for the same window are not yet downloaded (~$1, needs the user's DATABENTO_API_KEY on their PC).
- ATAS trial renews ~24 Dec (cancel reminders set for 20–23 Dec).

## Lead's assessment (2026-12-14)
- The user's own data says NO proven edge yet: avg ≈ +$8/MNQ trade ≈ +4 NQ points, mostly one month, direction-dependent.
- On Vest's NDX perp, round-trip cost ≈ 3bp ≈ 8 NQ points, about 2× that average edge. The current version would be negative on Vest.
- ATAS grouping hypothesis to test: a "cumulative trade" = all fills from ONE aggressive order, i.e. Databento trade messages with the same ts_event (or ts_recv) and aggressor side, summed. A sweep through several levels counts as one big print. That would explain the larger prints.
- Venue rule: using CME NQ order flow as a minutes-to-hours directional signal for a Vest trade is normal analysis. Relying on Vest lagging CME by seconds would be latency/venue-gap exploitation (banned).
- IBKR/CME is where API automation IS allowed. Vest funded accounts are not.
