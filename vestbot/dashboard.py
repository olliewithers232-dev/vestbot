"""Supervision dashboard for the paper bots (standard library http.server, no third-party web framework).

    python -m vestbot.dashboard [--host 127.0.0.1] [--port 8050]      ->  http://localhost:8050

GET  /             one self-contained HTML page (inline CSS/JS) that polls /api/state every 5 s
GET  /api/state    JSON: supervisor, live BTC/ETH prices, one block per bot, ledger, log tail, signal tickets
POST /api/control  {"bot": name, "action": "pause"|"resume"} -> state/control.json (atomic write)

Bot databases are opened READ-ONLY (sqlite `file:...?mode=ro`); this module never writes to them.
Pause = the bot takes no NEW entries (Engine.paused); open positions are still managed to stop/target/time.
The supervisor starts this server in a background thread and calls render_snapshot() at every checkpoint
(state/dashboard.html: the same page with the data embedded, no polling, no buttons).
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import os
import socket
import sqlite3
import sys
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
CONTROL = STATE / "control.json"
LEDGER = STATE / "ledger.csv"
SUP_LOG = STATE / "supervisor.log"
SIGNALS_LOG = ROOT / "data" / "signals.log"
REST = "https://api-gateway.hz.vestmarkets.com"
PRICE_SYMS = ["BTC-PERP", "ETH-PERP"]
PRICE_TTL = 10.0
DAY_MS = 86_400_000

_SUP = None                      # the supervisor module (set by the supervisor itself, else loaded from its path)
_ctl_lock = threading.Lock()
_px_lock = threading.Lock()
_px = {"ts": 0.0, "data": {}, "error": None, "fetched": 0.0}


# ---------------------------------------------------------------- helpers
def sup():
    """scripts/supervisor.py as a module (BOTS, pids(), ...), imported by path."""
    global _SUP
    if _SUP is None:
        spec = importlib.util.spec_from_file_location("vestbot_supervisor", ROOT / "scripts" / "supervisor.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _SUP = mod
    return _SUP


def _utc(ms: int | float | None) -> str | None:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(ms / 1000)) if ms else None


def _tail(path: Path, n: int, max_bytes: int = 256_000) -> list[str]:
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    lines = [ln.rstrip("\r") for ln in data.split("\n") if ln.strip()]
    return lines[-n:]


def _norm(p: str) -> str:
    p = str(p).replace("\\", "/")
    return p[2:] if p.startswith("./") else p


def read_control(path: Path = CONTROL) -> dict:
    try:
        d = json.loads(Path(path).read_text())
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def set_paused(db: str, paused: bool, who: str = "dashboard", path: Path = CONTROL) -> dict:
    """Add/remove `db` in control.json's "paused" list. Atomic: write a temp file then os.replace."""
    path = Path(path)
    with _ctl_lock:
        ctl = read_control(path)
        cur = [_norm(p) for p in ctl.get("paused", []) if isinstance(p, str)]
        db = _norm(db)
        cur = [p for p in cur if p != db] + ([db] if paused else [])
        ctl["paused"] = sorted(set(cur))
        ctl["updated_utc"] = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
        hist = ctl.get("history", []) if isinstance(ctl.get("history"), list) else []
        ctl["history"] = (hist + [f"{ctl['updated_utc']} {'pause' if paused else 'resume'} {db} ({who})"])[-30:]
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
        tmp.write_text(json.dumps(ctl, indent=2) + "\n")
        for attempt in range(10):     # Windows: replace can fail briefly while a bot is reading the file
            try:
                os.replace(tmp, path)
                break
            except PermissionError:
                if attempt == 9:
                    tmp.unlink(missing_ok=True)
                    raise
                time.sleep(0.05)
        return ctl


# ---------------------------------------------------------------- prices
def prices() -> dict:
    """BTC/ETH mark prices from Vest public REST, cached >= PRICE_TTL s; failures keep the last values."""
    with _px_lock:
        now = time.time()
        if now - _px["ts"] >= PRICE_TTL:
            _px["ts"] = now
            try:
                import requests
                q = {"symbols": ",".join(PRICE_SYMS)}
                latest = requests.get(f"{REST}/v3/ticker/latest", params=q, timeout=4).json()["tickers"]
                data = {t["symbol"]: {"mark": float(t["markPrice"]), "index": float(t["indexPrice"]),
                                      "funding_1h": float(t.get("oneHrFundingRate") or 0)}
                        for t in latest if t.get("symbol") in PRICE_SYMS}
                try:
                    for t in requests.get(f"{REST}/v3/ticker/24hr", params=q, timeout=4).json()["tickers"]:
                        if t.get("symbol") in data:
                            data[t["symbol"]]["chg_pct"] = float(t["priceChangePercent"])
                except Exception:
                    pass
                _px.update(data=data, error=None, fetched=now)
            except Exception as e:  # tolerate network/API failures
                _px["error"] = f"{type(e).__name__}: {str(e)[:120]}"
        return {"symbols": _px["data"], "error": _px["error"],
                "age_s": round(time.time() - _px["fetched"], 1) if _px["fetched"] else None}


# ---------------------------------------------------------------- bots
def _arg(args: list, flag: str, default=None):
    return args[args.index(flag) + 1] if flag in args and args.index(flag) + 1 < len(args) else default


