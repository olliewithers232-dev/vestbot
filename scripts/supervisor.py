"""Supervisor: keeps the paper bots alive, simulates the account-recycling model, checkpoints to git.

Every minute:
  - restart any bot whose process died (it resumes from its SQLite db)
  - recycle bots: if the account BREACHED its floor -> ledger 'buy' (-fee), archive db, fresh account
                  if realized profit >= CLAIM_AT and nothing open -> ledger 'claim' (+95%), fresh account
Every 15 minutes: snapshot dbs + STATUS.md + dashboard.html into state/ and `git commit` (rollback points).
Also serves the supervision dashboard at http://localhost:8050 (vestbot/dashboard.py, background thread;
skipped if the port is busy). Override with env DASHBOARD_HOST / DASHBOARD_PORT (DASHBOARD_PORT=0 disables).
Run:  nohup python3 scripts/supervisor.py > state/supervisor.log 2>&1 &
"""
from __future__ import annotations

import csv
import json
import os
import shutil
import sqlite3
import shutil as _sh
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
LEDGER = STATE / "ledger.csv"
SYMS = ["BTC-PERP", "ETH-PERP"]  # main markets only (user, 2026-12-14); BTC+ETH edge > with SOL
BOTS = [
    {"name": "standard_5k", "db": "data/paper_5k.db", "recycle": False,
     "args": ["--strategy", "cascade_fast", "--risk", "0.5"]},
    {"name": "aggr_long", "db": "data/paper_aggr_long.db", "recycle": True,
     "args": ["--strategy", "cascade_aggr", "--risk", "3", "--cluster-cap", "0"]},
    # BTC+ETH, one position at a time, $100 risk (2%), claim at +$150: dev +$3.40/day, holdout +$6.79/day,
    # few account rebuys (looks like normal trading). Per-trade edge BTC+ETH: dev +0.145R, holdout +0.109R.
    {"name": "recycle_best", "db": "data/paper_recycle_best.db", "recycle": True, "claim_at": 150.0,
     "args": ["--strategy", "cascade_fast", "--risk", "2", "--cluster-cap", "1"]},
    # the user's real plan: $500 Instant account ($10 fee = $10 floor), near all-in, claim at +$12
    {"name": "acct500", "db": "data/paper_acct500.db", "recycle": True, "claim_at": 12.0, "fee": 10.0,
     "args": ["--strategy", "cascade_fast", "--risk", "1.9", "--cluster-cap", "1", "--balance", "500", "--dd", "2"]},
    # forward-tracked candidate (F24): buy S&P/NQ after a sell-off day; ~1 signal/month per index
    {"name": "selloff_idx", "db": "data/paper_selloff_idx.db", "recycle": False,
     "syms": ["SPX-USD-PERP", "NDX-USD-PERP"],
     "args": ["--strategy", "selloff", "--risk", "0.5", "--cluster-cap", "0"]},
]
COMMON = ["--balance", "5000", "--dd", "4", "--daily-stop", "0"]
FEE, CLAIM_AT, SPLIT = 200.0, 100.0, 0.95
CHECKPOINT_EVERY = 15 * 60


