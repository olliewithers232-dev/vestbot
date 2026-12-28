"""Live PAPER trader + signal mode on Vest's PUBLIC market data. Places no orders anywhere.

One websocket: <SYM>@kline_1m (a bar is closed once it shows up as "previous") and <SYM>@depth
(full 20-40 level book snapshots). Strategies see the rolling 1m window on each bar close and
return Signals; the engine prints a human-executable ticket for each one (signal mode) and
simulates the trade against the live Vest book:
  entry  market: walks the ask (buy) / bid (sell) for the size, pays the taker fee
  TP     resting limit, maker fee 0, filled only when the opposite side trades THROUGH it
         (long: best bid > TP; short: best ask < TP)
  SL     triggers on MID (as Vest does), fills walking the book, taker fee
  time   market close after max_minutes
Rules (drawdown floor, sizing, one position per market, blackouts) live in risk.py.
Everything is persisted to SQLite (data/paper.db) so a restart resumes open positions.
"""
from __future__ import annotations

import asyncio
import json
import os
import signal as _signal
import sqlite3
import threading
import time
import traceback
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Protocol

import numpy as np
import pandas as pd

from . import levels as LV
from . import risk as RK
from .backtest import CLASS_COSTS, Costs

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "paper.db"
SIGNALS_LOG = ROOT / "data" / "signals.log"
MIN = 60_000


# ---------------------------------------------------------------- strategy interface
@dataclass
class Signal:
    side: int                  # +1 buy, -1 sell
    stop: float
    target: float | None       # TP price (estimated from the last close)
    max_minutes: int
    reason: str
    key: str = ""              # dedupe key, unique per symbol/setup
    target_r: float | None = None  # if set, the engine re-anchors TP = fill +/- target_r * risk


class Strategy(Protocol):
    def on_bar(self, symbol: str, df1m: pd.DataFrame) -> list[Signal]: ...


PRESETS = {"asia": dict(kind="asia"), "pdhl": dict(kind="pdhl"), "or": dict(kind="or"),  # V1, V2, V6
           "cascade": {}, "cascade_fast": {}, "cascade_aggr": {}, "selloff": {}, "tom": {}, "orb": {}, "orb15": {}, "cascade_trend": {}}  # ride big crypto candles (CascadeStrategy)


def make_cfg(name: str, market: str = "crypto", **over) -> LV.Cfg:
    if name not in PRESETS:
        raise ValueError(f"unknown strategy {name!r}; choose from {list(PRESETS)}")
    return LV.Cfg(**{**PRESETS[name], "market": market, **over})


def class_costs(spec: RK.MarketSpec) -> Costs:
    return replace(CLASS_COSTS.get(spec.cls, CLASS_COSTS["stock"]), taker=spec.taker)


class LevelStrategy:
    """Adapter around levels.signals: emits only signals whose entry is the bar right after
    the newest CLOSED bar, deduped by (symbol, kind, breach time, level side)."""

    def __init__(self, cfg: LV.Cfg, costs: Costs | dict, markets: dict | None = None):
        self.cfg, self.costs, self.markets = cfg, costs, markets or {}
        self.seen: set[str] = set()

    def on_bar(self, symbol: str, df1m: pd.DataFrame) -> list[Signal]:
        if len(df1m) < 100:
            return []
        cfg = replace(self.cfg, market=self.markets.get(symbol, self.cfg.market))
        costs = self.costs.get(symbol, CLASS_COSTS["crypto"]) if isinstance(self.costs, dict) else self.costs
        last = df1m.iloc[-1]
        # levels.signals drops entries at idx >= len(df), so append a flat placeholder bar for
        # the (not yet known) next bar. It cannot create a breach or reclaim of its own.
        ph = pd.DataFrame({k: [float(last["c"])] for k in ("o", "h", "l", "c")} | {"v": [0.0]},
                          index=[df1m.index[-1] + pd.Timedelta(minutes=1)])
        df = pd.concat([df1m[["o", "h", "l", "c", "v"]], ph])
        sig = LV.signals(df, cfg, costs)
        if len(sig) == 0:
            return []
        n = len(df1m)
        out = []
        for r in sig[sig["idx"] == n].itertuples():
            side, stop = int(r.side), float(r.stop)
            lvl = "high" if side < 0 else "low"
            key = f"{symbol}|{cfg.kind}|{df1m.index[int(r.breach)]:%Y-%m-%dT%H:%M}|{lvl}"
            if key in self.seen:
                continue
            self.seen.add(key)
            est = float(last["c"])
            tgt = getattr(r, "tgt", np.nan)
            structural = tgt is not None and np.isfinite(tgt)
            if not structural:
                tgt = est + side * (cfg.target or 2.0) * abs(est - stop)
            out.append(Signal(side, stop, float(tgt), cfg.H, f"{cfg.kind} {cfg.mode}: swept {lvl}",
                              key, None if structural else (cfg.target or 2.0)))
        return out