def bot_state(bot: dict, now_ms: int, marks: dict, paused_dbs: set, running_pids: list | None = None) -> dict:
    S = sup()
    args = list(bot.get("args", []))
    out = {"name": bot["name"], "db": bot["db"], "recycle": bool(bot.get("recycle")),
           "claim_at": bot.get("claim_at", getattr(S, "CLAIM_AT", None)) if bot.get("recycle") else None,
           "fee": bot.get("fee", getattr(S, "FEE", None)) if bot.get("recycle") else None,
           "args": args, "strategy": _arg(args, "--strategy", "?"),
           "both_sides": "--both-sides" in args,
           "pids": running_pids if running_pids is not None else [],
           "paused": _norm(bot["db"]) in paused_dbs, "error": None}
    out["running"] = bool(out["pids"])
    p = ROOT / bot["db"]
    if not p.exists():
        out["error"] = "no database yet (bot never started)"
        return out
    try:
        c = sqlite3.connect(p.resolve().as_uri() + "?mode=ro", uri=True, timeout=3)  # file:///C:/... on Windows
    except sqlite3.Error as e:
        out["error"] = f"db open failed: {e}"
        return out
    try:
        c.row_factory = sqlite3.Row
        meta = {r["k"]: r["v"] for r in c.execute("SELECT k, v FROM meta")}
        risk = json.loads(meta["risk"]) if meta.get("risk") else {}
        halted = json.loads(meta["halted"]) if meta.get("halted") not in (None, "null") else None
        bal = float(risk.get("balance", 5000.0))
        risk["floor"] = bal * (1 - float(risk.get("dd_pct", 4.0)) / 100)
        risk["risk_usd"] = bal * float(risk.get("risk_pct", 0)) / 100
        out.update(risk=risk, halted=halted, balance=bal, floor=risk["floor"])

        closed = c.execute("SELECT COUNT(*) n, COALESCE(SUM(pnl),0) pnl, COALESCE(SUM(pnl>0),0) wins,"
                           " COALESCE(SUM(r),0) sr, AVG(r) ar FROM trades WHERE status='closed'").fetchone()
        midnight = now_ms - now_ms % DAY_MS
        today_real = c.execute("SELECT COALESCE(SUM(pnl),0) s, COUNT(*) n FROM trades WHERE status='closed'"
                               " AND exit_ms>=?", (midnight,)).fetchone()
        eq_rows = c.execute("SELECT ts_ms, equity, upnl, n_open FROM equity ORDER BY ts_ms DESC LIMIT 500").fetchall()
        last = eq_rows[0] if eq_rows else None
        before = c.execute("SELECT equity FROM equity WHERE ts_ms<? ORDER BY ts_ms DESC LIMIT 1",
                           (midnight,)).fetchone()
        open_rows = [dict(r) for r in c.execute("SELECT * FROM trades WHERE status='open' ORDER BY opened_ms")]
        sigs = [dict(r) for r in c.execute("SELECT ts_ms, symbol, side, status, note, reason, est_entry, stop,"
                                           " target, size FROM signals ORDER BY ts_ms DESC LIMIT 10")]
        trades = [dict(r) for r in c.execute("SELECT symbol, side, qty, entry, exit, opened_ms, exit_ms,"
                                             " exit_reason, pnl, r FROM trades WHERE status='closed'"
                                             " ORDER BY exit_ms DESC LIMIT 10")]
        ev = c.execute("SELECT ts_ms, kind, msg FROM events ORDER BY ts_ms DESC LIMIT 1").fetchone()
    except (sqlite3.Error, ValueError, KeyError) as e:
        out["error"] = f"db read failed: {e}"
        return out
    finally:
        c.close()

    realized = float(closed["pnl"])
    equity = float(last["equity"]) if last else bal + realized
    # live open P&L from current mark prices (falls back to the engine's last snapshot)
    upnl_live, have_marks = 0.0, True
    for t in open_rows:
        m = marks.get(t["symbol"], {}).get("mark")
        risk_usd = abs(t["entry"] - t["stop"]) * t["qty"]
        t["side_txt"] = "LONG" if t["side"] > 0 else "SHORT"
        t["opened_utc"] = _utc(t["opened_ms"])
        t["held_min"] = round((now_ms - t["opened_ms"]) / 60000, 1)
        if m:
            t["mark"] = m
            t["upnl"] = (m - t["entry"]) * t["side"] * t["qty"]
            t["r_now"] = t["upnl"] / risk_usd if risk_usd > 0 else None
            upnl_live += t["upnl"]
        else:
            have_marks = False
    for s in sigs:
        s["time_utc"] = _utc(s["ts_ms"])
        s["side_txt"] = "LONG" if (s["side"] or 0) > 0 else "SHORT"
    for t in trades:
        t["time_utc"] = _utc(t["exit_ms"])
        t["side_txt"] = "LONG" if t["side"] > 0 else "SHORT"
    upnl_snap = float(last["upnl"]) if last else 0.0
    if open_rows and have_marks:
        upnl, upnl_src = upnl_live, "live mark"
        equity_live = bal + realized - sum(t["entry_fee"] or 0 for t in open_rows) + upnl_live
    else:
        upnl, upnl_src, equity_live = upnl_snap, "engine", equity
    day_start = float(before["equity"]) if before else bal
    n = int(closed["n"])
    pts = [[int(r["ts_ms"]), round(float(r["equity"]), 2)] for r in reversed(eq_rows)]
    out.update(
        equity=equity_live, equity_engine=equity, last_update_utc=_utc(last["ts_ms"]) if last else None,
        last_update_age_s=round((now_ms - last["ts_ms"]) / 1000) if last else None,
        upnl=upnl, upnl_src=upnl_src, realized=realized,
        room=equity_live - risk["floor"],
        room_frac=max(0.0, min(1.0, (equity_live - risk["floor"]) / (bal - risk["floor"]))) if bal > risk["floor"] else 0,
        today=equity_live - day_start, today_realized=float(today_real["s"]), today_trades=int(today_real["n"]),
        trades=n, wins=int(closed["wins"]), win_pct=(100.0 * closed["wins"] / n) if n else None,
        avg_r=float(closed["ar"]) if closed["ar"] is not None else None, sum_r=float(closed["sr"]),
        spark=pts, open=open_rows, signals=sigs, closed=trades,
        last_event=({"time_utc": _utc(ev["ts_ms"]), "kind": ev["kind"], "msg": ev["msg"]} if ev else None))
    return out


