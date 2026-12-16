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
    # retired 2026-12-14 to save RAM: standard_5k (same signal as recycle_best) and aggr_long (loses once
    # overlapping positions are modelled, F18). Restore from git history if wanted.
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
    # index turn-of-month (F40/F41): buy the last session close, exit the 3rd session close
    {"name": "tom_idx", "db": "data/paper_tom_idx.db", "recycle": False,
     "syms": ["SPX-USD-PERP", "NDX-USD-PERP"],
     "args": ["--strategy", "tom", "--risk", "0.5", "--cluster-cap", "0"]},
    # US-open 15-min range breakout on ETH (F36): forward-tracked candidate
    {"name": "orb_eth", "db": "data/paper_orb_eth.db", "recycle": False, "syms": ["ETH-PERP"],
     "args": ["--strategy", "orb15", "--risk", "1", "--cluster-cap", "0"]},
    # wick-flush (F35): limit buy at the zone bottom after an 8x flush; forward-tracked candidate
    {"name": "wick_flush", "db": "data/paper_wick.db", "recycle": False, "module": "vestbot.wickbot",
     "args": ["--balance", "5000", "--risk", "1", "--dd", "4"]},
    # noise-area momentum (F48; Zarattini et al. 2024 adapted to 24h crypto): BTC/ETH, 0.5x notional
    {"name": "noise_mom", "db": "data/paper_noise.db", "recycle": False, "module": "vestbot.noisebot",
     "args": ["--balance", "5000", "--lev", "0.5", "--dd", "4"]},
    # --- sources for the COMBO account (F51/F52; never recycled, so their histories stay intact) ---
    {"name": "cascade_core", "db": "data/paper_cascade_core.db", "recycle": False,
     "args": ["--strategy", "cascade_fast", "--risk", "1", "--cluster-cap", "1"]},
    {"name": "noise_ndx", "db": "data/paper_noise_ndx.db", "recycle": False, "module": "vestbot.noisebot",
     "args": ["--profile", "ndx", "--balance", "5000", "--lev", "1", "--dd", "4"]},
    # cascade_fast + trend-day filter (F54): only when the UTC day is above its noise band; forward A/B vs cascade_core
    {"name": "cascade_trend", "db": "data/paper_cascade_trend.db", "recycle": False,
     "args": ["--strategy", "cascade_trend", "--risk", "1", "--cluster-cap", "1"]},
    # SMC breaker (F49): 1h sweep + CHoCH/iFVG, limit at the breaker, with the daily bias, 3R (weak candidate)
    {"name": "smc_breaker", "db": "data/paper_smc.db", "recycle": False, "module": "vestbot.smcbot",
     "args": ["--balance", "5000", "--risk", "1", "--dd", "4"]},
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
        if "--db" in cl and cl.index("--db") + 1 < len(cl) and cl[cl.index("--db") + 1].replace("\\", "/") == db:
            if any(str(a).startswith("vestbot.") for a in cl):  # vestbot.cli paper start / vestbot.wickbot
                out.append(p.info["pid"])
    return out


