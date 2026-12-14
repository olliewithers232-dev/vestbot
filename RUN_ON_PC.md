# Run vestbot on your Windows PC (paper trading, always on)

1. Install Python 3.12+ from python.org (tick "Add python.exe to PATH"). Optional: install Git.
2. Unzip `vestbot.zip` (or `git clone` the repo) to e.g. `C:\vestbot`.
3. Open PowerShell in that folder and run once:
   ```
   python -m pip install -r requirements.txt
   python -m pytest -q tests
   ```
4. Start everything (keeps the 3 paper bots alive, recycles accounts, writes state\STATUS.md every 15 min):
   ```
   .\run_bots.bat
   ```
   Leave that window open (or create a Task Scheduler task "At log on" that runs run_bots.bat).
5. Check results any time:
   ```
   type state\STATUS.md
   python -m vestbot.cli paper status --db data/paper_aggr_long.db
   python -m vestbot.cli paper trades --db data/paper_aggr_both.db
   python -m vestbot.cli signals
   ```
   `state\ledger.csv` lists every simulated claim (+95%) and account purchase (-$200).

## The three bots (all paper, Vest live prices, BTC/ETH/SOL, $5,000 account, $4,800 floor)
| bot | strategy | risk/trade |
|---|---|---|
| standard_5k | 30m big-candle momentum, longs (`cascade_fast`) | $25 |
| aggr_long | looser trigger, longs, all coins at once (`cascade_aggr`) | $150 |
| aggr_both | same + shorts (`cascade_aggr --both-sides`) | $150 |

## Placing real trades from the signals (funded account = manual, no API)
Each signal prints a ticket (market, side, size, SL, TP, max hold) to the console and `data/signals.log`.
Place it on Vest as a market order with TP/SL attached; use Multi-Account Trading (Copy) for several accounts.
Claim profit whenever the account is ~$100+ above start with nothing open.

## Rollbacks
Every 15 min the supervisor snapshots the databases into `state/db/` and commits to git (if Git is installed).
`git log` lists checkpoints; `git checkout <commit> -- <file>` restores any file.