def ledger_state(bots: list[dict]) -> dict:
    rows, totals = [], {}
    if LEDGER.exists():
        try:
            with open(LEDGER, newline="", encoding="utf-8", errors="replace") as f:
                rows = list(csv.DictReader(f))
        except OSError:
            rows = []
    for b in bots:
        totals[b["name"]] = {"claims": 0.0, "n_claims": 0, "buys": 0.0, "n_buys": 0,
                             "realized": b.get("realized") or 0.0, "recycle": b.get("recycle")}
    for r in rows:
        t = totals.setdefault(r.get("bot", "?"), {"claims": 0.0, "n_claims": 0, "buys": 0.0, "n_buys": 0,
                                                    "realized": 0.0, "recycle": None})
        try:
            amt = float(r.get("amount_usd") or 0)
        except ValueError:
            continue
        if r.get("event") == "claim":
            t["claims"] += amt; t["n_claims"] += 1
        elif r.get("event") == "buy":
            t["buys"] += amt; t["n_buys"] += 1
    for t in totals.values():
        t["net"] = t["claims"] + t["buys"] + t["realized"]
    return {"totals": totals, "rows": rows[-20:][::-1]}


def supervisor_state() -> dict:
    import psutil
    me = os.getpid()
    pids = []
    for p in psutil.process_iter(["pid", "cmdline"]):
        try:
            cl = p.info.get("cmdline") or []
        except psutil.Error:
            continue
        if any(a.replace("\\", "/").endswith("supervisor.py") for a in cl) and any("py" in a.lower() for a in cl[:1]):
            pids.append(p.info["pid"])
    if not pids:  # the dashboard thread lives inside the supervisor process
        main = sys.modules.get("__main__")
        if getattr(main, "__file__", "") and Path(main.__file__).name == "supervisor.py":
            pids = [me]
    last_cp = None
    for ln in reversed(_tail(SUP_LOG, 400)):
        if "checkpoint" in ln and ln[:4].isdigit():
            last_cp = ln[:23].replace(" UTC", "") + " UTC"
            break
    if last_cp is None and (STATE / "STATUS.md").exists():
        last_cp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime((STATE / "STATUS.md").stat().st_mtime))
    return {"running": bool(pids), "pids": pids, "last_checkpoint": last_cp}


def build_state() -> dict:
    """Every section is guarded: one failing part (e.g. a Windows path or encoding issue) shows up
    as an error string in `errors` instead of blanking the whole page."""
    errors = {}

    def safe(name, fn, default):
        try:
            return fn()
        except Exception as e:  # noqa: BLE001
            errors[name] = f"{type(e).__name__}: {e}"
            return default

    now_ms = int(time.time() * 1000)
    S = safe("supervisor_import", sup, None)
    px = safe("prices", prices, {"symbols": {}})
    ctl = safe("control", read_control, {})
    paused = {_norm(p) for p in ctl.get("paused", []) if isinstance(p, str)}
    bots = []
    for b in (S.BOTS if S else []):
        try:
            pids = S.pids(b["db"])
        except Exception as e:  # noqa: BLE001
            pids = []
            errors[f"pids:{b['name']}"] = f"{type(e).__name__}: {e}"
        try:
            bots.append(bot_state(b, now_ms, px.get("symbols", {}), paused, pids))
        except Exception as e:  # one broken bot must not break the page
            bots.append({"name": b["name"], "db": b["db"], "error": f"{type(e).__name__}: {e}",
                         "running": bool(pids), "pids": pids, "paused": _norm(b["db"]) in paused, "args": b.get("args", [])})
    # watchdog alerts from the last 30 minutes and a stale supervisor heartbeat go into the red banner
    def recent_alerts():
        cutoff = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(time.time() - 1800))
        return [ln for ln in _tail(STATE / "alerts.log", 20) if ln[:19] >= cutoff]
    for i, ln in enumerate(safe("alerts", recent_alerts, [])):
        errors[f"watchdog {i + 1}"] = ln
    try:
        hb = json.loads((STATE / "heartbeat.json").read_text())
        if time.time() - hb["ts"] > 300:
            errors["supervisor"] = f"no supervisor heartbeat for {int(time.time() - hb['ts'])}s - is run_bots.bat still running?"
    except (OSError, ValueError, KeyError):
        pass
    return {"now_ms": now_ms, "now_utc": _utc(now_ms) + " UTC",
            "supervisor": safe("supervisor", supervisor_state, {"running": False, "pids": [], "last_checkpoint": None}),
            "combo": safe("combo", lambda: json.loads((STATE / "combo.json").read_text()) if (STATE / "combo.json").exists() else {}, {}),
            "prices": px, "bots": bots, "ledger": safe("ledger", lambda: ledger_state(bots), {"totals": {}, "rows": []}),
            "log": safe("log", lambda: _tail(SUP_LOG, 30), []), "tickets": safe("tickets", lambda: _tail(SIGNALS_LOG, 15), []),
            "control": {"paused": sorted(paused), "updated_utc": ctl.get("updated_utc"),
                        "history": (ctl.get("history") or [])[-5:]},
            "errors": errors}


