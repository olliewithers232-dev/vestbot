# Run vestbot on your Windows PC (paper trading, always on)

1. Install Python 3.12+ from python.org (tick "Add python.exe to PATH"). Optional: install Git.
2. Unzip `vestbot.zip` (or `git clone` the repo) to e.g. `C:\vestbot`.
3. Open PowerShell in that folder and run once:
   ```
   python -m pip install -r requirements.txt
   python -m pytest -q tests
   ```
4. Start everything (keeps the 4 paper bots alive, recycles accounts, serves the dashboard,
   writes state\STATUS.md every 15 min):
   ```
   .\run_bots.bat
   ```
   Leave that window open (or create a Task Scheduler task "At log on" that runs run_bots.bat).
5. Open the dashboard in your browser: **http://localhost:8050** (details below).
6. Command-line checks, if you prefer:
   ```
   type state\STATUS.md
   python -m vestbot.cli paper status --db data/paper_aggr_long.db
   python -m vestbot.cli paper trades --db data/paper_recycle_best.db
   python -m vestbot.cli signals
   ```
   `state\ledger.csv` lists every simulated claim (+95%) and account purchase (-$200, or -$10 for acct500).

## The dashboard (http://localhost:8050)
`run_bots.bat` starts it together with the bots (only one copy; if port 8050 is already in use it is
skipped). It refreshes itself every 5 seconds. Everything is paper: no real orders are ever placed.

- **Header**: current time (UTC), whether the supervisor is running, the last 15-minute checkpoint,
  and live BTC / ETH prices from Vest with the 24h change.
- **One card per bot**:
  - badges: **RUNNING** / **NOT RUNNING** (the supervisor restarts a dead bot within a minute),
    **PAUSED**, and **HALTED** (equity hit the drawdown floor; recycling bots get a fresh account).
  - settings: strategy, account size, risk per trade, max drawdown and floor, max open positions,
    and for recycling bots the claim level and account fee.
  - numbers: **Equity** (live, open trades at the current mark price), **Open P&L**, **Room to floor**
    (dollars left before the drawdown floor; the bar is the share of the allowance left: green >50%,
    amber >25%, red below), **Realized** on the current account, **Today** (UTC day change in equity,
    plus realized today), **Trades** / wins / win %, **Avg R** and sum of R.
  - the equity curve (last ~500 minutes; hover for values; dashed lines = start balance and floor).
  - **Open positions**: side, size, entry, current mark, stop, target, P&L (and R), when it opened,
    minutes held vs the maximum hold (red when close to the time exit).
  - **Last 10 signals**: `taken`, or `blocked` with the reason (for example `paused from dashboard`,
    a position already open, market closed).
  - **Last 10 closed trades**: entry, exit, exit reason (target / stop / time), P&L and R.
- **Recycling ledger**: per bot, claims vs account purchases vs NET (claims - purchases + realized on
  the current account), and the last 20 ledger rows.
- **Supervisor log** (last 30 lines) and the latest **signal tickets** (the orders you would place by hand).

### Pause / Resume
Each card has a **Pause entries** button (asks for confirmation). A paused bot:
- takes **no new entries**: its signals are still recorded, as `blocked: paused from dashboard`;
- **keeps managing open trades** to their stop, target or time exit;
- stays paused across restarts and account recycles until you press **Resume entries**.

The switch is the file `state\control.json` (`{"paused": ["data/paper_x.db", ...]}`); the bots read it
on every signal, so it takes effect immediately without restarting anything.

### Other ways to look
- `state\dashboard.html` is a static copy written at every checkpoint (also committed to git):
  double-click to open it; it does not update and has no buttons.
- Without the supervisor: `python -m vestbot.dashboard --port 8050`.
- From your phone on the same Wi-Fi: in the window where you start `run_bots.bat`, first run
  `$env:DASHBOARD_HOST="0.0.0.0"` (PowerShell) or `set DASHBOARD_HOST=0.0.0.0` (cmd), then open
  `http://<your PC's IP>:8050` (allow it in the Windows firewall prompt). There is no password, so only
  do this on a home network you trust: anyone on it could press Pause.
- Another port: `DASHBOARD_PORT=8060` the same way; `DASHBOARD_PORT=0` turns the dashboard off.

## The four bots (all paper, Vest live prices, BTC-PERP + ETH-PERP)
| bot | strategy | account / floor | risk/trade | recycling |
|---|---|---|---|---|
| standard_5k | 30m big-candle momentum, longs (`cascade_fast`) | $5,000 / $4,800 | $25 | no |
| aggr_long | looser trigger, longs, no position cap (`cascade_aggr`) | $5,000 / $4,800 | $150 | claim at +$100, $200 account |
| recycle_best | `cascade_fast`, one position at a time | $5,000 / $4,800 | $100 | claim at +$150, $200 account |
| acct500 | `cascade_fast`, one position at a time (your $500 Instant plan) | $500 / $490 | $9.50 | claim at +$12, $10 account |

## Placing real trades from the signals (funded account = manual, no API)
Each signal prints a ticket (market, side, size, SL, TP, max hold) to the console and `data/signals.log`.
Place it on Vest as a market order with TP/SL attached; use Multi-Account Trading (Copy) for several accounts.
Claim profit whenever the account is ~$100+ above start with nothing open.

## Rollbacks
Every 15 min the supervisor snapshots the databases into `state/db/` and commits to git (if Git is installed).
`git log` lists checkpoints; `git checkout <commit> -- <file>` restores any file.

## Keep it running 24/7 (one-time setup)
1. Run once in PowerShell:
   ```
   powershell -ExecutionPolicy Bypass -File C:\vestbot\install_autostart.ps1
   ```
   - adds `run_bots.bat` to Windows Startup (starts minimized every time you log in)
   - while plugged in: no sleep, no hibernate, closing the lid does nothing
2. `run_bots.bat` restarts the supervisor by itself if it ever stops; the supervisor restarts any bot that crashes.
3. Only one supervisor can run at a time (a second copy exits), so double-starting is safe.
4. Keep the laptop plugged in and don't log out. Windows Update restarts are covered by the Startup shortcut.
Undo autostart: Win+R -> `shell:startup` -> delete the `vestbot` shortcut.