def start(bot):
    logf = open(ROOT / (bot["db"].replace(".db", ".log")), "a", encoding="utf-8")
    if bot.get("module"):  # standalone bot module (e.g. vestbot.wickbot)
        cmd = [sys.executable, "-m", bot["module"], *bot["args"], "--db", bot["db"]]
    else:
        cmd = [sys.executable, "-m", "vestbot.cli", "paper", "start", "--symbols", *bot.get("syms", SYMS), *COMMON,
               *bot["args"], "--db", bot["db"]]
    kw = {"creationflags": 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
    subprocess.Popen(cmd, cwd=ROOT, stdout=logf, stderr=subprocess.STDOUT, **kw)
    _started[bot["name"]] = time.time()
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
    try:  # snapshot the live scanner journal (fresh out-of-sample data) into the committed state/ folder
        if (ROOT / "data" / "setup_journal.csv").exists():
            shutil.copyfile(ROOT / "data" / "setup_journal.csv", STATE / "setup_journal.csv")
    except OSError:
        pass
    try:
        _dashboard().render_snapshot(STATE / "dashboard.html")
    except Exception as e:  # a dashboard error must never break the checkpoint
        log(f"dashboard snapshot failed: {type(e).__name__}: {e}")
    if not _sh.which("git") or not (ROOT / ".git").exists():
        log("checkpoint written (git not available, no commit)")
        return
    subprocess.run(["git", "add", "-A", "state", "brain", "vestbot", "scripts", "tests", "README.md"], cwd=ROOT)
    pass  # the live setup journal is snapshotted into state/ above (data/setup_journal.csv is ignored)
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
        exe = (cl[0] if cl else "").replace("\\", "/").lower().rsplit("/", 1)[-1]
        if (p.info["pid"] != me and exe.startswith("python")
                and any(str(a).replace("\\", "/").endswith("scripts/supervisor.py") for a in cl[1:3])):
            return p.info["pid"]
    return None


ALERTS = STATE / "alerts.log"
_last_alert: dict = {}
STALE_S = 300  # a running bot must write an equity row at least every 5 minutes


def alert(key: str, msg: str, every_s: int = 1800):
    """Write a de-duplicated alert to state/alerts.log (shown on the dashboard) and the console;
    also to Telegram if TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID are set."""
    now = time.time()
    if now - _last_alert.get(key, 0) < every_s:
        return
    _last_alert[key] = now
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())} ALERT {msg}"
    log(line.split(" ALERT ", 1)[1] and f"ALERT {msg}")
    try:
        with open(ALERTS, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass
    try:
        import os
        import requests
        tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
        if tok and chat:
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          json={"chat_id": chat, "text": f"vestbot: {msg}"}, timeout=10)
    except Exception:  # noqa: BLE001
        pass


def watchdog(bot):
    """Deeper health checks than 'is the process alive'."""
    p = ROOT / bot["db"]
    if not p.exists() or not pids(bot["db"]):
        return
    try:
        c = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        last = c.execute("SELECT MAX(ts_ms) FROM equity").fetchone()[0]
        h = c.execute("SELECT v FROM meta WHERE k='halted'").fetchone()
        c.close()
    except sqlite3.Error:
        return
    started = _started.get(bot["name"], 0)
    if last and time.time() - last / 1000 > STALE_S and time.time() - started > STALE_S:
        alert(f"stale:{bot['name']}", f"{bot['name']} froze (no update for {int(time.time() - last / 1000)}s) -> restarting it", 600)
        stop(bot)
        start(bot)
    if h and h[0] not in (None, "null") and not bot["recycle"]:
        alert(f"halt:{bot['name']}", f"{bot['name']} hit its drawdown floor and is HALTED ({h[0]})", 6 * 3600)
    logf = ROOT / bot["db"].replace(".db", ".log")
    try:
        tail = logf.read_bytes()[-20000:].decode("utf-8", "replace").splitlines()
        cutoff = time.strftime("%Y-%m-%d %H:%M", time.gmtime(time.time() - 600))
        disc = [ln for ln in tail if "[ws] disconnected" in ln and ln[:16] >= cutoff]
        if len(disc) >= 5:
            alert(f"ws:{bot['name']}", f"{bot['name']} price feed dropped {len(disc)} times in 10 min (internet/Vest issue?)", 1800)
    except OSError:
        pass


_started: dict = {}


SCANNER_LOG = ROOT / "data" / "scanner.log"


def scanner_enabled() -> bool:
    """Live setup scanner (all 58 Vest markets -> data/setup_journal.csv). ~200 MB RAM, so opt-in:
    set VESTBOT_SCANNER=1 (run_bots.bat has a commented line for it)."""
    import os
    return os.environ.get("VESTBOT_SCANNER", "0") == "1"


def scanner_pids() -> list[int]:
    import psutil
    out = []
    for p in psutil.process_iter(["pid", "cmdline"]):
        cl = p.info.get("cmdline") or []
        if "vestbot.scanner" in cl and "--replay" not in cl:
            out.append(p.info["pid"])
    return out


