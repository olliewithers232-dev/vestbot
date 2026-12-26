"""SMC BREAKER paper bot (brain F49) - the most consistent SMC structure found (BTC/ETH, 1h).
Paper + signal mode only (never sends orders).

Rules (exactly vestbot.strats.smc.reversal_setups + research_smc.run_sig, as backtested):
  setup    1h chart; liquidity = confirmed 1h swing lows/highs (fractal n=3, 'swing') and 1h swings
           from the higher-timeframe builder ('htf'); a sweep (trade through + close back within 2 bars),
           then a change of character (close beyond the last opposite swing) OR an inversion FVG,
           within 24 bars
  filter   trade only in the direction of the daily bias: prior UTC-day close vs its 20-day SMA
  order    resting LIMIT at the breaker (the top of the last up-close candle before the sweep leg,
           for a long; mirror for shorts), live for 12 hours; it must be on the right side of the
           current price; risk >= 15bp
  fill     only when a later 1m bar trades THROUGH the limit by 0.5bp; cancelled if the target trades
           first; if the fill bar also reaches the stop -> loss
  exits    stop beyond the sweep extreme (0.1 ATR), target 3R (resting limit), max hold 48h
  account  static floor (default 4%), fixed $ risk per trade (default 1%), one order/position per coin
Run: python -m vestbot.smcbot [--db data/paper_smc.db] [--balance 5000] [--risk 1] [--dd 4]
"""
from __future__ import annotations

import argparse
import asyncio
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import vest
from .strats import smc
from .wickbot import Store, _utc

ROOT = Path(__file__).resolve().parent.parent
SYMS = ["BTC-PERP", "ETH-PERP"]
TF, TARGET_R, EXPIRE_MIN, HOLD_MIN, MIN_RISK_BP, WARM_DAYS = 60, 3.0, 12 * 60, 48 * 60, 15.0, 25
TAKER, HALF_SPREAD, STOP_SLIP, THROUGH = 0.0001, 0.00005, 0.0003, 0.00005
SIGNALS_LOG = ROOT / "data" / "signals.log"


def daily_bias(df1m: pd.DataFrame, t: pd.Timestamp) -> int:
    dc = df1m["c"].resample("1D").last().dropna()
    dc = dc[dc.index < t.floor("D")]
    if len(dc) < 20:
        return 0
    return int(np.sign(dc.iloc[-1] - dc.iloc[-20:].mean()))


def detect(df1m: pd.DataFrame, t_close: pd.Timestamp | None = None) -> list[dict]:
    """Setups whose trigger 1h bar closes at t_close (default: the last bar's close).
    Returns order dicts (side, limit, stop, target, reason)."""
    if t_close is None:
        t_close = df1m.index[-1] + pd.Timedelta(minutes=1)
    out, seen = [], set()
    for src in ("swing", "htf"):
        for trig in ("choch", "ifvg"):
            st = smc.reversal_setups(df1m, tf=TF, src=src, trigger=trig)
            if st.empty:
                continue
            st = st[st["time"] == t_close]
            for r in st.itertuples():
                lim, stop, side = r.lim_brk, r.stop, int(r.side)
                if not np.isfinite(lim):
                    continue
                risk = (lim - stop) * side
                if risk <= 0 or 1e4 * risk / lim < MIN_RISK_BP or (r.px - lim) * side <= 0:
                    continue
                if side != daily_bias(df1m, t_close):
                    continue
                key = (side, round(lim, 6), round(stop, 6))
                if key in seen:
                    continue
                seen.add(key)
                out.append(dict(side=side, limit=float(lim), stop=float(stop),
                                target=float(lim + side * TARGET_R * risk),
                                reason=f"1h {src}/{trig} sweep -> breaker {lim:,.2f}, stop {stop:,.2f} "
                                       f"(depth {r.depth_atr:.2f} ATR), daily bias {'up' if side > 0 else 'down'}"))
    return out


