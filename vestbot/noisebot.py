"""NOISE-AREA momentum paper bot (brain F48) - Zarattini, Aziz & Barbon (2024) 'Beat the Market'.
Paper mode only (never sends orders). Two profiles, each exactly as backtested in research_pro.py:

  crypto  (default) BTC/ETH, session = the UTC day 00:00-23:59, checks every 60 min from 01:00
  ndx     NDX-USD-PERP (NQ), session = 09:30-15:59 New York, checks every 30 min from 10:00
          (the paper's own spec; the band uses the previous 14 SESSIONS)

Rules:
  band     sigma(m) = mean over the previous 14 sessions of |close(m)/open - 1| at the same minute m
           of the session; UB = max(O, PC) * (1 + sigma(m)); LB = min(O, PC) * (1 - sigma(m))
           (O = session open, PC = previous session's last close)
  checks   long: exit if close < max(UB, VWAP); short: exit if close > min(LB, VWAP)
           flat: long if close > UB, short if close < LB (VWAP of the session so far)
  end      flat at the session's last bar close (late close if the bot was down)
  safety   hard stop 4% from entry, checked every minute (not in the backtest; rarely triggers)
  size     fixed notional = lev x starting balance per position, one position per symbol
  fills    bar close +/- (half spread + slippage), taker fee per side (profile costs)
R unit: a 1% move on the position's notional (stop column = entry -/+ 1%, for display only).
Run: python -m vestbot.noisebot [--profile crypto|ndx] [--db ...] [--balance 5000] [--lev 0.5] [--dd 4]
"""
from __future__ import annotations

import argparse
import asyncio
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import vest
from .wickbot import Store, _utc

ROOT = Path(__file__).resolve().parent.parent
PROFILES = {
    "crypto": dict(syms=["BTC-PERP", "ETH-PERP"], tz="UTC", start=0, n=1440, check=60, first=60,
                   taker=0.0001, half_spread=0.00005, slip=0.0001, warm_days=16),
    "ndx": dict(syms=["NDX-USD-PERP"], tz="America/New_York", start=570, n=390, check=30, first=30,
                taker=0.000025, half_spread=0.00007, slip=0.00005, warm_days=25),
}
# module-level defaults (crypto) kept for vestbot.catchup
SYMS = PROFILES["crypto"]["syms"]
LOOKBACK, CHECK, FIRST, HARD_STOP = 14, 60, 60, 0.04
SIGNALS_LOG = ROOT / "data" / "signals.log"