def log(msg):
    """Print to the console (visible in the run_bots.bat window) AND append to state/supervisor.log."""
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())} {msg}"
    print(line, flush=True)
    try:
        STATE.mkdir(exist_ok=True)
        with open(STATE / "supervisor.log", "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def pids(db: str) -> list[int]:
    """PIDs of paper engines using this db (cross-platform via psutil)."""
    import psutil
    out = []
    for p in psutil.process_iter(["pid", "cmdline"]):
        cl = p.info.get("cmdline") or []
        if "paper" in cl and "start" in cl and "--db" in cl and cl[cl.index("--db") + 1].replace("\\", "/") == db:
            if "vestbot.cli" in " ".join(cl):
                out.append(p.info["pid"])
    return out


def start(bot):
    logf = open(ROOT / (bot["db"].replace(".db", ".log")), "a", encoding="utf-8")
    cmd = [sys.executable, "-m", "vestbot.cli", "paper", "start", "--symbols", *bot.get("syms", SYMS), *COMMON, *bot["args"],
           "--db", bot["db"]]
    kw = {"creationflags": 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
    subprocess.Popen(cmd, cwd=ROOT, stdout=logf, stderr=subprocess.STDOUT, **kw)
    log(f"started {bot['name']}: {' '.join(cmd)}")


def stop(bot):
    import psutil
    procs = [psutil.Process(p) for p in pids(bot["db"])]
    for p in procs:
        p.terminate()
    _, alive = psutil.wait_procs(procs, timeout=30)
    for p in alive:
        p.kill()


def db_state(db: str) -> dict | None:
    p = ROOT / db
    if not p.exists():
        return None
    try:
        c = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)  # valid on Windows too
        c.row_factory = sqlite3.Row
        realized = c.execute("SELECT COALESCE(SUM(pnl),0) s FROM trades WHERE status='closed'").fetchone()["s"]
        n_open = c.execute("SELECT COUNT(*) n FROM trades WHERE status='open'").fetchone()["n"]
        n_closed = c.execute("SELECT COUNT(*) n FROM trades WHERE status='closed'").fetchone()["n"]
        wins = c.execute("SELECT COUNT(*) n FROM trades WHERE status='closed' AND pnl>0").fetchone()["n"]
        h = c.execute("SELECT v FROM meta WHERE k='halted'").fetchone()
        eq = c.execute("SELECT equity FROM equity ORDER BY ts_ms DESC LIMIT 1").fetchone()
        c.close()
        return {"realized": realized, "open": n_open, "closed": n_closed, "wins": wins,
                "halted": (json.loads(h["v"]) if h and h["v"] not in (None, "null") else None),
                "equity": eq["equity"] if eq else 5000.0}
    except sqlite3.Error as e:
        log(f"db read error {db}: {e}")
        return None


def ledger(bot, event, amount, note=""):
    new = not LEDGER.exists()
    with open(LEDGER, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time_utc", "bot", "event", "amount_usd", "note"])
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), bot["name"], event, f"{amount:.2f}", note])
    log(f"LEDGER {bot['name']} {event} {amount:+.2f} {note}")


def recycle(bot, why: str):
    stop(bot)
    arch = STATE / "archive"
    arch.mkdir(parents=True, exist_ok=True)
    src = ROOT / bot["db"]
    if src.exists():
        shutil.move(str(src), arch / f"{Path(bot['db']).stem}.{time.strftime('%Y%m%d-%H%M%S')}.{why}.db")
    start(bot)