def keep_scanner():
    if scanner_enabled() and not scanner_pids():
        logf = open(SCANNER_LOG, "a", encoding="utf-8")
        kw = {"creationflags": 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
        subprocess.Popen([sys.executable, "-m", "vestbot.scanner"], cwd=ROOT, stdout=logf,
                         stderr=subprocess.STDOUT, **kw)
        log("started live setup scanner (all Vest markets -> data/setup_journal.csv)")


_seen_events: dict = {}


def trade_alerts(bot):
    """Announce new signals / fills / exits of any bot (dashboard banner, alerts.log, optional Telegram)."""
    p = ROOT / bot["db"]
    if not p.exists():
        return
    try:
        c = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=5)
        rows = c.execute("SELECT rowid, ts_ms, kind, msg FROM events WHERE kind IN "
                         "('signal','fill','exit','cancel','open','close','entry','trade') ORDER BY rowid").fetchall()
        tr = c.execute("SELECT id, symbol, side, entry, exit, exit_reason, r, status FROM trades ORDER BY id").fetchall()
        c.close()
    except sqlite3.Error:
        return
    key = bot["name"]
    first = key not in _seen_events
    last_ev, last_tr = _seen_events.get(key, (0, {}))
    for rid, ts, kind, msg in rows:
        if rid > last_ev and not first:
            alert(f"ev:{key}:{rid}", f"TRADE {key}: [{kind}] {msg}", 0)
    state = {t[0]: t[7] for t in tr}
    for t in tr:
        if not first and last_tr.get(t[0]) != t[7]:
            side = "LONG" if t[2] > 0 else "SHORT"
            if t[7] == "open":
                alert(f"tr:{key}:{t[0]}:open", f"TRADE {key}: opened {side} {t[1]} @ {t[3]:,.2f}", 0)
            else:
                alert(f"tr:{key}:{t[0]}:closed", f"TRADE {key}: closed {side} {t[1]} @ {t[4]:,.2f} ({t[5]}) {t[6]:+.2f}R", 0)
    _seen_events[key] = (rows[-1][0] if rows else last_ev, state)


def heartbeat():
    try:
        (STATE / "heartbeat.json").write_text(json.dumps({"ts": time.time(), "utc": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())}))
    except OSError:
        pass


def catchup_on_start():
    """If the supervisor was down (last heartbeat > 5 min ago), replay the missed bars through each
    bot's strategy in a background thread and alert 'MISSED <bot>: ...' for every signal it skipped."""
    try:
        last = json.loads((STATE / "heartbeat.json").read_text())["ts"]
    except (OSError, ValueError, KeyError):
        return
    gap = time.time() - last
    if gap < 300:
        return

    def run():
        try:
            sys.path.insert(0, str(ROOT))
            from vestbot.catchup import replay
            lines = replay(BOTS, last, None, SYMS)
            log(f"catch-up: down {gap / 60:.0f} min since {time.strftime('%H:%M', time.gmtime(last))} UTC; "
                f"{len(lines)} missed signal(s) (wick_flush not replayable)")
            for ln in lines:
                alert(f"missed|{ln}", f"MISSED {ln}", every_s=10**9)
        except Exception as e:  # noqa: BLE001 - never kill the supervisor
            log(f"catch-up error: {e}")

    import threading
    threading.Thread(target=run, daemon=True).start()


def main():
    other = already_running()
    if other:
        log(f"another supervisor is already running (pid {other}); this copy exits to avoid duplicate bots")
        return
    STATE.mkdir(exist_ok=True)
    catchup_on_start()  # reads the old heartbeat before the loop overwrites it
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
            else:
                try:
                    trade_alerts(bot)
                except Exception as e:  # noqa: BLE001
                    log(f"trade alert error for {bot['name']}: {e}")
                try:
                    watchdog(bot)
                except Exception as e:  # noqa: BLE001 - the watchdog must never kill the supervisor
                    log(f"watchdog error for {bot['name']}: {e}")
        try:
            keep_scanner()
        except Exception as e:  # noqa: BLE001
            log(f"scanner start error: {e}")
        try:
            sys.path.insert(0, str(ROOT))
            from vestbot import combo
            combo.update()
        except Exception as e:  # noqa: BLE001 - the combo view must never kill the supervisor
            log(f"combo error: {e}")
        heartbeat()
        if time.time() - last_cp >= CHECKPOINT_EVERY:
            checkpoint()
            last_cp = time.time()
        time.sleep(60)


if __name__ == "__main__":
    main()