def noise_state_now(df1m: pd.DataFrame, lookback: int = 14) -> int:
    """Noise-band state of the current UTC day at the last closed bar (brain F48/F54): +1 if its close
    is above UB = max(O, PC) * (1 + sigma(m)), -1 below LB, 0 inside; 0 if history is incomplete.
    sigma(m) = mean over the previous `lookback` full days of |close(m) / day open - 1|."""
    t = df1m.index[-1]
    day0 = t.floor("D")
    m = int((t - day0).total_seconds() // 60)
    today = df1m[df1m.index >= day0]
    if not len(today) or today.index[0] != day0:
        return 0
    o0, c = float(today["o"].iloc[0]), float(df1m["c"].iloc[-1])
    prev = df1m[df1m.index < day0]
    if not len(prev):
        return 0
    pc = float(prev["c"].iloc[-1])
    moves = []
    for k in range(1, lookback + 1):
        d0 = day0 - pd.Timedelta(days=k)
        seg = df1m[(df1m.index >= d0) & (df1m.index < d0 + pd.Timedelta(days=1))]
        if len(seg) < 0.9 * 1440 or seg.index[0] != d0:
            return 0
        upto = seg[seg.index <= d0 + pd.Timedelta(minutes=m)]
        moves.append(abs(float(upto["c"].iloc[-1]) / float(seg["o"].iloc[0]) - 1))
    sig = float(np.mean(moves))
    if c > max(o0, pc) * (1 + sig):
        return 1
    if c < min(o0, pc) * (1 - sig):
        return -1
    return 0


class CascadeStrategy:
    """Ride a BIG crypto candle (holdout-validated, see brain/BRAIN.md F17): a closed 1h candle
    whose body > k x ATR14 and volume > vol_mult x the 7-day median -> enter in its direction at
    the next open; stop beyond the candle (+0.25 ATR, >= 50bp); TP target_r x risk; max 16h.
    Long-only by default (the edge is on the long side)."""

    def __init__(self, k=2.5, vol_mult=5.0, target_r=1.5, max_minutes=960, long_only=True, tf=60, trend_filter=False):
        from .strats import crypto as CR
        self.CR, self.k, self.vm, self.tr = CR, k, vol_mult, target_r
        self.trend_filter = trend_filter  # F54: only when the UTC day is beyond its noise band in the trade direction
        self.maxm, self.long_only, self.tf = max_minutes, long_only, tf
        self.seen: set[str] = set()

    def on_bar(self, symbol: str, df1m: pd.DataFrame) -> list[Signal]:
        if len(df1m) < 60 * 24 * 4 or (df1m.index[-1].minute + 1) % self.tf != 0:
            return []  # needs history for the 7-day volume median; evaluate only at candle close
        last = df1m.iloc[-1]
        ph = pd.DataFrame({k: [float(last["c"])] for k in ("o", "h", "l", "c")} | {"v": [0.0]},
                          index=[df1m.index[-1] + pd.Timedelta(minutes=1)])
        df = pd.concat([df1m[["o", "h", "l", "c", "v"]], ph])
        sig = self.CR.signals_shock(df, tf=self.tf, k=self.k, mode="cont", vol_mult=self.vm)
        n = len(df1m)
        out = []
        for r in sig[sig["idx"] == n].itertuples():
            side, stop = int(r.side), float(r.stop)
            if self.long_only and side < 0:
                continue
            if self.trend_filter and noise_state_now(df1m) != side:
                continue
            key = f"{symbol}|cascade{self.tf}|{df1m.index[-1]:%Y-%m-%dT%H:%M}"
            if key in self.seen:
                continue
            self.seen.add(key)
            est = float(last["c"])
            out.append(Signal(side, stop, est + side * self.tr * abs(est - stop), self.maxm,
                              f"cascade: {self.tf}m candle body>{self.k}xATR, vol>{self.vm}x median", key, self.tr))
        return out


class SelloffStrategy:
    """Index 'buy after a sell-off day' (brain F24; literature: index reversal, Baltussen et al.).
    At the 15:59 New York bar close, Mon-Thu: if the day's move (close vs the previous 15:59 close)
    <= -k x ATR14 of daily ranges, BUY at the next open; stop 1.5 ATR; no real target; exit after
    ~24h (before the Friday close). Rare (~1/month per index): a forward-tracked candidate."""

    def __init__(self, k=1.0, stop_atr=1.5, max_minutes=1430):
        self.k, self.stop_atr, self.maxm = k, stop_atr, max_minutes
        self.seen: set[str] = set()

    def on_bar(self, symbol: str, df1m: pd.DataFrame) -> list[Signal]:
        ny = df1m.index[-1].tz_convert("America/New_York")
        if not (ny.hour == 15 and ny.minute == 59) or ny.dayofweek >= 4:
            return []
        key = f"{symbol}|selloff|{ny:%Y-%m-%d}"
        if key in self.seen:
            return []
        idx_ny = df1m.index.tz_convert("America/New_York")
        day = idx_ny.normalize()
        g = df1m.groupby(day)
        rng = (g["h"].max() - g["l"].min())
        if len(rng) < 7:
            return []
        atr = rng.iloc[-15:-1].mean()  # up to 14 prior days (engine keeps ~16 calendar days)
        closes = df1m["c"][(idx_ny.hour == 15) & (idx_ny.minute == 59)]
        if len(closes) < 2:
            return []
        move = closes.iloc[-1] - closes.iloc[-2]
        self.seen.add(key)
        if not np.isfinite(atr) or atr <= 0 or move > -self.k * atr:
            return []
        est = float(df1m["c"].iloc[-1])
        stop = est - self.stop_atr * atr
        return [Signal(1, stop, est + 10 * (est - stop), self.maxm,
                       f"selloff: day move {move:+.1f} <= -{self.k}xATR({atr:.1f})", key, 10.0)]


class TomStrategy:
    """Index turn-of-month (brain F40/F41; Ariel 1987, McConnell & Xu 2008). Pre-registered:
    at the 15:59 NY bar close of the LAST session of a month, BUY at the next open; exit at the
    15:59 NY close of the 3rd session of the new month (max_minutes computed to that bar); stop
    2 x ATR of daily ranges (up to 14 prior days); no real target. ~1 trade/month per index.
    Session calendar = weekdays minus US federal holidays (close enough to NYSE at month ends)."""

    def __init__(self, stop_atr=2.0, hold_sessions=3):
        self.stop_atr, self.hold = stop_atr, hold_sessions
        self.seen: set[str] = set()
        from pandas.tseries.holiday import USFederalHolidayCalendar
        from pandas.tseries.offsets import CustomBusinessDay
        self.bday = CustomBusinessDay(calendar=USFederalHolidayCalendar())

    def on_bar(self, symbol: str, df1m: pd.DataFrame) -> list[Signal]:
        ny = df1m.index[-1].tz_convert("America/New_York")
        if not (ny.hour == 15 and ny.minute == 59) or ny.dayofweek >= 5:
            return []
        key = f"{symbol}|tom|{ny:%Y-%m}"
        if key in self.seen:
            return []
        today = pd.Timestamp(ny.date())
        nxt = today + self.bday
        if nxt.month == today.month:
            return []  # not the last session of the month
        self.seen.add(key)
        exit_day = today + self.hold * self.bday
        exit_ts = pd.Timestamp(f"{exit_day:%Y-%m-%d} 15:59", tz="America/New_York")
        mins = int((exit_ts - ny).total_seconds() // 60)
        idx_ny = df1m.index.tz_convert("America/New_York")
        rng = df1m.groupby(idx_ny.normalize()).apply(lambda g: g["h"].max() - g["l"].min())
        if len(rng) < 7:
            return []
        atr = rng.iloc[-15:-1].mean()
        if not np.isfinite(atr) or atr <= 0:
            return []
        est = float(df1m["c"].iloc[-1])
        stop = est - self.stop_atr * atr
        return [Signal(1, stop, est + 10 * (est - stop), mins,
                       f"turn-of-month: last session of {ny:%b}, exit {exit_day:%Y-%m-%d} 15:59 NY, "
                       f"stop {self.stop_atr}xATR({atr:.1f})", key, 10.0)]


class OrbStrategy:
    """US-open opening-range BREAKOUT (brain F36; positive on ETH 2025-26, flat/negative on indices):
    after the first `or_min` minutes from 09:30 NY, the first 1m CLOSE beyond the range (until 12:00 NY)
    -> enter at the next open in that direction; stop at the opposite side of the range; target
    `target_r` R; flat at the 15:59 NY close (max_minutes). Weekdays, one signal per day."""

    def __init__(self, or_min=15, target_r=10.0, last_entry_min=12 * 60):
        self.or_min, self.tr, self.le = or_min, target_r, last_entry_min
        self.done: set[str] = set()

    def on_bar(self, symbol: str, df1m: pd.DataFrame) -> list[Signal]:
        ny_last = df1m.index[-1].tz_convert("America/New_York")
        m = ny_last.hour * 60 + ny_last.minute
        if ny_last.dayofweek >= 5 or not (570 + self.or_min <= m < self.le):
            return []
        key = f"{symbol}|orb{self.or_min}|{ny_last:%Y-%m-%d}"
        if key in self.done:
            return []
        today = df1m[df1m.index.tz_convert("America/New_York").normalize() == ny_last.normalize()]
        tm = today.index.tz_convert("America/New_York")
        mins = tm.hour * 60 + tm.minute
        orr = today[(mins >= 570) & (mins < 570 + self.or_min)]
        if len(orr) < self.or_min * 0.8:
            return []
        hi, lo = orr["h"].max(), orr["l"].min()
        after = today[(mins >= 570 + self.or_min) & (mins < m)]  # earlier post-OR bars: already broken?
        if ((after["c"] > hi) | (after["c"] < lo)).any():
            self.done.add(key)
            return []
        c = float(df1m["c"].iloc[-1])
        side = 1 if c > hi else (-1 if c < lo else 0)
        if not side:
            return []
        self.done.add(key)
        stop = lo if side == 1 else hi
        mins_left = max(1, 959 - m)
        return [Signal(side, stop, c + side * self.tr * abs(c - stop), mins_left,
                       f"ORB{self.or_min}: close {c:,.2f} beyond range {lo:,.2f}-{hi:,.2f}", key, self.tr)]


# ---------------------------------------------------------------- order book
class Book:
    def __init__(self):
        self.bids: list[tuple[float, float]] = []
        self.asks: list[tuple[float, float]] = []
        self.ts = 0

    def update(self, data: dict, now_ms: int):
        b = [(float(p), float(q)) for p, q in data.get("bids") or []]
        a = [(float(p), float(q)) for p, q in data.get("asks") or []]
        if b and a:
            self.bids, self.asks, self.ts = b, a, now_ms

    @property
    def ok(self) -> bool:
        return bool(self.bids and self.asks)

    @property
    def bid(self) -> float:
        return self.bids[0][0]

    @property
    def ask(self) -> float:
        return self.asks[0][0]

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2

    def walk(self, side: int, qty: float) -> float | None:
        """Average fill for a market order of `qty` (side +1 buys the asks). Size beyond the
        visible book is filled at the worst visible level (optimistic only if the book is thin)."""
        lv = self.asks if side > 0 else self.bids
        if not lv or qty <= 0:
            return None
        left, cost = qty, 0.0
        for px, q in lv:
            take = min(left, q)
            cost += take * px
            left -= take
            if left <= 1e-12:
                break
        if left > 1e-12:
            cost += left * lv[-1][0]
        return cost / qty


# ---------------------------------------------------------------- persistence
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
"""


class Store:
    def __init__(self, path: Path = DB):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def x(self, sql: str, args=()):
        cur = self.db.execute(sql, args)
        self.db.commit()
        return cur

    def q(self, sql: str, args=()) -> list[sqlite3.Row]:
        return self.db.execute(sql, args).fetchall()

    def meta(self, k: str, default=None):
        r = self.q("SELECT v FROM meta WHERE k=?", (k,))
        return json.loads(r[0]["v"]) if r else default

    def set_meta(self, k: str, v):
        self.x("INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)", (k, json.dumps(v)))

    def event(self, ts: int, kind: str, msg: str):
        self.x("INSERT INTO events VALUES(?,?,?)", (ts, kind, msg))

    def signal_keys(self) -> set[str]:
        return {r["key"] for r in self.q("SELECT key FROM signals")}

    def open_trades(self) -> list[dict]:
        return [dict(r) for r in self.q("SELECT * FROM trades WHERE status='open'")]

    def realized(self) -> float:
        return self.q("SELECT COALESCE(SUM(pnl), 0) s FROM trades WHERE status='closed'")[0]["s"]


# ---------------------------------------------------------------- notifications
def telegram(text: str):
    tok, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        return

    def send():
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": chat, "text": text}, timeout=10)
        except Exception as e:  # never let alerts kill the engine
            print(f"[telegram] failed: {e}", flush=True)
    threading.Thread(target=send, daemon=True).start()


def _fmt_px(x: float) -> str:
    return f"{x:,.6f}".rstrip("0").rstrip(".") if abs(x) < 10 else f"{x:,.2f}"


def _print(s: str):
    print(s, flush=True)  # unbuffered under nohup


def _utc(ms: int) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(ms / 1000))


# ---------------------------------------------------------------- engine
class Engine:
    STALE_MS = 30_000

    def __init__(self, symbols: list[str], strategy: Strategy, specs: dict[str, RK.MarketSpec],
                 risk_cfg: RK.RiskCfg, calendar: RK.Calendar | None = None, db_path: Path = DB,
                 signals_log: Path | None = SIGNALS_LOG, fetch_klines: Callable | None = None,
                 window_days: float = 16, echo: Callable = _print):
        self.symbols, self.strategy, self.specs = symbols, strategy, specs
        self.cal = calendar or RK.Calendar()
        self.db_path = db_path
        self.store = Store(db_path)
        self.signals_log = signals_log
        self.fetch_klines = fetch_klines
        self.window = pd.Timedelta(days=window_days)
        self.echo = echo
        self.bars: dict[str, pd.DataFrame] = {}
        self.books = {s: Book() for s in symbols}
        self.last_equity_ms = 0
        self.n_bars = 0
        self.n_depth = 0
        # account (resume from the DB)
        saved = self.store.meta("risk")
        if saved and saved["balance"] != risk_cfg.balance:
            self.log(0, "warn", f"keeping the saved starting balance {saved['balance']:,.0f} "
                                f"(not {risk_cfg.balance:,.0f}); use `paper reset` for a new account")
            risk_cfg = replace(risk_cfg, balance=saved["balance"], dd_pct=saved["dd_pct"])
        self.store.set_meta("risk", risk_cfg.__dict__)
        self.acct = RK.Account(risk_cfg, realized=self.store.realized(), halted=self.store.meta("halted"))
        for t in self.store.open_trades():
            self.acct.positions[t["symbol"]] = t
            self.acct.open_fees += t["entry_fee"]
        if hasattr(strategy, "seen"):
            strategy.seen |= self.store.signal_keys()

    # -- logging
    def log(self, now_ms: int, kind: str, msg: str, loud: bool = False):
        now_ms = now_ms or int(time.time() * 1000)
        self.store.event(now_ms, kind, msg)
        line = f"{_utc(now_ms)} [{kind}] {msg}"
        if loud:
            bar = "!" * 78
            line = f"{bar}\n{line}\n{bar}"
            telegram(f"VESTBOT {kind.upper()}: {msg}")
        self.echo(line)

    def mids(self) -> dict:
        return {s: b.mid for s, b in self.books.items() if b.ok}

    # -- bars
    def warmup(self, symbol: str, df: pd.DataFrame):
        df = df.copy()
        df.index = pd.to_datetime(df["ts"], unit="ms", utc=True)
        self.bars[symbol] = df[["ts", "o", "h", "l", "c", "v"]].sort_index()

    def recover(self, symbol: str):
        """Outage recovery for an OPEN position (added 2026-12-28): walk the closed 1m bars after the last equity
        row and close where the stop / target / max-hold time was actually reached, at that bar's time. Without
        this the first tick after a restart closes it at the current price (orb_eth trade 1, Dec 28: time exit due
        21:00 but closed at the 21:26 restart price, +1.46R instead of +0.80R). Stop wins a bar that hits both."""
        p, df = self.acct.positions.get(symbol), self.bars.get(symbol)
        if not p or df is None or not len(df):
            return
        last = self.store.q("SELECT MAX(ts_ms) m FROM equity")[0]["m"] or 0
        side, stop, tgt = p["side"], p["stop"], p["target"]
        hs = 0.00005
        start = max(int(last), int(p["opened_ms"])) // MIN * MIN
        for ts, o, h, l in zip(df["ts"].to_numpy(), df["o"].to_numpy(), df["h"].to_numpy(), df["l"].to_numpy()):
            ts = int(ts)
            if ts <= start - MIN:
                continue
            if ts - (p["opened_ms"] // MIN * MIN) >= p["max_minutes"] * MIN:
                self.close_position(symbol, "time (replayed after an outage)", ts, px=o * (1 - side * hs))
                return
            if ts < start:
                continue
            if (side > 0 and l <= stop) or (side < 0 and h >= stop):
                base = min(o, stop) if side > 0 else max(o, stop)
                self.close_position(symbol, "stop (replayed after an outage)", ts + MIN - 1,
                                    px=base * (1 - side * (hs + 0.0003)))
                return
            if tgt and ((side > 0 and h > tgt) or (side < 0 and l < tgt)):
                self.close_position(symbol, "target (replayed after an outage)", ts + MIN - 1, px=tgt, maker=True)
                return

    def on_kline(self, symbol: str, data: dict, now_ms: int) -> bool:
        """Returns True when a new closed bar was appended (and the strategy ran)."""
        prev = data.get("previous")
        if not prev:
            return False
        ts = int(prev[0])
        df = self.bars.get(symbol)
        last = int(df["ts"].iloc[-1]) if df is not None and len(df) else None
        if last is not None and ts <= last:
            return False  # duplicate (Vest repeats "previous" until the next close)
        if last is not None and ts > last + MIN and self.fetch_klines:
            try:  # gap (reconnect / missed message): backfill from REST
                fill = self.fetch_klines(symbol)
                fill = fill[(fill["ts"] > last) & (fill["ts"] < ts)]
                if len(fill):
                    df = self._append(symbol, fill)
                    self.log(now_ms, "gap", f"{symbol}: backfilled {len(fill)} bars")
            except Exception as e:
                self.log(now_ms, "gap", f"{symbol}: backfill failed: {e}")
        row = pd.DataFrame([[ts] + [float(x) for x in prev[1:6]]], columns=["ts", "o", "h", "l", "c", "v"])
        self._append(symbol, row)
        self.n_bars += 1
        self.on_bar_closed(symbol, now_ms)
        return True

    def _append(self, symbol: str, rows: pd.DataFrame) -> pd.DataFrame:
        rows = rows[["ts", "o", "h", "l", "c", "v"]].copy()
        rows.index = pd.to_datetime(rows["ts"], unit="ms", utc=True)
        df = pd.concat([self.bars[symbol], rows]) if symbol in self.bars else rows
        df = df[~df.index.duplicated(keep="last")].sort_index()
        df = df[df.index > df.index[-1] - self.window]
        self.bars[symbol] = df
        return df

    def on_bar_closed(self, symbol: str, now_ms: int):
        try:
            sigs = self.strategy.on_bar(symbol, self.bars[symbol])
        except Exception:
            self.log(now_ms, "error", f"strategy failed on {symbol}:\n{traceback.format_exc()}")
            return
        for s in sigs:
            self.handle_signal(symbol, s, now_ms)

    # -- signals and entries
    def handle_signal(self, symbol: str, sig: Signal, now_ms: int):
        spec, book = self.specs[symbol], self.books[symbol]
        key = sig.key or f"{symbol}|{now_ms}"
        if self.store.q("SELECT 1 FROM signals WHERE key=?", (key,)):
            return
        est = (book.ask if sig.side > 0 else book.bid) if book.ok else float(self.bars[symbol]["c"].iloc[-1])
        eq = self.acct.equity(self.mids())
        qty = RK.size_for(self.acct.cfg, spec, est, sig.stop, eq, self.acct.used_margin(self.specs))
        why = self.entry_block(symbol, now_ms)
        if not why and qty <= 0:
            why = "size rounds to 0"
        if not why and (est - sig.stop) * sig.side <= 0:
            why = "price already beyond stop"
        status, note = ("blocked", why) if why else ("taken", "")
        self.store.x("INSERT INTO signals(ts_ms,symbol,key,side,stop,target,max_minutes,reason,est_entry,"
                     "size,status,note) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                     (now_ms, symbol, key, sig.side, sig.stop, sig.target, sig.max_minutes, sig.reason,
                      est, qty, status, note))
        fill = None if why else self.open_position(symbol, sig, qty, now_ms, key)
        self.ticket(symbol, sig, qty, est, now_ms, why, fill)

    def paused(self) -> str | None:
        """Supervisor/dashboard pause switch: state/control.json {"paused": ["data/paper_x.db", ...]}.
        Paused = no NEW entries; open positions keep being managed (stop/target/time exit)."""
        try:
            ctl = json.loads((Path(__file__).resolve().parent.parent / "state" / "control.json").read_text())
        except (OSError, ValueError):
            return None
        me = Path(self.db_path).resolve()
        for p in ctl.get("paused", []):
            if (Path(__file__).resolve().parent.parent / p).resolve() == me:
                return "paused from dashboard"
        return None

    def entry_block(self, symbol: str, now_ms: int) -> str | None:
        spec, book = self.specs[symbol], self.books[symbol]
        return (self.paused() or self.acct.can_open(symbol) or self.cal.blackout(spec, now_ms)
                or (None if self.cal.market_open(spec, now_ms) else "market closed")
                or (None if book.ok and now_ms - book.ts < self.STALE_MS else "no fresh order book"))

    def ticket(self, symbol, sig: Signal, qty, est, now_ms, why, fill):
        spec = self.specs[symbol]
        side = "BUY " if sig.side > 0 else "SELL"
        tp = f"TP {_fmt_px(sig.target)} (limit)" if sig.target else "TP none"
        paper = f"paper: SKIPPED ({why})" if why else f"paper: filled {qty:g} @ {_fmt_px(fill)}"
        line = (f"{_utc(now_ms)} | {spec.display} | {side} | MARKET | size {qty:g} (~${qty * est:,.0f}) | "
                f"SL {_fmt_px(sig.stop)} | {tp} | max hold {sig.max_minutes}m | {sig.reason} | {paper}")
        self.echo("SIGNAL " + line)
        if self.signals_log:
            Path(self.signals_log).parent.mkdir(parents=True, exist_ok=True)
            with open(self.signals_log, "a") as f:
                f.write(line + "\n")
        telegram("VESTBOT SIGNAL\n" + line.replace(" | ", "\n"))

    def open_position(self, symbol: str, sig: Signal, qty: float, now_ms: int, key: str) -> float | None:
        spec, book = self.specs[symbol], self.books[symbol]
        px = book.walk(sig.side, qty)
        if px is None or (px - sig.stop) * sig.side <= 0:
            self.log(now_ms, "skip", f"{symbol}: fill {px} not valid vs stop {sig.stop}")
            return None
        tgt = sig.target
        if sig.target_r:
            tgt = px + sig.side * sig.target_r * abs(px - sig.stop)
        fee = spec.taker * qty * px
        cur = self.store.x(
            "INSERT INTO trades(symbol,side,qty,entry,stop,target,opened_ms,max_minutes,entry_fee,signal_key,status)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,'open')",
            (symbol, sig.side, qty, px, sig.stop, tgt, now_ms, sig.max_minutes, fee, key))
        self.acct.positions[symbol] = dict(id=cur.lastrowid, symbol=symbol, side=sig.side, qty=qty, entry=px,
                                           stop=sig.stop, target=tgt, opened_ms=now_ms,
                                           max_minutes=sig.max_minutes, entry_fee=fee)
        self.acct.open_fees += fee
        return px

    # -- exits
    def close_position(self, symbol: str, reason: str, now_ms: int, px: float | None = None,
                       maker: bool = False):
        p = self.acct.positions.get(symbol)
        if not p:
            return
        spec, book = self.specs[symbol], self.books[symbol]
        if px is None:
            px = book.walk(-p["side"], p["qty"]) if book.ok else p["entry"]
        fee = (spec.maker if maker else spec.taker) * p["qty"] * px
        pnl = (px - p["entry"]) * p["side"] * p["qty"] - p["entry_fee"] - fee
        risk = abs(p["entry"] - p["stop"]) * p["qty"]
        r = pnl / risk if risk > 0 else 0.0
        self.store.x("UPDATE trades SET status='closed', exit=?, exit_ms=?, exit_reason=?, exit_fee=?, pnl=?, r=?"
                     " WHERE id=?", (px, now_ms, reason, fee, pnl, r, p["id"]))
        del self.acct.positions[symbol]
        self.acct.open_fees -= p["entry_fee"]
        self.acct.realized += pnl
        self.log(now_ms, "exit", f"{symbol} {'long' if p['side'] > 0 else 'short'} {p['qty']:g} "
                                 f"{_fmt_px(p['entry'])} -> {_fmt_px(px)} [{reason}] pnl {pnl:+,.2f} ({r:+.2f}R)")
        self.snapshot(now_ms, force=True)

    def manage(self, symbol: str, now_ms: int):
        """TP/SL against the live book for one symbol."""
        p, book = self.acct.positions.get(symbol), self.books[symbol]
        if not p or not book.ok:
            return
        if not self.cal.market_open(self.specs[symbol], now_ms):
            return  # locked market: nothing can execute
        s, mid = p["side"], book.mid
        if (mid - p["stop"]) * s <= 0:
            self.close_position(symbol, "stop", now_ms)
        elif p["target"] and ((s > 0 and book.bid > p["target"]) or (s < 0 and book.ask < p["target"])):
            self.close_position(symbol, "target", now_ms, px=p["target"], maker=True)

    def flatten_all(self, reason: str, now_ms: int):
        for s in list(self.acct.positions):
            self.close_position(s, reason, now_ms)

    def check_account(self, now_ms: int):
        r = self.acct.check(now_ms, self.mids())
        if r == "halt":
            self.store.set_meta("halted", self.acct.halted)
            self.log(now_ms, "HALT", self.acct.halted + " -- ALL TRADING HALTED", loud=True)
            self.flatten_all("drawdown halt", now_ms)
        elif r == "daily":
            self.log(now_ms, "daily_stop", "daily loss limit hit: flattening, no new entries today", loud=True)
            self.flatten_all("daily stop", now_ms)

    def on_depth(self, symbol: str, data: dict, now_ms: int):
        book = self.books.get(symbol)
        if book is None:
            return
        book.update(data, now_ms)
        self.n_depth += 1
        self.manage(symbol, now_ms)
        self.check_account(now_ms)

    def tick(self, now_ms: int):
        """Once a second: time exits, blackout flattening, account check, equity snapshots."""
        for s, p in list(self.acct.positions.items()):
            spec = self.specs[s]
            if not self.cal.market_open(spec, now_ms):
                continue
            why = self.cal.blackout(spec, now_ms)
            if why:
                self.close_position(s, f"flatten: {why}", now_ms)
            elif now_ms - p["opened_ms"] >= p["max_minutes"] * MIN:
                self.close_position(s, "time", now_ms)
        self.check_account(now_ms)
        self.snapshot(now_ms)

    def snapshot(self, now_ms: int, force: bool = False):
        if not force and now_ms - self.last_equity_ms < MIN:
            return
        self.last_equity_ms = now_ms
        m = self.mids()
        eq = self.acct.equity(m)
        self.store.x("INSERT INTO equity VALUES(?,?,?,?,?,?,?)",
                     (now_ms, eq, self.acct.cash, self.acct.unrealized(m), len(self.acct.positions),
                      self.acct.cfg.floor, eq - self.acct.day_start_equity))


# ---------------------------------------------------------------- live runner
def warmup_frame(symbol: str, days: float = 3, cache_days: float = 16) -> pd.DataFrame:
    """Last `days` of closed 1m bars from Vest REST; older context (for daily ATR / trend guard)
    is taken read-only from the local cache data/vest/<SYM>_1m.parquet when it exists."""
    from . import vest
    now = int(time.time() * 1000)
    start = now - int(days * 86400e3)
    parts = []
    cache = vest.VDATA / f"{symbol}_1m.parquet"
    if cache.exists():
        c = pd.read_parquet(cache)
        c = c[c["ts"] >= now - int(cache_days * 86400e3)]
        if len(c):
            parts.append(c[["ts", "o", "h", "l", "c", "v"]])
            start = max(min(start, int(c["ts"].max())), now - int(cache_days * 86400e3))
    parts.append(vest.klines_history(symbol, "1m", start_ms=start))
    df = pd.concat(parts).sort_values("ts").drop_duplicates("ts", keep="last")
    return df[df["ts"] + MIN <= now].reset_index(drop=True)


def refresh_calendar(cal: RK.Calendar, specs: dict, symbols: list[str], echo=print):
    from . import vest
    try:
        cal.tll = RK.parse_tll(vest._get("/v3/exchangeInfo/leverageLimits"))
    except Exception as e:
        echo(f"[calendar] leverageLimits failed: {e}")
    cal.events = RK.load_static_events()
    ids = [specs[s].asset_id for s in symbols if specs[s].asset_id is not None]
    now = int(time.time() * 1000)
    try:
        r = vest._S.post(vest.REST + "/v4/market-hours",
                         json={"assetIds": ids, "fromMs": now - 3600_000, "toMs": now + 3 * 86400_000}, timeout=30)
        r.raise_for_status()
        cal.hours = RK.parse_market_hours(r.json())
    except Exception as e:
        echo(f"[calendar] market-hours failed: {e}")


async def _ws_loop(eng: Engine, stop: asyncio.Event):
    import websockets
    from . import vest
    chans = [f"{s}@kline_1m" for s in eng.symbols] + [f"{s}@depth" for s in eng.symbols]
    backoff, pid = 1, 1
    while not stop.is_set():
        try:
            async with websockets.connect(vest.WS, ping_interval=None, open_timeout=20, max_size=2**23) as ws:
                pid += 1
                await ws.send(json.dumps({"method": "SUBSCRIBE", "params": chans, "id": pid}))
                eng.log(0, "ws", f"connected, subscribed {len(chans)} channels")
                backoff, last_ping, last_msg = 1, time.time(), time.time()
                while not stop.is_set():
                    if time.time() - last_ping >= 15:
                        pid += 1
                        await ws.send(json.dumps({"method": "PING", "params": [], "id": pid}))
                        last_ping = time.time()
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=2)
                    except asyncio.TimeoutError:
                        if time.time() - last_msg > 60:
                            raise ConnectionError("no messages for 60 s")
                        continue
                    last_msg = time.time()
                    m = json.loads(raw)
                    ch = m.get("channel")
                    if not ch or "@" not in ch:
                        continue
                    sym, kind = ch.split("@", 1)
                    now = int(time.time() * 1000)
                    try:
                        if kind == "depth":
                            eng.on_depth(sym, m["data"], now)
                        elif kind == "kline_1m":
                            if eng.on_kline(sym, m["data"], now):
                                eng.echo(f"{_utc(now)} bar {sym} {_utc(int(m['data']['previous'][0]))} "
                                         f"c={m['data']['previous'][4]} mid={_fmt_px(eng.books[sym].mid) if eng.books[sym].ok else '-'}")
                    except Exception:
                        eng.log(now, "error", traceback.format_exc())
        except Exception as e:
            if stop.is_set():
                break
            eng.log(0, "ws", f"disconnected ({type(e).__name__}: {e}); reconnect in {backoff}s")
            try:
                await asyncio.wait_for(stop.wait(), timeout=backoff)
            except asyncio.TimeoutError:
                pass
            backoff = min(backoff * 2, 60)


async def _timer_loop(eng: Engine, symbols, stop: asyncio.Event, run_seconds: float | None):
    t0 = last_cal = time.time()
    while not stop.is_set():
        await asyncio.sleep(1)
        now = time.time()
        try:
            eng.tick(int(now * 1000))
        except Exception:
            eng.log(0, "error", traceback.format_exc())
        if now - last_cal > 600:
            last_cal = now
            await asyncio.to_thread(refresh_calendar, eng.cal, eng.specs, symbols, eng.echo)
        if run_seconds and now - t0 >= run_seconds:
            stop.set()


def run(symbols: list[str], strategy_name: str = "or", market: str = "auto", risk_cfg: RK.RiskCfg | None = None,
        warmup_days: float = 3, run_minutes: float | None = None, max_cost_r: float = 99.0,
        db_path: Path = DB, **cfg_over):
    """Run the live paper engine in the foreground until Ctrl-C/SIGTERM (or run_minutes)."""
    from . import vest
    specs = RK.load_specs()
    bad = [s for s in symbols if s not in specs]
    if bad:
        raise SystemExit(f"unknown symbols {bad}; see `./vest markets`")
    markets = {s: (specs[s].session_market if market == "auto" else market) for s in symbols}
    if strategy_name == "orb15":
        cfg_over.pop("both_sides", None)
        strat = OrbStrategy(or_min=15)
    elif strategy_name == "tom":
        cfg_over.pop("both_sides", None)
        strat = TomStrategy()
        warmup_days = max(warmup_days, 25)
    elif strategy_name == "selloff":
        cfg_over.pop("both_sides", None)
        strat = SelloffStrategy()
        warmup_days = max(warmup_days, 25)
    elif strategy_name in ("cascade", "cascade_fast", "cascade_aggr", "cascade_trend"):
        fast = strategy_name != "cascade"  # 30m candles, k=2, 1.5R
        vm = 3.0 if strategy_name == "cascade_aggr" else 5.0  # aggr: looser volume filter, ~1 long/day
        trend = strategy_name == "cascade_trend"  # F54: cascade_fast + noise-band trend-day filter
        strat = CascadeStrategy(k=2.0 if fast else 2.5, tf=30 if fast else 60, vol_mult=vm,
                                long_only=not cfg_over.pop("both_sides", False), trend_filter=trend)
        warmup_days = max(warmup_days, 16 if trend else 10)
    else:
        cfg_over.pop("both_sides", None)
        cfg = make_cfg(strategy_name, "crypto", max_cost_r=max_cost_r, **cfg_over)
        strat = LevelStrategy(cfg, {s: class_costs(specs[s]) for s in symbols}, markets)
    cal = RK.Calendar()
    eng = Engine(symbols, strat, specs, risk_cfg or RK.RiskCfg(), cal, db_path=db_path,
                 fetch_klines=lambda s: vest.klines(s, "1m"), window_days=16)
    a = eng.acct
    eng.log(0, "start", f"paper engine: {strategy_name} on {symbols} | markets {markets} | balance "
                        f"{a.cfg.balance:,.0f} floor {a.cfg.floor:,.0f} risk/trade ${a.cfg.risk_usd:,.0f} | "
                        f"max_cost_r {max_cost_r} | resumed {len(a.positions)} open, realized {a.realized:+,.2f}"
                        + (f" | HALTED: {a.halted}" if a.halted else ""))
    refresh_calendar(cal, specs, symbols, eng.echo)
    for s in symbols:
        df = warmup_frame(s, warmup_days)
        eng.warmup(s, df)
        eng.recover(s)
        eng.echo(f"warmup {s}: {len(df)} bars {_utc(int(df['ts'].iloc[0]))} .. {_utc(int(df['ts'].iloc[-1]))}"
                 f" | open now: {cal.market_open(specs[s], int(time.time() * 1000))}"
                 f" | blackout: {cal.blackout(specs[s], int(time.time() * 1000))}")

    async def main():
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (_signal.SIGINT, _signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, stop.set)
            except (NotImplementedError, RuntimeError):
                pass
        await asyncio.gather(_ws_loop(eng, stop),
                             _timer_loop(eng, symbols, stop, run_minutes * 60 if run_minutes else None))

    asyncio.run(main())
    eng.snapshot(int(time.time() * 1000), force=True)
    eng.log(0, "stop", f"stopped: {eng.n_bars} bars, {eng.n_depth} book updates, "
                       f"{len(eng.acct.positions)} open positions kept for resume")
    return eng