class Bot:
    def __init__(self, db: Path, balance: float, lev: float, dd_pct: float, profile: str = "crypto"):
        self.p = PROFILES[profile]
        self.profile = profile
        self.syms = self.p["syms"]
        self.s = Store(db)
        self.cfg = {"balance": balance, "risk_pct": lev, "dd_pct": dd_pct, "daily_stop_pct": 0.0, "cluster_cap": 0}
        self.s.set_meta("risk", self.cfg)
        self.s.set_meta("strategy", f"noise_area (F48) profile={profile}: checks every {self.p['check']}m, "
                                    f"VWAP trail, {lev}x notional")
        self.floor = balance * (1 - dd_pct / 100)
        self.notional = balance * lev
        mk = pd.read_csv(ROOT / "data" / "vest_markets.csv").set_index("symbol")
        self.dec = {s: int(mk.loc[s, "size_dec"]) for s in self.syms}
        self.bars, self.last_closed = {}, {}
        for s in self.syms:
            h = vest.klines_history(s, "1m", start_ms=int((time.time() - self.p["warm_days"] * 86400) * 1000))
            h.index = pd.to_datetime(h["ts"], unit="ms", utc=True)
            h = h[~h.index.duplicated()].sort_index()
            self.bars[s] = h[["o", "h", "l", "c", "v"]].copy()
            self.last_closed[s] = int(h["ts"].iloc[-1])
        self.log(int(time.time() * 1000), "start",
                 f"noise-area paper bot ({profile}) on {self.syms} | balance {balance:,.0f} floor {self.floor:,.0f} | "
                 f"notional/position ${self.notional:,.0f} | resumed {len(self.open_trades())} open")

    # ---------------------------------------------------------------- helpers
    def log(self, ts, kind, msg, loud=False):
        self.s.x("INSERT INTO events VALUES(?,?,?)", (ts, kind, msg))
        print(f"{_utc(ts)} [{kind}] {msg}" if loud or kind in ("start", "signal", "fill", "exit", "HALT")
              else f"{_utc(ts)} {msg}", flush=True)

    def open_trades(self, sym=None):
        rows = [dict(r) for r in self.s.q("SELECT * FROM trades WHERE status='open'")]
        return [r for r in rows if sym is None or r["symbol"] == sym]

    def realized(self):
        return self.s.q("SELECT COALESCE(SUM(pnl),0) s FROM trades WHERE status='closed'")[0]["s"]

    def halted(self):
        return self.s.meta("halted")

    def session_of(self, t: pd.Timestamp):
        """(session start UTC, minute index m) for bar t, or (None, None) outside the session."""
        loc = t.tz_convert(self.p["tz"])
        st = loc.normalize() + pd.Timedelta(minutes=self.p["start"])
        m = int((loc - st).total_seconds() // 60)
        if 0 <= m < self.p["n"]:
            return st.tz_convert("UTC"), m
        return None, None

    def _session_bars(self, b, st_utc):
        n = self.p["n"]
        seg = b[(b.index >= st_utc) & (b.index < st_utc + pd.Timedelta(minutes=n))]
        return seg

    # ---------------------------------------------------------------- band
    def band(self, sym, t: pd.Timestamp):
        b = self.bars[sym]
        st, m = self.session_of(t)
        if st is None:
            return None
        today = b[(b.index >= st) & (b.index <= t)]
        if len(today) < m * 0.9 or today.index[0] != st:
            return None
        o0 = float(today["o"].iloc[0])
        # previous complete sessions (calendar days back; skips weekends/holidays without data)
        prev_sessions = []
        loc0 = st.tz_convert(self.p["tz"]).normalize()
        for k in range(1, 40):
            s_k = (loc0 - pd.Timedelta(days=k) + pd.Timedelta(minutes=self.p["start"])).tz_convert("UTC")
            seg = self._session_bars(b, s_k)
            if len(seg) >= 0.9 * self.p["n"] and seg.index[0] == s_k:
                prev_sessions.append((s_k, seg))
            if len(prev_sessions) == LOOKBACK:
                break
        if len(prev_sessions) < LOOKBACK:
            return None
        pc = float(prev_sessions[0][1]["c"].iloc[-1])
        moves = []
        for s_k, seg in prev_sessions:
            upto = seg[seg.index <= s_k + pd.Timedelta(minutes=m)]
            moves.append(abs(float(upto["c"].iloc[-1]) / float(seg["o"].iloc[0]) - 1))
        sig = float(np.mean(moves))
        tp = (today["h"] + today["l"] + today["c"]) / 3
        v = today["v"].clip(lower=1e-9)
        vw = float((tp * v).sum() / v.sum())
        return max(o0, pc) * (1 + sig), min(o0, pc) * (1 - sig), vw, sig, m

    # ---------------------------------------------------------------- bar close
    def on_kline(self, sym, d):
        prev = d.get("previous")
        if not prev or int(prev[0]) <= self.last_closed[sym]:
            return
        t_ms = int(prev[0])
        self.last_closed[sym] = t_ms
        t = pd.to_datetime(t_ms, unit="ms", utc=True)
        row = pd.DataFrame({k: [float(prev[i])] for k, i in (("o", 1), ("h", 2), ("l", 3), ("c", 4), ("v", 5))}, index=[t])
        self.bars[sym] = pd.concat([self.bars[sym], row]).iloc[-self.p["warm_days"] * 1440:]
        now = int(time.time() * 1000)
        c = float(row["c"].iloc[0])
        st, m = self.session_of(t)
        for tr in self.open_trades(sym):
            o_st, _ = self.session_of(pd.to_datetime(tr["opened_ms"], unit="ms", utc=True) - pd.Timedelta(minutes=1))
            hs = tr["entry"] * (1 - tr["side"] * HARD_STOP)
            if st is None or (o_st is not None and o_st < st):
                self.close(tr, c, now, "session end (late)")
            elif (tr["side"] > 0 and float(row["l"].iloc[0]) <= hs) or (tr["side"] < 0 and float(row["h"].iloc[0]) >= hs):
                self.close(tr, hs, now, "hard stop 4%", slip=0.0003)
            elif m == self.p["n"] - 1:
                self.close(tr, c, now, "session end")
        if st is not None and m >= self.p["first"] and (m - self.p["first"]) % self.p["check"] == 0 and m < self.p["n"] - 1:
            self.check(sym, t, c, now)
        self.snapshot(now)

    def check(self, sym, t, c, now):
        bd = self.band(sym, t)
        if bd is None:
            self.log(now, "info", f"{sym} {t:%H:%M} check skipped (incomplete history)")
            return
        ub, lb, vw, sig, m = bd
        pos = self.open_trades(sym)
        p = pos[0]["side"] if pos else 0
        if p > 0 and c < max(ub, vw):
            self.close(pos[0], c, now, f"trail: close {c:,.2f} < max(UB {ub:,.2f}, VWAP {vw:,.2f})")
            p = 0
        elif p < 0 and c > min(lb, vw):
            self.close(pos[0], c, now, f"trail: close {c:,.2f} > min(LB {lb:,.2f}, VWAP {vw:,.2f})")
            p = 0
        msg = f"{sym} {t:%H:%M} check: close {c:,.2f} | band {lb:,.2f} .. {ub:,.2f} (sigma {sig:.2%}) | VWAP {vw:,.2f} | pos {p:+d}"
        if p == 0 and not self.halted() and (c > ub or c < lb):
            self.open(sym, 1 if c > ub else -1, c, now, msg)
        else:
            self.log(now, "check", msg)

    def open(self, sym, side, c, now, why):
        px = c * (1 + side * (self.p["half_spread"] + self.p["slip"]))
        qty = round(self.notional / px, self.dec[sym])
        key = f"{sym}|noise|{pd.to_datetime(now, unit='ms', utc=True):%Y-%m-%dT%H:%M}"
        stop = px * (1 - side * 0.01)
        self.s.x("INSERT OR IGNORE INTO signals(ts_ms,symbol,key,side,stop,target,max_minutes,reason,est_entry,size,status,note)"
                 " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (now, sym, key, side, stop, None, self.p["n"], why, px, qty, "filled", ""))
        self.s.x("INSERT INTO trades(symbol,side,qty,entry,stop,target,opened_ms,max_minutes,entry_fee,signal_key,status)"
                 " VALUES(?,?,?,?,?,?,?,?,?,?,?)", (sym, side, qty, px, stop, None, now, self.p["n"],
                                                     self.p["taker"] * px * qty, key, "open"))
        ticket = (f"{_utc(now)} NOISE {sym}: {'BUY' if side > 0 else 'SELL'} {qty} @ ~{px:,.2f} (market) | "
                  f"exit at a check if price crosses back past the band/VWAP, or at the session end | {why}")
        with open(SIGNALS_LOG, "a", encoding="utf-8") as f:
            f.write(ticket + "\n")
        self.log(now, "fill", ticket)

    def close(self, tr, c, now, why, slip=None):
        slip = self.p["slip"] if slip is None else slip
        px = c * (1 - tr["side"] * (self.p["half_spread"] + slip))
        fee = self.p["taker"] * px * tr["qty"]
        pnl = tr["side"] * (px - tr["entry"]) * tr["qty"] - fee - (tr["entry_fee"] or 0)
        r = pnl / (0.01 * tr["entry"] * tr["qty"])
        self.s.x("UPDATE trades SET status='closed', exit=?, exit_ms=?, exit_reason=?, exit_fee=?, pnl=?, r=? WHERE id=?",
                 (px, now, why, fee, pnl, r, tr["id"]))
        self.log(now, "exit", f"{tr['symbol']} {'long' if tr['side'] > 0 else 'short'} closed @ {px:,.2f} ({why}) "
                              f"pnl {pnl:+,.2f} ({r:+.2f}R, R = 1% move)")

    def snapshot(self, now):
        ot = self.open_trades()
        last = {s: self.bars[s].iloc[-1] for s in self.syms}
        upnl = sum(t["side"] * (last[t["symbol"]]["c"] - t["entry"]) * t["qty"] for t in ot)
        worst = sum(t["side"] * ((last[t["symbol"]]["l"] if t["side"] > 0 else last[t["symbol"]]["h"]) - t["entry"]) * t["qty"]
                    for t in ot)
        cash = self.cfg["balance"] + self.realized()
        if cash + worst <= self.floor and not self.halted():
            msg = f"MAX DRAWDOWN FLOOR BREACHED: equity {cash + worst:,.2f} <= floor {self.floor:,.2f}"
            self.s.set_meta("halted", msg)
            self.log(now, "HALT", msg + " -- ALL TRADING HALTED", loud=True)
            for t in ot:
                self.close(t, last[t["symbol"]]["c"], now, "halt")
        day0 = int(pd.Timestamp(now, unit="ms", tz="UTC").floor("D").timestamp() * 1000)
        dp = self.s.q("SELECT COALESCE(SUM(pnl),0) s FROM trades WHERE status='closed' AND exit_ms>=?", (day0,))[0]["s"]
        self.s.x("INSERT INTO equity VALUES(?,?,?,?,?,?,?)", (now, cash + upnl, cash, upnl, len(ot), self.floor, dp))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="crypto", choices=list(PROFILES))
    ap.add_argument("--db", default="data/paper_noise.db")
    ap.add_argument("--balance", type=float, default=5000)
    ap.add_argument("--lev", type=float, default=0.5, help="notional per position as a multiple of the balance")
    ap.add_argument("--dd", type=float, default=4.0)
    ap.add_argument("--minutes", type=float, default=None)
    a = ap.parse_args()
    bot = Bot(ROOT / a.db, a.balance, a.lev, a.dd, a.profile)

    def on(ch, d, ts):
        sym, kind = ch.split("@", 1)
        if sym in bot.syms and kind.startswith("kline"):
            try:
                bot.on_kline(sym, d)
            except Exception as e:  # keep running; log
                bot.log(int(time.time() * 1000), "error", f"{type(e).__name__}: {e}", loud=True)

    chans = [f"{s}@kline_1m" for s in bot.syms]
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