class Bot:
    def __init__(self, db: Path, balance: float, risk_pct: float, dd_pct: float):
        self.s = Store(db)
        self.cfg = {"balance": balance, "risk_pct": risk_pct, "dd_pct": dd_pct, "daily_stop_pct": 0.0, "cluster_cap": 0}
        self.s.set_meta("risk", self.cfg)
        self.s.set_meta("strategy", "smc_breaker (F49): 1h sweep + CHoCH/iFVG, limit at breaker, daily bias, 3R")
        self.floor = balance * (1 - dd_pct / 100)
        self.risk_usd = balance * risk_pct / 100
        mk = pd.read_csv(ROOT / "data" / "vest_markets.csv").set_index("symbol")
        self.dec = {s: int(mk.loc[s, "size_dec"]) for s in SYMS}
        self.bars, self.last_closed, self.orders = {}, {}, {}
        for s in SYMS:
            # enough history for adopt(): its oldest scan (EXPIRE_MIN + HOLD_MIN back) needs a full WARM_DAYS window
            # (fixed 2026-12-26: with only WARM_DAYS loaded, adopted scans saw a shorter window -> trade 7)
            back_days = WARM_DAYS + (EXPIRE_MIN + HOLD_MIN) / 1440 + 1
            h = vest.klines_history(s, "1m", start_ms=int((time.time() - back_days * 86400) * 1000))
            h.index = pd.to_datetime(h["ts"], unit="ms", utc=True)
            h = h[~h.index.duplicated()].sort_index()
            self.bars[s] = h[["o", "h", "l", "c", "v"]].copy()
            self.last_closed[s] = int(h["ts"].iloc[-1])
        self.log(int(time.time() * 1000), "start",
                 f"SMC breaker paper bot on {SYMS} | balance {balance:,.0f} floor {self.floor:,.0f} | "
                 f"risk/trade ${self.risk_usd:,.0f} | resumed {len(self.open_trades())} open")
        for s in SYMS:
            try:
                self.recover(s)
            except Exception as e:  # never block the start
                self.log(int(time.time() * 1000), "error", f"recover {s}: {type(e).__name__}: {e}", loud=True)
        for s in SYMS:
            try:
                self.adopt(s)
            except Exception as e:  # never block the start
                self.log(int(time.time() * 1000), "error", f"adopt {s}: {type(e).__name__}: {e}", loud=True)

    def recover(self, sym):
        """Outage recovery for OPEN trades: walk the 1m bars the bot missed (after its last equity row) and close
        each trade where its stop / target / 48h limit was actually hit, at that bar's time. Without this the first
        live bar after a restart would close a stopped trade at the current price (2026-12-20: ETH short closed
        at 1,531 for -3.3R although its 1,424 stop traded on Dec 17 10:31 = about -1R)."""
        last = self.s.q("SELECT MAX(ts_ms) m FROM equity")[0]["m"]
        if not last:
            return
        b = self.bars[sym]
        gap = b[b.index > pd.to_datetime(last, unit="ms", utc=True).floor("min")]
        for t in self.open_trades(sym):
            side = t["side"]
            opened = pd.to_datetime(t["opened_ms"], unit="ms", utc=True)
            for ts, x in gap[gap.index > opened].iterrows():
                ms = int(ts.timestamp() * 1000)
                if (side > 0 and x["l"] <= t["stop"]) or (side < 0 and x["h"] >= t["stop"]):
                    base = min(x["o"], t["stop"]) if side > 0 else max(x["o"], t["stop"])
                    self.close(t, base * (1 - side * (HALF_SPREAD + STOP_SLIP)), ms, "stop (replayed after an outage)")
                    break
                if (side > 0 and x["h"] >= t["target"] * (1 + THROUGH)) or (side < 0 and x["l"] <= t["target"] * (1 - THROUGH)):
                    self.close(t, t["target"], ms, "target (replayed after an outage)", fee=0.0)
                    break
                if ts - opened >= pd.Timedelta(minutes=HOLD_MIN):
                    self.close(t, x["c"] * (1 - side * HALF_SPREAD), ms, "time 48h (replayed after an outage)")
                    break

    def adopt(self, sym):
        """Outage recovery: replay the hourly scans of the last EXPIRE+HOLD window. A setup that is still
        resting (unfilled, unexpired, target not traded) becomes the resting order again; one that filled
        and is still open becomes an open trade at its limit price. Each key is used once."""
        if sym in self.orders or self.open_trades(sym) or self.halted():
            return
        b = self.bars[sym]
        now = pd.Timestamp.now(tz="UTC")
        start = now - pd.Timedelta(minutes=EXPIRE_MIN + HOLD_MIN)
        # one position per coin back then too: no setup before the last trade on this coin was closed (fixed 2026-12-23;
        # trade 3 had been adopted while trade 2 was still open)
        last_exit = self.s.q("SELECT MAX(exit_ms) m FROM trades WHERE symbol=? AND status='closed'", (sym,))[0]["m"]
        if last_exit:
            start = max(start, pd.to_datetime(last_exit, unit="ms", utc=True))
        hours = pd.date_range(start.ceil("h"), b.index[-1].floor("h"), freq="1h")
        for h in hours:
            key = f"{sym}|smc|{h:%Y-%m-%dT%H:%M}"
            prev = self.s.q("SELECT status FROM signals WHERE key=?", (key,))
            if prev and prev[0]["status"] != "order resting":
                continue   # already filled / expired / cancelled; a still-resting order is re-checked (fixed 2026-12-23)
            w = b[(b.index < h) & (b.index >= h - pd.Timedelta(days=WARM_DAYS))]
            if len(w) < 1440 * 20:
                continue
            found = detect(w, h)
            if not found:
                continue
            o = found[0]
            side = o["side"]
            fut = b[b.index >= h]
            fill_t, state = None, "pending"
            for t, r in fut.iterrows():
                if t >= h + pd.Timedelta(minutes=EXPIRE_MIN):
                    state = "expired"
                    break
                if (side > 0 and r["l"] <= o["limit"] * (1 - THROUGH)) or (side < 0 and r["h"] >= o["limit"] * (1 + THROUGH)):
                    fill_t = t
                    break
                if (side > 0 and r["h"] >= o["target"]) or (side < 0 and r["l"] <= o["target"]):
                    state = "cancelled"
                    break
            if fill_t is not None:
                after = b[b.index > fill_t]
                hit = after[(after["l"] <= o["stop"]) | (after["h"] >= o["target"])] if side > 0 else \
                    after[(after["h"] >= o["stop"]) | (after["l"] <= o["target"])]
                fb = b.loc[fill_t]
                fill_bar_stop = (fb["l"] <= o["stop"]) if side > 0 else (fb["h"] >= o["stop"])
                if len(hit) or fill_bar_stop or now - fill_t >= pd.Timedelta(minutes=HOLD_MIN):
                    state = "closed during outage"
                else:
                    state = "open"
            qty = round(self.risk_usd / abs(o["limit"] - o["stop"]), self.dec[sym])
            self.s.x("INSERT OR IGNORE INTO signals(ts_ms,symbol,key,side,stop,target,max_minutes,reason,est_entry,size,status,note)"
                     " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                     (int(h.timestamp() * 1000), sym, key, side, o["stop"], o["target"], HOLD_MIN, o["reason"], o["limit"], qty,
                      "order resting" if state == "pending" else state, "replayed after an outage"))
            if prev and state != "pending":
                self.s.x("UPDATE signals SET status=? WHERE key=?", ("filled" if state in ("open", "closed during outage") else state, key))
            nowms = int(time.time() * 1000)
            if state == "pending":
                o |= dict(key=key, qty=qty, expires=int((h + pd.Timedelta(minutes=EXPIRE_MIN)).timestamp() * 1000))
                self.orders[sym] = o
                self.log(nowms, "signal", f"{sym} ADOPTED resting limit {'BUY' if side > 0 else 'SELL'} {qty} @ {o['limit']:,.2f} "
                                          f"from the {h:%m-%d %H:%M} UTC scan (missed during an outage) | {o['reason']}")
            elif state == "open":
                self.s.x("INSERT INTO trades(symbol,side,qty,entry,stop,target,opened_ms,max_minutes,entry_fee,signal_key,status)"
                         " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                         (sym, side, qty, o["limit"], o["stop"], o["target"], int(fill_t.timestamp() * 1000), HOLD_MIN, 0.0, key, "open"))
                self.log(nowms, "fill", f"{sym} ADOPTED open trade: limit {'BUY' if side > 0 else 'SELL'} {qty} @ {o['limit']:,.2f} "
                                        f"filled {fill_t:%m-%d %H:%M} UTC during an outage (SL {o['stop']:,.2f}, TP {o['target']:,.2f})")
            else:
                self.log(nowms, "info", f"{sym} {h:%m-%d %H:%M} UTC setup {state} (missed during an outage)")
            if state in ("pending", "open"):
                return

    def log(self, ts, kind, msg, loud=False):
        self.s.x("INSERT INTO events VALUES(?,?,?)", (ts, kind, msg))
        print(f"{_utc(ts)} [{kind}] {msg}" if loud or kind in ("start", "signal", "fill", "exit", "HALT", "cancel")
              else f"{_utc(ts)} {msg}", flush=True)

    def open_trades(self, sym=None):
        rows = [dict(r) for r in self.s.q("SELECT * FROM trades WHERE status='open'")]
        return [r for r in rows if sym is None or r["symbol"] == sym]

    def realized(self):
        return self.s.q("SELECT COALESCE(SUM(pnl),0) s FROM trades WHERE status='closed'")[0]["s"]

    def halted(self):
        return self.s.meta("halted")

    def on_kline(self, sym, d):
        prev = d.get("previous")
        if not prev or int(prev[0]) <= self.last_closed[sym]:
            return
        t_ms = int(prev[0])
        self.last_closed[sym] = t_ms
        t = pd.to_datetime(t_ms, unit="ms", utc=True)
        row = pd.DataFrame({k: [float(prev[i])] for k, i in (("o", 1), ("h", 2), ("l", 3), ("c", 4), ("v", 5))}, index=[t])
        self.bars[sym] = pd.concat([self.bars[sym], row]).iloc[-WARM_DAYS * 1440:]
        now = int(time.time() * 1000)
        self.manage(sym, now)
        self.check_order(sym, now)
        if t.minute == 59 and not self.halted():
            self.scan(sym, now)
        self.snapshot(now)

    def scan(self, sym, now):
        if sym in self.orders or self.open_trades(sym):
            return
        found = detect(self.bars[sym])
        if not found:
            return
        o = found[0]
        qty = round(self.risk_usd / abs(o["limit"] - o["stop"]), self.dec[sym])
        key = f"{sym}|smc|{pd.to_datetime(now, unit='ms', utc=True):%Y-%m-%dT%H:%M}"
        o |= dict(key=key, qty=qty, expires=now + EXPIRE_MIN * 60000)
        self.orders[sym] = o
        self.s.x("INSERT OR IGNORE INTO signals(ts_ms,symbol,key,side,stop,target,max_minutes,reason,est_entry,size,status,note)"
                 " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                 (now, sym, key, o["side"], o["stop"], o["target"], HOLD_MIN, o["reason"], o["limit"], qty, "order resting", ""))
        ticket = (f"{_utc(now)} SMC TICKET {sym}: PLACE LIMIT {'BUY' if o['side'] > 0 else 'SELL'} {qty} @ {o['limit']:,.2f} | "
                  f"SL {o['stop']:,.2f} | TP {o['target']:,.2f} (3R) | cancel if unfilled by {_utc(o['expires'])} | {o['reason']}")
        with open(SIGNALS_LOG, "a", encoding="utf-8") as f:
            f.write(ticket + "\n")
        self.log(now, "signal", ticket)

    def check_order(self, sym, now):
        o = self.orders.get(sym)
        if not o:
            return
        b = self.bars[sym].iloc[-1]
        side = o["side"]
        filled = b["l"] <= o["limit"] * (1 - THROUGH) if side > 0 else b["h"] >= o["limit"] * (1 + THROUGH)
        tgt_first = b["h"] >= o["target"] if side > 0 else b["l"] <= o["target"]
        if filled:
            self.s.x("INSERT INTO trades(symbol,side,qty,entry,stop,target,opened_ms,max_minutes,entry_fee,signal_key,status)"
                     " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                     (sym, side, o["qty"], o["limit"], o["stop"], o["target"], now, HOLD_MIN, 0.0, o["key"], "open"))
            self.s.x("UPDATE signals SET status='filled' WHERE key=?", (o["key"],))
            self.log(now, "fill", f"{sym} limit {'BUY' if side > 0 else 'SELL'} filled {o['qty']} @ {o['limit']:,.2f} "
                                  f"(SL {o['stop']:,.2f}, TP {o['target']:,.2f})")
            del self.orders[sym]
            hit = b["l"] <= o["stop"] if side > 0 else b["h"] >= o["stop"]
            if hit:  # the fill bar also reached the stop (conservative)
                self.close(self.open_trades(sym)[-1], o["stop"] * (1 - side * (HALF_SPREAD + STOP_SLIP)), now, "stop (fill bar)")
        elif tgt_first or now > o["expires"]:
            why = "target traded before the fill" if tgt_first else "expired unfilled"
            self.s.x("UPDATE signals SET status=? WHERE key=?", ("cancelled" if tgt_first else "expired", o["key"]))
            self.log(now, "cancel", f"{sym} limit {o['limit']:,.2f} cancelled: {why}")
            del self.orders[sym]

    def manage(self, sym, now):
        last = self.bars[sym].iloc[-1]
        for t in self.open_trades(sym):
            if t["opened_ms"] >= now - 30000:
                continue
            side = t["side"]
            if (side > 0 and last["l"] <= t["stop"]) or (side < 0 and last["h"] >= t["stop"]):
                base = min(last["o"], t["stop"]) if side > 0 else max(last["o"], t["stop"])
                self.close(t, base * (1 - side * (HALF_SPREAD + STOP_SLIP)), now, "stop")
            elif (side > 0 and last["h"] >= t["target"] * (1 + THROUGH)) or (side < 0 and last["l"] <= t["target"] * (1 - THROUGH)):
                self.close(t, t["target"], now, "target", fee=0.0)
            elif now - t["opened_ms"] >= HOLD_MIN * 60000:
                self.close(t, last["c"] * (1 - side * HALF_SPREAD), now, "time (48h)")

    def close(self, t, px, now, why, fee=None):
        fee = TAKER * px * t["qty"] if fee is None else fee
        pnl = t["side"] * (px - t["entry"]) * t["qty"] - fee
        r = pnl / (abs(t["entry"] - t["stop"]) * t["qty"])
        self.s.x("UPDATE trades SET status='closed', exit=?, exit_ms=?, exit_reason=?, exit_fee=?, pnl=?, r=? WHERE id=?",
                 (px, now, why, fee, pnl, r, t["id"]))
        self.log(now, "exit", f"{t['symbol']} closed @ {px:,.2f} ({why}) pnl {pnl:+,.2f} ({r:+.2f}R)")

    def snapshot(self, now):
        ot = self.open_trades()
        last = {s: self.bars[s].iloc[-1] for s in SYMS}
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
            self.orders.clear()
        day0 = int(pd.Timestamp(now, unit="ms", tz="UTC").floor("D").timestamp() * 1000)
        dp = self.s.q("SELECT COALESCE(SUM(pnl),0) s FROM trades WHERE status='closed' AND exit_ms>=?", (day0,))[0]["s"]
        self.s.x("INSERT INTO equity VALUES(?,?,?,?,?,?,?)", (now, cash + upnl, cash, upnl, len(ot), self.floor, dp))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="data/paper_smc.db")
    ap.add_argument("--balance", type=float, default=5000)
    ap.add_argument("--risk", type=float, default=1.0)
    ap.add_argument("--dd", type=float, default=4.0)
    ap.add_argument("--minutes", type=float, default=None)
    a = ap.parse_args()
    bot = Bot(ROOT / a.db, a.balance, a.risk, a.dd)

    def on(ch, d, ts):
        sym, kind = ch.split("@", 1)
        if sym in SYMS and kind.startswith("kline"):
            try:
                bot.on_kline(sym, d)
            except Exception as e:  # keep running; log
                bot.log(int(time.time() * 1000), "error", f"{type(e).__name__}: {e}", loud=True)

    chans = [f"{s}@kline_1m" for s in SYMS]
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