# ---------------------------------------------------------------- page
PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>vestbot supervision</title>
<style>
:root{color-scheme:dark;--page:#0b0b0b;--surf:#191919;--surf2:#222;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;
--axis:#474747;--line:rgba(255,255,255,.10);--blue:#338ced;--up:#53c556;--down:#eb6263;--good:#0aac23;--warn:#fbb315;--crit:#dc3c3d}
*{box-sizing:border-box}body{margin:0;background:var(--page);color:var(--ink);font:14px/1.4 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{position:sticky;top:0;z-index:5;background:rgba(11,11,11,.94);border-bottom:1px solid var(--line);padding:10px 16px;
display:flex;flex-wrap:wrap;gap:8px 22px;align-items:center}
header h1{font-size:17px;margin:0 6px 0 0}.paper{font-size:11px;padding:2px 7px;border:1px solid var(--warn);color:var(--warn);border-radius:10px;margin-left:6px}
.kv{color:var(--ink2);font-size:13px}.kv b{color:var(--ink);font-weight:600}
main{padding:14px 16px 40px;max-width:1700px;margin:0 auto}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,640px),1fr));gap:14px}
.card{background:var(--surf);border:1px solid var(--line);border-radius:10px;padding:14px;min-width:0}
.card h2{font-size:16px;margin:0;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.sub{color:var(--ink2);font-size:12.5px;margin:4px 0 10px}
.badge{font-size:11px;font-weight:700;letter-spacing:.03em;padding:2px 8px;border-radius:10px;white-space:nowrap}
.b-run{background:rgba(10,172,35,.18);color:var(--up)}.b-down{background:rgba(220,60,61,.2);color:var(--down)}
.b-pause{background:rgba(251,179,21,.18);color:var(--warn)}.b-halt{background:var(--crit);color:#fff}
.stats{display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:8px;margin:8px 0}
.stat{background:var(--surf2);border-radius:8px;padding:7px 9px}.stat .l{color:var(--ink2);font-size:11.5px}.stat .v{font-size:16px;font-weight:600;font-variant-numeric:tabular-nums}
.stat .s{color:var(--ink2);font-size:11px}
.pos{color:var(--up)}.neg{color:var(--down)}.mut{color:var(--ink2)}
.bar{height:8px;background:var(--grid);border-radius:4px;overflow:hidden;margin-top:5px}.bar>i{display:block;height:100%;border-radius:4px}
table{width:100%;border-collapse:collapse;font-size:12.5px;font-variant-numeric:tabular-nums}
th{color:var(--ink2);font-weight:500;text-align:left;border-bottom:1px solid var(--grid);padding:4px 6px;white-space:nowrap}
td{border-bottom:1px solid #242424;padding:4px 6px;white-space:nowrap}td.wrap{white-space:normal;min-width:160px}
.tw{overflow-x:auto;margin-top:4px}h3{font-size:13px;color:var(--ink2);font-weight:600;margin:14px 0 2px;text-transform:uppercase;letter-spacing:.04em}
.spark{position:relative;margin-top:6px}.spark svg{display:block;width:100%;height:96px}
.tip{position:absolute;top:0;pointer-events:none;background:#000;border:1px solid var(--line);border-radius:6px;padding:3px 7px;font-size:11.5px;display:none;white-space:nowrap}
button{font:inherit;font-size:13px;border-radius:7px;border:1px solid var(--line);padding:6px 12px;cursor:pointer;background:var(--surf2);color:var(--ink)}
button.pause{border-color:var(--warn);color:var(--warn)}button.resume{border-color:var(--good);color:var(--up)}button:disabled{opacity:.5;cursor:wait}
.ctl{margin-left:auto;display:flex;align-items:center;gap:8px}.note{font-size:11.5px;color:var(--ink2)}
.banner{border-radius:8px;padding:8px 10px;margin:8px 0;font-size:13px}.banner.pause{background:rgba(251,179,21,.12);color:var(--warn)}
.banner.halt{background:rgba(220,60,61,.18);color:#ff9d9d}.banner.err{background:rgba(220,60,61,.12);color:var(--down)}
pre{background:#111;border:1px solid var(--line);border-radius:8px;padding:10px;font:12px/1.45 ui-monospace,Consolas,monospace;overflow-x:auto;margin:6px 0 0;white-space:pre}
.wide{margin-top:14px}.px b{font-size:15px}.empty{color:var(--ink2);font-size:12.5px;padding:4px 0}
.snap{background:rgba(51,140,237,.14);color:#9cc8f7;border-radius:8px;padding:8px 12px;margin-bottom:12px;font-size:13px}
details summary{cursor:pointer;color:var(--ink2);font-size:12.5px}
@media (max-width:560px){header{padding:8px 10px}main{padding:10px}.card{padding:11px}.stat .v{font-size:15px}}
</style></head><body>
<header>
  <h1>vestbot<span class="paper">PAPER</span></h1>
  <span class="kv">time <b id="h-time">-</b></span>
  <span class="kv">supervisor <b id="h-sup">-</b></span>
  <span class="kv">last checkpoint <b id="h-cp">-</b></span>
  <span class="kv px" id="h-px"></span>
  <span class="kv" id="h-upd"></span>
</header>
<main>
  <div id="snapnote"></div>
  <div class="grid" id="bots"></div>
  <section class="card wide"><h2>COMBO account <span class="note">(all evidence-backed strategies together in one $5k account at the safe size; virtual, re-weights the source bots' trades - brain F51/F52)</span></h2>
    <div class="tw" id="combo"></div></section>
  <section class="card wide"><h2>Recycling ledger</h2>
    <div class="sub">Simulated account-recycling: a <b>claim</b> pays out 95% of profit and starts a fresh account; a <b>buy</b> is an account purchase after a floor breach. NET = claims &minus; purchases + realized on the current account.</div>
    <div class="tw" id="ledger"></div></section>
  <section class="card wide"><h2>Supervisor log <span class="note">(last 30 lines of state/supervisor.log)</span></h2><pre id="log"></pre></section>
  <section class="card wide"><h2>Signal tickets <span class="note">(latest of data/signals.log, newest last)</span></h2><pre id="tickets"></pre></section>
</main>
<script>
const SNAP = window.__STATE__ || null;
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num = (x, d=2) => (x==null || isNaN(x)) ? "-" : Number(x).toLocaleString("en-US",{minimumFractionDigits:d,maximumFractionDigits:d});
const usd = (x, d=2) => x==null ? "-" : (x<0?"-$":"$") + num(Math.abs(x), d);
const sgn = (x, d=2) => x==null ? "-" : (x>0?"+":x<0?"-":"") + "$" + num(Math.abs(x), d);
const cls = x => x>0 ? "pos" : x<0 ? "neg" : "";
const px = x => x==null ? "-" : Math.abs(x) < 10 ? num(x, 5) : num(x, 2);
const hm = s => s ? s.slice(5, 16) : "-";
const r2 = x => x==null ? "-" : (x>0?"+":"") + num(x, 2) + "R";

function spark(b) {
  const pts = b.spark || [];
  if (pts.length < 2) return '<div class="empty">equity curve appears after a few minutes of running</div>';
  const W = 600, H = 96, P = 6;
  const ys = pts.map(p => p[1]);
  let lo = Math.min(...ys), hi = Math.max(...ys);
  // keep the start-balance reference in view when it is near the data; show the floor only when it is close
  if (b.balance != null && b.balance >= lo - (hi - lo) * 2 - 1 && b.balance <= hi + (hi - lo) * 2 + 1) { lo = Math.min(lo, b.balance); hi = Math.max(hi, b.balance); }
  const showFloor = b.floor != null && b.floor >= lo - (hi - lo) * 0.5;
  if (showFloor) lo = Math.min(lo, b.floor);
  if (hi - lo < 1) { hi += 0.5; lo -= 0.5; }
  const t0 = pts[0][0], t1 = pts[pts.length-1][0] || t0 + 1;
  const X = t => P + (W - 2*P) * (t - t0) / Math.max(1, t1 - t0), Y = v => P + (H - 2*P) * (hi - v) / (hi - lo);
  const d = pts.map((p, i) => (i ? "L" : "M") + X(p[0]).toFixed(1) + " " + Y(p[1]).toFixed(1)).join("");
  const hl = (v, c) => (v==null || v < lo || v > hi) ? "" : `<line x1="0" x2="${W}" y1="${Y(v).toFixed(1)}" y2="${Y(v).toFixed(1)}" stroke="${c}" stroke-width="1" stroke-dasharray="4 4" vector-effect="non-scaling-stroke"/>`;
  const hrs = (t1 - t0) / 3600000;
  return `<div class="spark" data-bot="${esc(b.name)}"><svg viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="equity curve">
    ${hl(b.balance, "#6a6a6a")}${showFloor ? hl(b.floor, "#dc3c3d") : ""}
    <path d="${d}" fill="none" stroke="#338ced" stroke-width="2" vector-effect="non-scaling-stroke" stroke-linejoin="round"/>
    <line class="xh" x1="0" x2="0" y1="0" y2="${H}" stroke="#9c9c9c" stroke-width="1" vector-effect="non-scaling-stroke" style="display:none"/>
    </svg><div class="tip"></div><div class="note">equity, last ${hrs >= 1 ? num(hrs, 1) + " h" : Math.round(hrs * 60) + " min"} &middot; low ${usd(Math.min(...ys))} &middot; high ${usd(Math.max(...ys))} &middot; <span style="color:#9c9c9c">- - start ${usd(b.balance, 0)}</span>${showFloor ? ` &middot; <span class="neg">- - floor ${usd(b.floor, 0)}</span>` : ` &middot; floor ${usd(b.floor, 0)} (off-scale)`}</div></div>`;
}
function hookSparks(state) {
  document.querySelectorAll(".spark").forEach(el => {
    const b = state.bots.find(x => x.name === el.dataset.bot); if (!b) return;
    const pts = b.spark, svg = el.querySelector("svg"), tip = el.querySelector(".tip"), xh = el.querySelector(".xh");
    const t0 = pts[0][0], t1 = pts[pts.length-1][0];
    el.onmousemove = e => {
      const r = svg.getBoundingClientRect(), f = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
      const t = t0 + f * (t1 - t0); let k = 0, best = Infinity;
      pts.forEach((p, i) => { const dd = Math.abs(p[0] - t); if (dd < best) { best = dd; k = i; } });
      const xv = 6 + (588) * (pts[k][0] - t0) / Math.max(1, t1 - t0);
      xh.setAttribute("x1", xv); xh.setAttribute("x2", xv); xh.style.display = "";
      tip.style.display = "block"; tip.textContent = new Date(pts[k][0]).toISOString().slice(5, 16).replace("T", " ") + " UTC  " + usd(pts[k][1]);
      tip.style.left = Math.min(r.width - tip.offsetWidth, Math.max(0, e.clientX - r.left + 10)) + "px";
    };
    el.onmouseleave = () => { tip.style.display = "none"; xh.style.display = "none"; };
  });
}
function stat(l, v, s="", c="") { return `<div class="stat"><div class="l">${l}</div><div class="v ${c}">${v}</div>${s ? `<div class="s">${s}</div>` : ""}</div>`; }
function table(cols, rows, empty) {
  if (!rows || !rows.length) return `<div class="empty">${empty}</div>`;
  return `<div class="tw"><table><thead><tr>${cols.map(c => `<th>${c}</th>`).join("")}</tr></thead><tbody>${rows.map(r => `<tr>${r.join("")}</tr>`).join("")}</tbody></table></div>`;
}
const td = (v, c="") => `<td class="${c}">${v}</td>`;

function card(b, nowMs) {
  const badges = [];
  if (b.halted) badges.push('<span class="badge b-halt">HALTED</span>');
  badges.push(b.running ? '<span class="badge b-run">RUNNING</span>' : '<span class="badge b-down">NOT RUNNING</span>');
  if (b.paused) badges.push('<span class="badge b-pause">PAUSED</span>');
  const rk = b.risk || {};
  const settings = [`strategy <b>${esc(b.strategy)}</b>${b.both_sides ? " (long+short)" : ""}`,
    rk.balance!=null ? `account ${usd(rk.balance, 0)}` : "", rk.risk_pct!=null ? `risk ${num(rk.risk_pct, 2)}% = ${usd(rk.risk_usd, 0)}/trade` : "",
    rk.dd_pct!=null ? `max DD ${num(rk.dd_pct, 1)}% (floor ${usd(rk.floor, 0)})` : "",
    rk.cluster_cap!=null ? `max open ${rk.cluster_cap ? rk.cluster_cap : "no cap"}` : "",
    rk.daily_stop_pct ? `daily stop ${rk.daily_stop_pct}%` : "",
    b.recycle ? `recycles: claim at +${usd(b.claim_at, 0)}, account fee ${usd(b.fee, 0)}` : "no recycling"].filter(Boolean).join(" &middot; ");
  const ctl = SNAP ? "" : `<div class="ctl">${b.paused
      ? `<button class="resume" data-bot="${esc(b.name)}" data-act="resume">Resume entries</button>`
      : `<button class="pause" data-bot="${esc(b.name)}" data-act="pause">Pause entries</button>`}</div>`;
  let h = `<div class="card"><h2>${esc(b.name)} ${badges.join(" ")}${ctl}</h2><div class="sub">${settings}<br><span class="mut">${esc(b.db)}${b.pids && b.pids.length ? " &middot; pid " + b.pids.join(",") : ""}${b.last_update_utc ? " &middot; last equity row " + esc(b.last_update_utc) + " UTC (" + b.last_update_age_s + "s ago)" : ""}</span></div>`;
  if (b.paused) h += `<div class="banner pause">PAUSED: no new entries (signals are logged as blocked). Open trades are still managed to their stop / target / time exit.</div>`;
  if (b.halted) h += `<div class="banner halt">HALTED: ${esc(b.halted)}${b.recycle ? " &mdash; the supervisor recycles this account (ledger buy) within a minute." : ""}</div>`;
  if (b.error) h += `<div class="banner err">${esc(b.error)}</div>`;
  if (b.equity == null) return h + "</div>";
  const fr = b.room_frac ?? 0, barc = fr > 0.5 ? "var(--good)" : fr > 0.25 ? "var(--warn)" : "var(--crit)";
  const wr = b.win_pct==null ? "-" : num(b.win_pct, 0) + "%";
  h += `<div class="stats">
    ${stat("Equity", usd(b.equity), `start ${usd(b.balance, 0)}`)}
    ${stat("Open P&L", sgn(b.upnl), (b.open||[]).length + " open &middot; " + esc(b.upnl_src), cls(b.upnl))}
    <div class="stat"><div class="l">Room to floor</div><div class="v">${usd(b.room)}</div><div class="bar" title="${num(fr*100,0)}% of the drawdown allowance left"><i style="width:${(fr*100).toFixed(1)}%;background:${barc}"></i></div></div>
    ${stat("Realized", sgn(b.realized), "this account", cls(b.realized))}
    ${stat("Today (UTC)", sgn(b.today), `realized ${sgn(b.today_realized)} &middot; ${b.today_trades} closed`, cls(b.today))}
    ${stat("Trades", b.trades, `${b.wins} wins &middot; ${wr}`)}
    ${stat("Avg R", r2(b.avg_r), `sum ${r2(b.sum_r)}`, cls(b.avg_r))}
  </div>${spark(b)}`;
  h += `<h3>Open positions</h3>` + table(["symbol","side","qty","entry","mark","stop","target","P&L","opened (UTC)","held / max"],
    (b.open||[]).map(t => [td(esc(t.symbol)), td(t.side_txt, t.side>0?"pos":"neg"), td(num(t.qty, 4)), td(px(t.entry)), td(px(t.mark)), td(px(t.stop)), td(px(t.target)),
      td(t.upnl==null ? "-" : sgn(t.upnl) + (t.r_now!=null ? " (" + r2(t.r_now) + ")" : ""), cls(t.upnl)), td(hm(t.opened_utc)),
      td(`${num(t.held_min,0)} / ${t.max_minutes} min`, t.held_min > 0.9*t.max_minutes ? "neg" : "")]), "no open positions");
  h += `<h3>Last 10 signals</h3>` + table(["time (UTC)","symbol","side","entry~","stop","status / note"],
    (b.signals||[]).map(s => [td(hm(s.time_utc)), td(esc(s.symbol)), td(s.side_txt, s.side>0?"pos":"neg"), td(px(s.est_entry)), td(px(s.stop)),
      td(s.status === "taken" ? '<span class="pos">taken</span>' : `<span class="${/paused/.test(s.note||"") ? "neg" : "mut"}">${esc(s.status)}: ${esc(s.note)}</span>`, "wrap")]), "no signals yet");
  h += `<h3>Last 10 closed trades</h3>` + table(["closed (UTC)","symbol","side","entry","exit","reason","P&L","R"],
    (b.closed||[]).map(t => [td(hm(t.time_utc)), td(esc(t.symbol)), td(t.side_txt, t.side>0?"pos":"neg"), td(px(t.entry)), td(px(t.exit)), td(esc(t.exit_reason)),
      td(sgn(t.pnl), cls(t.pnl)), td(r2(t.r), cls(t.r))]), "no closed trades yet");
  if (b.last_event) h += `<details><summary>last engine event</summary><div class="note">${esc(b.last_event.time_utc)} [${esc(b.last_event.kind)}] ${esc(b.last_event.msg)}</div></details>`;
  return h + "</div>";
}

function render(s) {
  $("h-time").textContent = s.now_utc;
  $("h-sup").innerHTML = s.supervisor.running ? '<span class="pos">running</span>' : '<span class="neg">NOT running</span>';
  $("h-cp").textContent = s.supervisor.last_checkpoint || "-";
  const p = s.prices || {}, sy = p.symbols || {};
  $("h-px").innerHTML = Object.keys(sy).map(k => `${k.replace("-PERP","")} <b>${num(sy[k].mark, 2)}</b>${sy[k].chg_pct!=null ? ` <span class="${cls(sy[k].chg_pct)}">${sy[k].chg_pct>0?"+":""}${num(sy[k].chg_pct,2)}%</span>` : ""}`).join(" &nbsp; ")
    + (p.error ? ` <span class="neg" title="${esc(p.error)}">(price feed error${p.age_s!=null ? ", " + Math.round(p.age_s) + "s old" : ""})</span>` : "");
  $("bots").innerHTML = s.bots.map(b => card(b, s.now_ms)).join("");
  const C = s.combo || {};
  if (C.updated_utc) {
    const rows = Object.entries(C.streams || {}).map(([k, v]) => [k, (C.weights||{})[k], v.n_closed, v.n_open, (v.realized||0).toFixed(2), (v.open||0).toFixed(2)]);
    $("combo").innerHTML = `<div class="sub">equity <b>$${(C.equity||0).toFixed(2)}</b> &middot; P&amp;L $${(C.pnl||0).toFixed(2)} &middot; room to floor $${(C.room||0).toFixed(2)} &middot; account #${C.acct_no} &middot; claims $${(C.claims||0).toFixed(2)} (${C.n_claims}) &middot; breaches ${C.n_breaches} &middot; ledger net $${(C.net||0).toFixed(2)} &middot; scale ${C.scale} &middot; updated ${esc(C.updated_utc)} UTC</div>` +
      table(["stream","weight","closed","open","realized $","open $"], rows, "no trades yet");
  } else { $("combo").innerHTML = "combo not started yet (the supervisor writes state/combo.json)"; }
  const L = s.ledger || {totals:{}, rows:[]};
  let lh = table(["bot","claims","account purchases","realized (current acct)","NET"],
    Object.entries(L.totals).map(([k, t]) => [td(esc(k)), td(`${t.n_claims} &middot; ${sgn(t.claims)}`, cls(t.claims)),
      td(`${t.n_buys} &middot; ${sgn(t.buys)}`, cls(t.buys)), td(sgn(t.realized), cls(t.realized)), td(`<b>${sgn(t.net)}</b>`, cls(t.net))]), "no bots");
  lh += `<h3>Last 20 ledger rows</h3>` + table(["time (UTC)","bot","event","amount","note"],
    (L.rows||[]).map(r => [td(esc(r.time_utc)), td(esc(r.bot)), td(esc(r.event), r.event==="claim"?"pos":"neg"), td(sgn(parseFloat(r.amount_usd)), cls(parseFloat(r.amount_usd))), td(esc(r.note), "wrap")]),
    "no claims or account purchases yet (state/ledger.csv)");
  $("ledger").innerHTML = lh;
  $("log").textContent = (s.log||[]).join("\n") || "(empty)";
  $("tickets").textContent = (s.tickets||[]).join("\n") || "(no signal tickets yet)";
  hookSparks(s);
}

function banner(msg) {
  let b = document.getElementById("errbanner");
  if (!b) { b = document.createElement("div"); b.id = "errbanner";
    b.style.cssText = "background:#5a1d1d;color:#fff;padding:10px 16px;margin:10px 16px;border-radius:8px;font:13px monospace;white-space:pre-wrap";
    document.body.insertBefore(b, document.body.children[1] || null); }
  b.style.display = msg ? "block" : "none"; b.textContent = msg || "";
}
async function poll() {
  try {
    const r = await fetch("/api/state", {cache: "no-store"});
    const txt = await r.text();
    if (!r.ok) throw new Error("HTTP " + r.status + " " + txt.slice(0, 400));
    const s = JSON.parse(txt);
    const errs = Object.entries(s.errors || {}).map(([k, v]) => k + ": " + v);
    (s.bots || []).forEach(b => { if (b.error) errs.push(b.name + ": " + b.error); });
    banner(errs.length ? "Problems (send this to Claude):\n" + errs.join("\n") : "");
    try { render(s); } catch (re) { banner("Page render error (send this to Claude): " + re.message); throw re; }
    $("h-upd").innerHTML = '<span class="mut">updated ' + new Date().toLocaleTimeString() + "</span>";
  } catch (e) { $("h-upd").innerHTML = '<span class="neg">error</span>';
    if (!document.getElementById("errbanner") || document.getElementById("errbanner").style.display === "none")
      banner("Dashboard error (send this to Claude): " + e.message); }
}
document.addEventListener("click", async e => {
  const btn = e.target.closest("button[data-act]"); if (!btn) return;
  const bot = btn.dataset.bot, act = btn.dataset.act;
  const msg = act === "pause"
    ? `Pause ${bot}?\n\nIt will take NO NEW ENTRIES (signals are logged as blocked).\nOpen trades are still managed to their stop / target / time exit.`
    : `Resume ${bot}?\n\nIt will take new entries again from the next signal.`;
  if (!confirm(msg)) return;
  btn.disabled = true;
  try {
    const r = await fetch("/api/control", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({bot, action: act})});
    const j = await r.json(); if (!r.ok) alert("Failed: " + (j.error || r.status));
  } catch (err) { alert("Failed: " + err.message); }
  poll();
});
if (SNAP) {
  $("snapnote").innerHTML = `<div class="snap">Static snapshot written by the supervisor at ${esc(SNAP.now_utc)}. It does not update; for the live view with pause/resume open http://localhost:8050 while run_bots.bat is running.</div>`;
  render(SNAP);
} else { poll(); setInterval(poll, 5000); }
</script></body></html>
"""


def page_html(state: dict | None = None) -> str:
    if state is None:
        return PAGE
    blob = json.dumps(state, separators=(",", ":"), default=str).replace("</", "<\\/").replace("<!--", "<\\!--")
    return PAGE.replace("<script>\nconst SNAP", f"<script>window.__STATE__={blob};</script>\n<script>\nconst SNAP", 1)


def render_snapshot(path: Path | str = STATE / "dashboard.html") -> Path:
    """Write the page with the current state embedded (no polling, controls hidden). Atomic replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    html = page_html(build_state())
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(html, encoding="utf-8")
    os.replace(tmp, path)
    return path


# ---------------------------------------------------------------- server
class Handler(BaseHTTPRequestHandler):
    server_version = "vestbot-dashboard/1"

    def log_message(self, fmt, *args):  # quiet: the supervisor log should stay readable
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj):
        self._send(code, json.dumps(obj, default=str).encode(), "application/json")

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        try:
            if path in ("/", "/index.html"):
                self._send(200, PAGE.encode(), "text/html; charset=utf-8")
            elif path == "/api/state":
                self._json(200, build_state())
            else:
                self._json(404, {"error": "not found"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            self._json(500, {"error": f"{type(e).__name__}: {e}"})

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/api/control":
            return self._json(404, {"error": "not found"})
        # CSRF guard: JSON only (cross-site forms cannot send it without CORS preflight, which we never grant)
        # and, when the browser sends an Origin, it must be this server.
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._json(415, {"error": "Content-Type must be application/json"})
        origin = self.headers.get("Origin")
        if origin and origin.split("://", 1)[-1] != (self.headers.get("Host") or ""):
            return self._json(403, {"error": "cross-origin request refused"})
        try:
            n = min(int(self.headers.get("Content-Length") or 0), 10_000)
            req = json.loads(self.rfile.read(n) or b"{}")
            name, action = req.get("bot"), req.get("action")
        except (ValueError, AttributeError):
            return self._json(400, {"error": "bad JSON"})
        bot = next((b for b in sup().BOTS if b["name"] == name), None)
        if bot is None or action not in ("pause", "resume"):
            return self._json(400, {"error": "need {\"bot\": <known bot name>, \"action\": \"pause\"|\"resume\"}"})
        try:
            ctl = set_paused(bot["db"], action == "pause", who=f"dashboard {self.client_address[0]}")
        except OSError as e:
            return self._json(500, {"error": f"could not write control.json: {e}"})
        print(time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
              f"dashboard: {action} {name} ({bot['db']})", flush=True)
        self._json(200, {"ok": True, "bot": name, "action": action, "paused": ctl["paused"]})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows SO_REUSEADDR lets a second process bind a port that is already in use; never set it there.
    allow_reuse_address = sys.platform != "win32"


def port_busy(host: str, port: int) -> bool:
    probe = "127.0.0.1" if host in ("", "0.0.0.0") else host
    try:
        with socket.create_connection((probe, port), timeout=1):
            return True
    except OSError:
        return False


def make_server(host: str = "127.0.0.1", port: int = 8050) -> Server | None:
    """A bound server, or None when the port is already taken (e.g. another dashboard instance)."""
    if port_busy(host, port):
        return None
    try:
        return Server((host, port), Handler)
    except OSError:
        return None


def serve_in_thread(host: str = "127.0.0.1", port: int = 8050) -> Server | None:
    srv = make_server(host, port)
    if srv is not None:
        threading.Thread(target=srv.serve_forever, name="dashboard", daemon=True).start()
    return srv


def main(argv=None):
    ap = argparse.ArgumentParser(description="vestbot supervision dashboard")
    ap.add_argument("--host", default="127.0.0.1", help="0.0.0.0 to reach it from your phone on the same Wi-Fi")
    ap.add_argument("--port", type=int, default=8050)
    ap.add_argument("--snapshot", metavar="PATH", help="write a static snapshot HTML to PATH and exit")
    a = ap.parse_args(argv)
    if a.snapshot:
        print(render_snapshot(a.snapshot))
        return
    srv = make_server(a.host, a.port)
    if srv is None:
        raise SystemExit(f"port {a.port} is busy (dashboard already running? open http://localhost:{a.port})")
    print(f"vestbot dashboard on http://{'localhost' if a.host in ('127.0.0.1', '0.0.0.0') else a.host}:{a.port}"
          " (Ctrl-C to stop)", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