def _dashboard():
    """vestbot.dashboard, sharing this module (BOTS, pids) so the dashboard never re-imports the supervisor."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from vestbot import dashboard
    dashboard._SUP = sys.modules[__name__]
    return dashboard


def start_dashboard():
    try:
        host, port = os.environ.get("DASHBOARD_HOST", "127.0.0.1"), int(os.environ.get("DASHBOARD_PORT", "8050"))
        if port <= 0:
            return None
        srv = _dashboard().serve_in_thread(host, port)
    except Exception as e:  # the dashboard must never stop the supervisor
        log(f"dashboard failed to start: {e}")
        return None
    log(f"dashboard on http://localhost:{port}" if srv else f"dashboard: port {port} busy, not started (already running?)")
    return srv


def checkpoint():
    (STATE / "db").mkdir(parents=True, exist_ok=True)
    lines = [f"# Paper status {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}", ""]
    totals = {}
    if LEDGER.exists():
        for row in csv.DictReader(open(LEDGER, encoding="utf-8", errors="replace")):
            t = totals.setdefault(row["bot"], {"claims": 0.0, "buys": 0.0, "n_claims": 0, "n_buys": 0})
            if row["event"] == "claim":
                t["claims"] += float(row["amount_usd"]); t["n_claims"] += 1
            elif row["event"] == "buy":
                t["buys"] += float(row["amount_usd"]); t["n_buys"] += 1
    lines += ["| bot | running | equity | realized (current acct) | open | closed | wins | claims | accts bought | NET (claims - buys + realized) |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for bot in BOTS:
        s = db_state(bot["db"]) or {}
        if (ROOT / bot["db"]).exists():
            src = sqlite3.connect(ROOT / bot["db"]); dst = sqlite3.connect(STATE / "db" / Path(bot["db"]).name)
            src.backup(dst); src.close(); dst.close()
        t = totals.get(bot["name"], {"claims": 0.0, "buys": 0.0, "n_claims": 0, "n_buys": 0})
        net = t["claims"] + t["buys"] + s.get("realized", 0.0)
        lines.append(f"| {bot['name']} | {'yes' if pids(bot['db']) else 'NO'} | {s.get('equity', 0):,.2f} | "
                     f"{s.get('realized', 0):+,.2f} | {s.get('open', 0)} | {s.get('closed', 0)} | {s.get('wins', 0)} | "
                     f"{t['n_claims']} (${t['claims']:,.2f}) | {t['n_buys']} (${-t['buys']:,.2f}) | **{net:+,.2f}** |")
    (STATE / "STATUS.md").write_text("\n".join(lines) + "\n")
    try:
        _dashboard().render_snapshot(STATE / "dashboard.html")
    except Exception as e:  # a dashboard error must never break the checkpoint
        log(f"dashboard snapshot failed: {type(e).__name__}: {e}")
    if not _sh.which("git") or not (ROOT / ".git").exists():
        log("checkpoint written (git not available, no commit)")
        return
    subprocess.run(["git", "add", "-A", "state", "brain", "vestbot", "scripts", "tests", "README.md"], cwd=ROOT)
    r = subprocess.run(["git", "commit", "-qm", f"checkpoint {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}"],
                       cwd=ROOT, capture_output=True, text=True)
    log("checkpoint committed" if r.returncode == 0 else "checkpoint: nothing new")
    if r.returncode == 0:  # push rollback points to GitHub when a remote is configured
        rem = subprocess.run(["git", "remote"], cwd=ROOT, capture_output=True, text=True).stdout.split()
        if "origin" in rem:
            pr = subprocess.run(["git", "push", "-q", "origin", "HEAD"], cwd=ROOT, capture_output=True, text=True)
            log("pushed to GitHub" if pr.returncode == 0 else f"push failed: {pr.stderr.strip()[:200]}")


def already_running() -> int | None:
    """Single-instance guard: another supervisor.py process for this folder -> its pid."""
    import os
    import psutil
    me = os.getpid()
    for p in psutil.process_iter(["pid", "cmdline"]):
        cl = p.info.get("cmdline") or []
        if p.info["pid"] != me and any(str(a).replace("\\", "/").endswith("scripts/supervisor.py") for a in cl):
            return p.info["pid"]
    return None


def main():
    other = already_running()
    if other:
        log(f"another supervisor is already running (pid {other}); this copy exits to avoid duplicate bots")
        return
    STATE.mkdir(exist_ok=True)
    start_dashboard()
    last_cp = 0.0
    while True:
        for bot in BOTS:
            s = db_state(bot["db"])
            if bot["recycle"] and s:
                if s["halted"]:
                    ledger(bot, "buy", -bot.get("fee", FEE), f"breach: {s['halted']}")
                    recycle(bot, "breach")
                    continue
                if s["realized"] >= bot.get("claim_at", CLAIM_AT) and s["open"] == 0:
                    ledger(bot, "claim", SPLIT * s["realized"], f"realized {s['realized']:.2f} on {s['closed']} trades")
                    recycle(bot, "claim")
                    continue
            if not pids(bot["db"]):
                log(f"{bot['name']} not running -> restart")
                start(bot)
        if time.time() - last_cp >= CHECKPOINT_EVERY:
            checkpoint()
            last_cp = time.time()
        time.sleep(60)


if __name__ == "__main__":
    main()
