"""WICK-FLUSH paper bot (brain F35) - live on Vest, paper + signal mode only (never sends orders).

Rules (as tested positive for 8x longs, limit at zone bottom, 2R + pressure exit):
  zones   prior-12h swing low (>= 60 min old, untouched since) + previous UTC day's top-3 HVNs, +-0.15%
  flush   price came from above the zone (15 bars ago) into it; the 15-min drop >= 8x the typical
          15-min move (median of the prior day); 15-min net aggressor flow <= -2x its median
          (until there is a day of live flow history: just negative)
  order   after the flush bar CLOSES: limit BUY at the zone bottom, valid 20 bars (printed as a ticket)
  fill    only when a LATER bar trades down to it; if that bar also reaches the stop -> loss
  manage  stop 0.4% below the fill, target 2R, exit at the next bar if 'opposite pressure'
          (1m net flow <= -6x its 6h median and close < previous low), max 6h
  account static floor (default 4%), fixed $ risk per trade (default 1%), one position per coin
Aggressor flow = Vest public trades stream (side = aggressor), stored per minute in the db.
Database schema matches vestbot/paper.py so the supervisor and dashboard read it unchanged.
Run: python -m vestbot.wickbot [--db data/paper_wick.db] [--balance 5000] [--risk 2] [--dd 4]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import vest

ROOT = Path(__file__).resolve().parent.parent
SYMS = ["BTC-PERP", "ETH-PERP"]
ZW, MOVE_K, FLUSH_K, WAIT, STOP_FRAC, TARGET_R, PRESS_K, HOLD = 0.0015, 8.0, 2.0, 20, 0.004, 2.0, 6.0, 360
TAKER, HALF_SPREAD, STOP_SLIP = 0.0001, 0.00005, 0.0003
SIGNALS_LOG = ROOT / "data" / "signals.log"

SCHEMA = """
CREATE TABLE IF NOT EXISTS signals(id INTEGER PRIMARY KEY, ts_ms INT, symbol TEXT, key TEXT UNIQUE,
  side INT, stop REAL, target REAL, max_minutes INT, reason TEXT, est_entry REAL, size REAL,
  status TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS trades(id INTEGER PRIMARY KEY, symbol TEXT, side INT, qty REAL,
  entry REAL, stop REAL, target REAL, opened_ms INT, max_minutes INT, entry_fee REAL,
  signal_key TEXT, status TEXT, exit REAL, exit_ms INT, exit_reason TEXT, exit_fee REAL,
  pnl REAL, r REAL);
CREATE TABLE IF NOT EXISTS equity(ts_ms INT, equity REAL, cash REAL, upnl REAL, n_open INT,
  floor REAL, day_pnl REAL);
CREATE TABLE IF NOT EXISTS events(ts_ms INT, kind TEXT, msg TEXT);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS flow(symbol TEXT, minute_ms INT, buy REAL, sell REAL, PRIMARY KEY(symbol, minute_ms));
"""


def _utc(ms):
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(ms / 1000))


class Store:
    def __init__(self, path: Path):
        self.c = sqlite3.connect(path, timeout=10, check_same_thread=False)
        self.c.row_factory = sqlite3.Row
        self.c.executescript(SCHEMA)
        self.c.commit()

    def x(self, sql, args=()):
        cur = self.c.execute(sql, args)
        self.c.commit()
        return cur

    def q(self, sql, args=()):
        return self.c.execute(sql, args).fetchall()

    def meta(self, k, default=None):
        r = self.q("SELECT v FROM meta WHERE k=?", (k,))
        return json.loads(r[0]["v"]) if r else default

    def set_meta(self, k, v):
        self.x("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, json.dumps(v)))


class Bot:
    def __init__(self, db: Path, balance: float, risk_pct: float, dd_pct: float):
        self.s = Store(db)
        self.cfg = {"balance": balance, "risk_pct": risk_pct, "dd_pct": dd_pct, "daily_stop_pct": 0.0,
                    "cluster_cap": 0}
        self.s.set_meta("risk", self.cfg)  # same keys as risk.RiskCfg so `vest paper status` works
        self.s.set_meta("strategy", "wick_flush (F35): 8x flush, limit at zone bottom, 2R + pressure exit")
        self.floor = balance * (1 - dd_pct / 100)
        self.risk_usd = balance * risk_pct / 100
        mk = pd.read_csv(ROOT / "data" / "vest_markets.csv").set_index("symbol")
        self.dec = {s: int(mk.loc[s, "size_dec"]) for s in SYMS}
        self.bars, self.pend, self.last_closed = {}, {}, {}
        for s in SYMS:
            h = vest.klines_history(s, "1m", start_ms=int((time.time() - 2.2 * 86400) * 1000))
            h.index = pd.to_datetime(h["ts"], unit="ms", utc=True)
            self.bars[s] = h[["o", "h", "l", "c", "v"]].copy()
            self.last_closed[s] = int(h["ts"].iloc[-1])
            self.pend[s] = {}
        self.orders: dict[str, dict] = {}     # symbol -> resting limit order
        self.log(int(time.time() * 1000), "start",
                 f"wick-flush paper bot on {SYMS} | balance {balance:,.0f} floor {self.floor:,.0f} | "
                 f"risk/trade ${self.risk_usd:,.0f} | resumed {len(self.open_trades())} open")

    # ---------------- persistence helpers
    def log(self, ts, kind, msg, loud=False):
        self.s.x("INSERT INTO events VALUES(?,?,?)", (ts, kind, msg))
        print(f"{_utc(ts)} [{kind}] {msg}" if loud or kind in ("start", "signal", "fill", "exit", "HALT", "cancel")
              else f"{_utc(ts)} {msg}", flush=True)

    def open_trades(self):
        return [dict(r) for r in self.s.q("SELECT * FROM trades WHERE status='open'")]

    def realized(self):
        return self.s.q("SELECT COALESCE(SUM(pnl),0) s FROM trades WHERE status='closed'")[0]["s"]

    def halted(self):
        return self.s.meta("halted")

    # ---------------- flow
    def flow_series(self, sym):
        rows = self.s.q("SELECT minute_ms, buy, sell FROM flow WHERE symbol=? AND minute_ms>=? ORDER BY minute_ms",
                        (sym, int((time.time() - 1.5 * 86400) * 1000)))
        if not rows:
            return pd.Series(dtype=float)
        f = pd.DataFrame(rows, columns=["m", "b", "s"])
        idx = pd.to_datetime(f["m"], unit="ms", utc=True)
        return pd.Series((f["b"] - f["s"]).to_numpy(), index=idx)

    def on_trades(self, sym, items):
        for t in items:
            m = int(t.get("time", 0)) // 60000 * 60000
            q = float(t.get("qty") or 0)
            b = self.pend[sym].setdefault(m, [0.0, 0.0])
            b[0 if str(t.get("side", "")).lower().startswith("b") else 1] += q

    # ---------------- bar close
    def on_kline(self, sym, d):
        prev = d.get("previous")
        if not prev or int(prev[0]) <= self.last_closed[sym]:
            return
        t = int(prev[0])
        self.last_closed[sym] = t
        bv, sv = self.pend[sym].pop(t, [0.0, 0.0])
        for old in [k for k in self.pend[sym] if k < t]:
            self.pend[sym].pop(old)
        self.s.x("INSERT OR REPLACE INTO flow VALUES(?,?,?,?)", (sym, t, bv, sv))
        row = pd.DataFrame({k: [float(prev[i])] for k, i in (("o", 1), ("h", 2), ("l", 3), ("c", 4), ("v", 5))},
                           index=[pd.to_datetime(t, unit="ms", utc=True)])
        self.bars[sym] = pd.concat([self.bars[sym], row]).iloc[-4000:]
        now = int(time.time() * 1000)
        self.manage(sym, now)
        self.check_order(sym, now)
        if not self.halted():
            self.find_flush(sym, now)
        self.snapshot(now)

    def zones(self, b):
        out = []
        old, rec = b.iloc[-720:-60], b.iloc[-60:-1]
        if len(old) > 300 and rec["l"].min() > old["l"].min():
            out.append((old["l"].min(), "12h low"))
        y = b[b.index.floor("D") == b.index[-1].floor("D") - pd.Timedelta(days=1)]
        if len(y) > 300:
            w = y["c"].median() * 0.001
            tp = (y["h"] + y["l"] + y["c"]) / 3
            prof = y["v"].groupby(np.floor(tp / w)).sum().sort_values(ascending=False)
            out += [((k + 0.5) * w, "HVN") for k in prof.index[:3]]
        return out

    def find_flush(self, sym, now):
        if sym in self.orders or any(t["symbol"] == sym for t in self.open_trades()):
            return  # one resting order / one position per coin (risk per coin is half the default)
        b = self.bars[sym]
        C, L = b["c"].to_numpy(), b["l"].to_numpy()
        if len(C) < 1500:
            return
        typ15 = pd.Series(C[-1455:]).diff(15).abs().median()
        fl = self.flow_series(sym)
        flow15 = fl.iloc[-15:].sum() if len(fl) >= 15 else np.nan
        med15 = fl.rolling(15).sum().abs().iloc[-1440:].median() if len(fl) >= 600 else np.nan
        flow_ok = (np.isfinite(flow15) and flow15 < 0 and (not np.isfinite(med15) or flow15 <= -FLUSH_K * med15))
        for lvl, kind in self.zones(b):
            top = lvl * (1 + ZW)
            move = (C[-16] - L[-1]) / typ15 if typ15 > 0 else 0
            if C[-16] > top and L[-1] <= top and move >= MOVE_K and flow_ok:
                lim = lvl * (1 - ZW)
                stop, = [lim * (1 - STOP_FRAC)]
                tgt = lim + TARGET_R * (lim - stop)
                qty = round(self.risk_usd / (lim - stop), self.dec[sym])
                key = f"{sym}|wick|{b.index[-1]:%Y-%m-%dT%H:%M}"
                exp = now + WAIT * 60000
                self.orders[sym] = dict(key=key, limit=lim, stop=stop, target=tgt, qty=qty, expires=exp, zone=lvl)
                reason = f"8x flush into {kind} {lvl:,.2f} (move {move:.1f}x typical, flow15 {flow15:+.2f})"
                self.s.x("INSERT OR IGNORE INTO signals(ts_ms,symbol,key,side,stop,target,max_minutes,reason,"
                         "est_entry,size,status,note) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                         (now, sym, key, 1, stop, tgt, HOLD, reason, lim, qty, "order resting", ""))
                ticket = (f"{_utc(now)} TICKET {sym}: PLACE LIMIT BUY {qty} @ {lim:,.2f} | SL {stop:,.2f} | "
                          f"TP {tgt:,.2f} (2R) | cancel if unfilled by {_utc(exp)} | exit early on heavy selling | {reason}")
                with open(SIGNALS_LOG, "a", encoding="utf-8") as f:
                    f.write(ticket + "\n")
                self.log(now, "signal", ticket)
                return

    def check_order(self, sym, now):
        o = self.orders.get(sym)
        if not o:
            return
        b = self.bars[sym].iloc[-1]
        if b["l"] <= o["limit"]:
            fill = min(o["limit"], b["o"])  # gap through -> the open
            o["stop"] = fill * (1 - STOP_FRAC)  # stop/target from the actual fill (as in the backtest)
            o["target"] = fill + TARGET_R * (fill - o["stop"])
            self.s.x("INSERT INTO trades(symbol,side,qty,entry,stop,target,opened_ms,max_minutes,entry_fee,"
                     "signal_key,status) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                     (sym, 1, o["qty"], fill, o["stop"], o["target"], now, HOLD, 0.0, o["key"], "open"))
            self.s.x("UPDATE signals SET status='filled' WHERE key=?", (o["key"],))
            self.log(now, "fill", f"{sym} limit BUY filled {o['qty']} @ {fill:,.2f} (SL {o['stop']:,.2f}, TP {o['target']:,.2f})")
            del self.orders[sym]
            if b["l"] <= o["stop"]:  # the fill bar also reached the stop (conservative)
                self.close(self.open_trades()[-1], o["stop"] * (1 - HALF_SPREAD - STOP_SLIP), now, "stop (fill bar)")
        elif now > o["expires"]:
            self.s.x("UPDATE signals SET status='expired' WHERE key=?", (o["key"],))
            self.log(now, "cancel", f"{sym} limit order expired unfilled ({o['limit']:,.2f})")
            del self.orders[sym]

    def manage(self, sym, now):
        b = self.bars[sym]
        last = b.iloc[-1]
        fl = self.flow_series(sym)
        medd = fl.abs().iloc[-361:-1].median() if len(fl) >= 120 else np.nan
        for t in self.open_trades():
            if t["symbol"] != sym or t["opened_ms"] >= now - 30000:
                continue
            if last["l"] <= t["stop"]:
                self.close(t, min(last["o"], t["stop"]) * (1 - HALF_SPREAD - STOP_SLIP), now, "stop")
            elif last["h"] >= t["target"]:
                self.close(t, t["target"], now, "target", fee=0.0)
            elif (np.isfinite(medd) and len(fl) and fl.iloc[-1] <= -PRESS_K * medd and len(b) > 1
                  and last["c"] < b["l"].iloc[-2]):
                self.close(t, last["c"] * (1 - HALF_SPREAD), now, "pressure")
            elif now - t["opened_ms"] >= HOLD * 60000:
                self.close(t, last["c"] * (1 - HALF_SPREAD), now, "time")

    def close(self, t, px, now, why, fee=None):
        fee = TAKER * px * t["qty"] if fee is None else fee
        pnl = (px - t["entry"]) * t["qty"] - fee
        r = pnl / ((t["entry"] - t["stop"]) * t["qty"])
        self.s.x("UPDATE trades SET status='closed', exit=?, exit_ms=?, exit_reason=?, exit_fee=?, pnl=?, r=? WHERE id=?",
                 (px, now, why, fee, pnl, r, t["id"]))
        self.log(now, "exit", f"{t['symbol']} closed @ {px:,.2f} ({why}) pnl {pnl:+,.2f} ({r:+.2f}R)")

    def snapshot(self, now):
        upnl = sum((self.bars[t["symbol"]]["c"].iloc[-1] - t["entry"]) * t["qty"] for t in self.open_trades())
        worst = sum((self.bars[t["symbol"]]["l"].iloc[-1] - t["entry"]) * t["qty"] for t in self.open_trades())
        cash = self.cfg["balance"] + self.realized()
        if cash + worst <= self.floor and not self.halted():
            msg = f"MAX DRAWDOWN FLOOR BREACHED: equity {cash + worst:,.2f} <= floor {self.floor:,.2f}"
            self.s.set_meta("halted", msg)
            self.log(now, "HALT", msg + " -- ALL TRADING HALTED", loud=True)
            for t in self.open_trades():
                self.close(t, self.bars[t["symbol"]]["c"].iloc[-1], now, "halt")
            self.orders.clear()
        day0 = int(pd.Timestamp(now, unit="ms", tz="UTC").floor("D").timestamp() * 1000)
        dp = self.s.q("SELECT COALESCE(SUM(pnl),0) s FROM trades WHERE status='closed' AND exit_ms>=?", (day0,))[0]["s"]
        self.s.x("INSERT INTO equity VALUES(?,?,?,?,?,?,?)",
                 (now, cash + upnl, cash, upnl, len(self.open_trades()), self.floor, dp))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/paper_wick.db")
    ap.add_argument("--balance", type=float, default=5000)
    ap.add_argument("--risk", type=float, default=1.0, help="%% of starting balance per trade (one position per coin)")
    ap.add_argument("--dd", type=float, default=4.0)
    ap.add_argument("--minutes", type=float, default=None)
    a = ap.parse_args()
    bot = Bot(ROOT / a.db, a.balance, a.risk, a.dd)

    def on(ch, d, ts):
        sym, kind = ch.split("@", 1)
        if sym not in SYMS:
            return
        if kind.startswith("trades"):
            bot.on_trades(sym, d if isinstance(d, list) else d.get("trades", [d]))
        elif kind.startswith("kline"):
            try:
                bot.on_kline(sym, d)
            except Exception as e:  # keep running; log
                bot.log(int(time.time() * 1000), "error", f"{type(e).__name__}: {e}", loud=True)

    chans = [f"{s}@trades_batch" for s in SYMS] + [f"{s}@kline_1m" for s in SYMS]
    stop_after = a.minutes * 60 if a.minutes else None
    t0 = time.time()
    while stop_after is None or time.time() - t0 < stop_after:
        try:
            asyncio.run(vest.stream(chans, on, stop_after=None if stop_after is None else stop_after - (time.time() - t0)))
        except Exception as e:  # reconnect
            bot.log(int(time.time() * 1000), "ws", f"disconnected ({type(e).__name__}); reconnecting in 5s", loud=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
