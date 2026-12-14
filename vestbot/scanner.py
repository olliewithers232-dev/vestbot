"""Live setup scanner for ALL Vest markets -> data/setup_journal.csv (fresh out-of-sample data).

Run:     python -m vestbot.scanner                 (forever; Ctrl-C to stop)
         python -m vestbot.scanner --minutes 10    (test run)
         python -m vestbot.scanner --replay        (run the same detectors over the cached
                                                    data/vest/*_1m.parquet history ->
                                                    data/setup_journal_replay.csv; no network)
Feed: ONE websocket connection subscribed to <SYM>@kline_1m for every market (+ <SYM>@depth for
the live spread unless --no-depth). REST is used only for warm-up (1 request per market when the
local cache is fresh, see scripts/sync_all_vest.py) and for gap backfills, throttled to
<= 60 requests/min so the live paper bots keep most of Vest's ~200/min budget.

Event types (decision time = close of the bar that completes the pattern; price = that close):
  extreme_{5,30,60,240}m  clock-aligned (UTC) candle whose close-to-close move is >= K x the
                      typical move (median |move| of the same UTC hour, prior 20 days;
                      K = 4 / 3 / 3 / 2; the 240m one is hypothesis H3 c4h_mom) and >= 2x
                      the round-trip cost. dir = direction of the candle (continuation).
  pdh_break/pdl_break first trade beyond the prior day's high/low (prior UTC day for crypto/FX/
                      commodities; prior NY cash session 09:30-16:00 for index/stock perps).
                      dir = breakout direction.
  pdh_reclaim/pdl_reclaim  a 1m close back inside the level within 30 min of the break
                      (the sweep-fade setup). dir = fade direction.
  orb_up/orb_down     index/stock perps: first 1m close beyond the 09:30-09:45 NY opening range,
                      09:45-15:00 NY. dir = breakout direction.
  gap_open            index/stock perps: 09:30 NY price vs the prior 16:00 close, >= 2x the median
                      |gap| of the prior <= 20 sessions. dir = gap direction (continuation).
  reopen_gap          first bar after >= 60 min without bars (weekend/maintenance reopen),
                      move >= 2x typical 60m move. dir = gap direction.
Forward returns at +15m/+60m/+4h/+24h are filled in as they become known:
  fwdK_bp   = dir x log return from the event price (bp; positive = the event's direction won)
  fwdK_typ  = fwdK_bp / typ_bp (typ_bp = the event's typical move)
  fwdK_net  = fwdK_bp - cost_rt_bp (approximate round trip: live spread (or measured median, or
              class default) + 2 x taker fee). For a FADE of a breakout, use -fwdK_bp - cost.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import signal as _signal
import time
from collections import defaultdict, deque
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
JOURNAL = DATA / "setup_journal.csv"
REPLAY = DATA / "setup_journal_replay.csv"
MIN = 60_000
HORIZONS = (15, 60, 240, 1440)
TFS = {5: 4.0, 30: 3.0, 60: 3.0, 240: 2.0}  # timeframe -> K threshold
TYP_DAYS = 20
NY = "America/New_York"
COLS = (["id", "time_utc", "ts", "symbol", "class", "type", "tf", "dir", "price", "size_vs_typ", "typ_bp",
         "move_bp", "level", "vol_ratio", "spread_bp", "cost_rt_bp", "session"]
        + [f"fwd{k}_{x}" for k in HORIZONS for x in ("bp", "typ", "net")])

try:
    from zoneinfo import ZoneInfo
    _NYZ = ZoneInfo(NY)
except Exception:  # pragma: no cover
    _NYZ = None

INDEX = {"SPX-USD-PERP", "NDX-USD-PERP", "YM-USD-PERP", "RTY-USD-PERP"}
COMMOD = {"GC-PERP", "SI-PERP", "CL-PERP", "BZ-PERP", "HG-PERP", "NG-PERP", "PL-PERP"}
CRYPTO = {"BTC-PERP", "ETH-PERP", "SOL-PERP", "HYPE-PERP"}
FX = {"EUR-USD-PERP", "GBP-USD-PERP", "JPY-USD-PERP", "AUD-USD-PERP", "CAD-USD-PERP",
      "CHF-USD-PERP", "NZD-USD-PERP"}
TAKER_BP = {"crypto": 1.0, "stock": 1.0, "index": 0.25, "commodity": 0.25, "fx": 0.15}
DEFAULT_SPREAD = {"crypto": 2.0, "stock": 8.0, "index": 1.5, "commodity": 3.0, "fx": 1.0}


def classify(sym: str) -> str:
    if sym in INDEX:
        return "index"
    if sym in COMMOD:
        return "commodity"
    if sym in CRYPTO:
        return "crypto"
    if sym in FX:
        return "fx"
    return "stock"


def ny_parts(ts_ms: int):
    """(NY date ordinal, minute of day, weekday) for a UTC ms timestamp."""
    import datetime as dt
    d = dt.datetime.fromtimestamp(ts_ms / 1000, tz=_NYZ)
    return d.toordinal(), d.hour * 60 + d.minute, d.weekday()


def session_label(ts_ms: int) -> str:
    _, m, _ = ny_parts(ts_ms)
    if 180 <= m < 570:
        return "london"
    if 570 <= m < 960:
        return "us"
    if 960 <= m < 1080:
        return "late"
    return "asia"


def measured_spreads() -> dict:
    p = DATA / "vest" / "spreads.csv"
    if not p.exists():
        return {}
    try:
        s = pd.read_csv(p, usecols=["symbol", "spread_bp"])
        g = s.groupby("symbol")["spread_bp"].agg(["median", "size"])
        return {k: float(v["median"]) for k, v in g.iterrows() if v["size"] >= 30}
    except Exception:
        return {}


# ---------------------------------------------------------------- detector
def _slot(tf: int, hour: int) -> int:
    """Typical-move bucket: same UTC hour for tf <= 60m; one bucket for longer candles."""
    return hour if tf <= 60 else 0


def _per_day_slot(tf: int) -> int:
    """Candles per day that land in one bucket."""
    return max(1, 60 // tf) if tf <= 60 else 1440 // tf


class SymState:
    def __init__(self, sym: str):
        self.sym = sym
        self.cls = classify(sym)
        self.rth_based = self.cls in ("index", "stock")
        self.last_ts = None
        self.last_c = None
        # level state
        self.day_key = None
        self.day_h = -math.inf
        self.day_l = math.inf
        self.pd_h = None
        self.pd_l = None
        self.flags: dict = {}
        self.breach: dict = {}
        # candles
        self.cand = {tf: None for tf in TFS}          # [start, o, h, l, c, n, v]
        self.prev_close = {tf: (None, None) for tf in TFS}  # (end_ts, close)
        self.absr = {tf: defaultdict(lambda tf=tf: deque(maxlen=TYP_DAYS * _per_day_slot(tf))) for tf in TFS}
        self.vol30 = deque(maxlen=7 * 48)
        self.last_ev = {}
        # cash session
        self.or_h = None
        self.or_l = None
        self.rth_close_prev = None
        self.rth_last_c = None
        self.gaps = deque(maxlen=20)
        self.ord = None

    def typ(self, tf: int, hour: int) -> float | None:
        d = self.absr[tf][_slot(tf, hour)]
        need = 5 * _per_day_slot(tf)
        if len(d) < need:
            return None
        v = float(np.median(d))
        return v if v > 0 else None


class Detector:
    def __init__(self, symbols, spreads: dict | None = None):
        self.st = {s: SymState(s) for s in symbols}
        self.med_spread = measured_spreads()
        self.live_spread = spreads if spreads is not None else {}

    def cost(self, sym: str, now_ms: int) -> tuple[float, float]:
        cls = classify(sym)
        sp = None
        ls = self.live_spread.get(sym)
        if ls and now_ms - ls[1] < 120_000 and ls[0] > 0:
            sp = ls[0]
        if sp is None:
            sp = self.med_spread.get(sym, DEFAULT_SPREAD[cls])
        return round(sp, 3), round(sp + 2 * TAKER_BP[cls], 3)

    def _ev(self, s: SymState, ts_end: int, typ: str, tf, d: int, price: float, size, typ_bp, move_bp,
            level=None, vol_ratio=None) -> dict:
        sp, c = self.cost(s.sym, ts_end)
        return {"id": f"{s.sym}|{typ}|{ts_end}", "time_utc": pd.Timestamp(ts_end, unit="ms", tz="UTC").strftime("%Y-%m-%d %H:%M"),
                "ts": ts_end, "symbol": s.sym, "class": s.cls, "type": typ, "tf": tf, "dir": int(d),
                "price": price, "size_vs_typ": None if size is None else round(float(size), 2),
                "typ_bp": None if typ_bp is None else round(float(typ_bp), 2),
                "move_bp": None if move_bp is None else round(float(move_bp), 2),
                "level": level, "vol_ratio": None if vol_ratio is None else round(float(vol_ratio), 2),
                "spread_bp": sp, "cost_rt_bp": c, "session": session_label(ts_end)}

    def on_bar(self, sym: str, ts: int, o: float, h: float, l: float, c: float, v: float) -> list[dict]:
        s = self.st[sym]
        evs: list[dict] = []
        end = ts + MIN
        hour = (ts // 3_600_000) % 24
        cost_rt = self.cost(sym, end)[1]
        gap_min = (ts - s.last_ts) / MIN if s.last_ts is not None else 0
        # ---- reopen gap
        if s.last_c and gap_min >= 60:
            t60 = s.typ(60, hour)
            mv = 1e4 * math.log(c / s.last_c)
            if t60 and abs(mv) >= 2 * t60 and abs(mv) >= 2 * cost_rt:
                evs.append(self._ev(s, end, "reopen_gap", None, np.sign(mv), c, abs(mv) / t60, t60, mv,
                                    level=s.last_c))
            for tf in TFS:  # don't treat the gap as a candle move
                s.prev_close[tf] = (None, None)
        # ---- day levels
        ordn, mny, wd = ny_parts(ts)
        if s.rth_based:
            in_rth = 570 <= mny < 960 and wd < 5
            # the cash session that just ended becomes the prior-day level (at 16:00 NY, or at the
            # next session's open if no bar came in between)
            if s.day_h > -math.inf and (not in_rth or s.day_key != ordn):
                s.pd_h, s.pd_l = s.day_h, s.day_l
                s.rth_close_prev = s.rth_last_c
                s.day_h, s.day_l = -math.inf, math.inf
                s.flags, s.breach = {}, {}
            if in_rth and s.day_key != ordn:
                s.day_key, s.or_h, s.or_l = ordn, None, None
                s.flags.pop("orb", None)
            if in_rth:
                s.day_h, s.day_l = max(s.day_h, h), min(s.day_l, l)
                s.rth_last_c = c
        else:
            dkey = ts // 86_400_000
            if s.day_key != dkey:
                if s.day_key is not None and s.day_h > -math.inf:
                    s.pd_h, s.pd_l = s.day_h, s.day_l
                s.day_key, s.day_h, s.day_l = dkey, -math.inf, math.inf
                s.flags, s.breach = {}, {}
            s.day_h, s.day_l = max(s.day_h, h), min(s.day_l, l)
        t60 = s.typ(60, hour)
        # ---- prior-day sweeps
        if s.pd_h is not None and t60:
            for name, lvl, d in (("pdh", s.pd_h, 1), ("pdl", s.pd_l, -1)):
                hit = h > lvl if d > 0 else l < lvl
                if hit and name not in s.flags:
                    s.flags[name] = 1
                    s.breach[name] = ts
                    pen = 1e4 * abs((h if d > 0 else l) / lvl - 1)
                    evs.append(self._ev(s, end, f"{name}_break", None, d, c, pen / t60, t60, pen, level=lvl))
                elif name in s.flags and f"{name}_rc" not in s.flags and ts - s.breach[name] <= 30 * MIN:
                    back = c < lvl if d > 0 else c > lvl
                    if back and ts > s.breach[name] - 1:
                        s.flags[f"{name}_rc"] = 1
                        pen = 1e4 * abs(c / lvl - 1)
                        evs.append(self._ev(s, end, f"{name}_reclaim", None, -d, c, None, t60, pen, level=lvl))
        # ---- cash-session events (index/stock)
        if s.rth_based and wd < 5:
            if mny == 570 and s.rth_close_prev:
                gap = 1e4 * math.log(c / s.rth_close_prev)
                if len(s.gaps) >= 5:
                    tg = float(np.median(np.abs(s.gaps)))
                    if tg > 0 and abs(gap) >= 2 * tg and abs(gap) >= 2 * cost_rt:
                        evs.append(self._ev(s, end, "gap_open", None, np.sign(gap), c, abs(gap) / tg, tg, gap,
                                            level=s.rth_close_prev))
                s.gaps.append(gap)
            if 570 <= mny < 585:
                s.or_h = h if s.or_h is None else max(s.or_h, h)
                s.or_l = l if s.or_l is None else min(s.or_l, l)
            elif 585 <= mny < 900 and s.or_h is not None and "orb" not in s.flags:
                t15 = s.typ(5, hour)
                for d, cond, lvl in ((1, c > s.or_h, s.or_h), (-1, c < s.or_l, s.or_l)):
                    if cond:
                        s.flags["orb"] = 1
                        orr = 1e4 * (s.or_h / s.or_l - 1)
                        tt = t60 or t15
                        evs.append(self._ev(s, end, "orb_up" if d > 0 else "orb_down", 15, d, c,
                                            (orr / tt) if tt else None, tt, orr, level=lvl))
                        break
        # ---- clock-aligned candles
        for tf, K in TFS.items():
            cd = s.cand[tf]
            start = ts - ts % (tf * MIN)
            if cd is None or cd[0] != start:
                cd = [start, o, h, l, c, 0, 0.0]
                s.cand[tf] = cd
            cd[2], cd[3], cd[4] = max(cd[2], h), min(cd[3], l), c
            cd[5] += 1
            cd[6] += v
            if end % (tf * MIN) == 0:
                pe, pc = s.prev_close[tf]
                ref = pc if pe == start else cd[1]
                s.prev_close[tf] = (end, c)
                if cd[5] < 0.8 * tf:
                    continue
                mv = 1e4 * math.log(c / ref)
                hr = (start // 3_600_000) % 24
                ty = s.typ(tf, hr)
                vr = None
                if tf == 30:
                    if len(s.vol30) >= 48 and cd[6] > 0:
                        med = float(np.median(s.vol30))
                        vr = cd[6] / med if med > 0 else None
                    s.vol30.append(cd[6])
                if ty and abs(mv) >= K * ty and abs(mv) >= 2 * cost_rt:
                    key = f"x{tf}"
                    if s.last_ev.get(key, -1) < start - tf * MIN:  # not a continuation of the last one
                        evs.append(self._ev(s, end, f"extreme_{tf}m", tf, np.sign(mv), c, abs(mv) / ty, ty, mv,
                                            vol_ratio=vr))
                    s.last_ev[key] = start
                s.absr[tf][_slot(tf, hr)].append(abs(mv))
        s.last_ts, s.last_c = ts, c
        return evs


# ---------------------------------------------------------------- journal
class Journal:
    def __init__(self, path: Path, fresh: bool = False):
        self.path = path
        if path.exists() and not fresh:
            self.df = pd.read_csv(path)
            for c_ in COLS:
                if c_ not in self.df:
                    self.df[c_] = np.nan
        else:
            self.df = pd.DataFrame(columns=COLS)
        self.rows: list[dict] = self.df.to_dict("records")
        self.ids = {r["id"] for r in self.rows}
        self.pending = defaultdict(list)  # symbol -> [(row_idx, horizon, target_end_ts)]
        for i, r in enumerate(self.rows):
            for k in HORIZONS:
                if pd.isna(r.get(f"fwd{k}_bp")):
                    self.pending[r["symbol"]].append((i, k, int(r["ts"]) + k * MIN))
        self.dirty = False

    def add(self, ev: dict):
        if ev["id"] in self.ids:
            return False
        self.ids.add(ev["id"])
        for k in HORIZONS:
            for x in ("bp", "typ", "net"):
                ev[f"fwd{k}_{x}"] = np.nan
        self.rows.append(ev)
        i = len(self.rows) - 1
        for k in HORIZONS:
            self.pending[ev["symbol"]].append((i, k, int(ev["ts"]) + k * MIN))
        self.dirty = True
        return True

    def on_bar(self, sym: str, ts: int, c: float, prev_c: float | None):
        """Fill horizons whose target time is reached by this bar (end = ts + 1m)."""
        pend = self.pending.get(sym)
        if not pend:
            return
        end = ts + MIN
        keep = []
        for i, k, tgt in pend:
            if end < tgt:
                keep.append((i, k, tgt))
                continue
            px = c if end == tgt or prev_c is None else prev_c
            if end - tgt > 4 * 86_400_000:
                px = None  # too late to be meaningful
            r = self.rows[i]
            if px:
                fb = r["dir"] * 1e4 * math.log(px / float(r["price"]))
                r[f"fwd{k}_bp"] = round(fb, 2)
                typ = r.get("typ_bp")
                r[f"fwd{k}_typ"] = round(fb / float(typ), 3) if typ and not pd.isna(typ) and float(typ) > 0 else np.nan
                r[f"fwd{k}_net"] = round(fb - float(r["cost_rt_bp"]), 2)
            self.dirty = True
        self.pending[sym] = keep

    def save(self):
        if not self.dirty:
            return
        df = pd.DataFrame(self.rows, columns=COLS)
        tmp = self.path.with_suffix(".tmp")
        df.to_csv(tmp, index=False)
        os.replace(tmp, self.path)
        self.dirty = False


# ---------------------------------------------------------------- data access
_REST_GAP = [0.0]


def _rest(path, **params):
    """Throttled (<= 60/min) wrapper around vest._get for the scanner's own REST use."""
    from . import vest
    w = 1.0 - (time.time() - _REST_GAP[0])
    if w > 0:
        time.sleep(w)
    _REST_GAP[0] = time.time()
    return vest._get(path, **params)


def history(sym: str, days: float, echo=print) -> pd.DataFrame:
    """Cached parquet (data/vest) + REST top-up (newest bars), last `days` days, closed bars only."""
    from . import vest
    now = int(time.time() * 1000)
    start = now - int(days * 86_400_000)
    parts = []
    p = vest.VDATA / f"{sym}_1m.parquet"
    last = start
    if p.exists():
        c = pd.read_parquet(p)
        c = c[c["ts"] >= start]
        if len(c):
            parts.append(c[["ts", "o", "h", "l", "c", "v"]])
            last = int(c["ts"].max())
    else:
        start = now - int(min(days, 7) * 86_400_000)  # no cache: 7 days is enough for the typicals
        last = start
    rows = []
    end = None
    for _ in range(200):  # page back from now until we reach the cache (or start)
        d = _rest("/v2/klines/history", symbol=sym, interval="1m", **({"endTime": end} if end else {}))["data"]
        if not d:
            break
        rows += d
        oldest = min(int(r[0]) for r in d)
        if oldest <= last:
            break
        end = oldest - 1
    if rows:
        f = pd.DataFrame([r[:6] for r in rows], columns=["ts", "o", "h", "l", "c", "v"]).astype(float)
        f["ts"] = f["ts"].astype("int64")
        parts.append(f)
    if not parts:
        return pd.DataFrame(columns=["ts", "o", "h", "l", "c", "v"])
    df = pd.concat(parts).sort_values("ts").drop_duplicates("ts", keep="last")
    return df[(df["ts"] + MIN <= now) & (df["ts"] >= start)].reset_index(drop=True)


def feed(det: Detector, jr: Journal, sym: str, df: pd.DataFrame, emit: bool) -> int:
    n = 0
    st = det.st[sym]
    for ts, o, h, l, c, v in df[["ts", "o", "h", "l", "c", "v"]].itertuples(index=False):
        ts = int(ts)
        if st.last_ts is not None and ts <= st.last_ts:
            continue
        prev_c = st.last_c
        evs = det.on_bar(sym, ts, float(o), float(h), float(l), float(c), float(v))
        jr.on_bar(sym, ts, float(c), prev_c)
        if emit:
            for e in evs:
                n += jr.add(e)
    return n


# ---------------------------------------------------------------- modes
def replay(symbols=None, out: Path = REPLAY):
    from . import vest
    mk = _symbols(symbols)
    det = Detector(mk, spreads={})
    jr = Journal(out, fresh=True)
    for s in mk:
        p = vest.VDATA / f"{s}_1m.parquet"
        if not p.exists():
            print("no cache for", s); continue
        df = pd.read_parquet(p)
        n = feed(det, jr, s, df, emit=True)
        print(f"{s}: {len(df)} bars, {n} events", flush=True)
    jr.save()
    print("wrote", out, len(jr.rows), "events")
    return pd.DataFrame(jr.rows, columns=COLS)


def _symbols(symbols=None) -> list[str]:
    if symbols:
        return list(symbols)
    p = DATA / "vest_markets.csv"
    if p.exists():
        return list(pd.read_csv(p)["symbol"])
    from . import vest
    m = vest.markets()
    m.to_csv(p, index=False)
    return list(m["symbol"])


def live(symbols=None, minutes: float | None = None, depth: bool = True, warm_days: float = 21):
    import websockets
    from . import vest
    syms = _symbols(symbols)
    spreads: dict = {}
    det = Detector(syms, spreads=spreads)
    jr = Journal(JOURNAL)
    log = DATA / "scanner.log"

    def echo(msg):
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())} {msg}"
        print(line, flush=True)
        with open(log, "a") as f:
            f.write(line + "\n")

    echo(f"scanner start: {len(syms)} markets, journal {JOURNAL} ({len(jr.rows)} events so far)")
    for s in syms:
        try:
            df = history(s, warm_days)
            feed(det, jr, s, df, emit=False)  # warm-up: no new events, but fills pending horizons
        except Exception as e:
            echo(f"warm-up failed for {s}: {e!r}")
    jr.save()
    echo("warm-up done")
    stats = {"bars": 0, "events": 0, "depth": 0}

    async def backfill(sym, last_ts, ts):
        try:
            d = await asyncio.to_thread(_rest, "/v2/klines", symbol=sym, interval="1m")
            f = pd.DataFrame([r[:6] for r in d["data"]], columns=["ts", "o", "h", "l", "c", "v"]).astype(float)
            f["ts"] = f["ts"].astype("int64")
            f = f[(f["ts"] > last_ts) & (f["ts"] < ts)].sort_values("ts")
            n = feed(det, jr, sym, f, emit=True)
            if len(f):
                echo(f"{sym}: backfilled {len(f)} bars ({n} events)")
        except Exception as e:
            echo(f"{sym}: backfill failed {e!r}")

    async def ws_loop(stop: asyncio.Event):
        chans = [f"{s}@kline_1m" for s in syms] + ([f"{s}@depth" for s in syms] if depth else [])
        backoff, pid = 1, 1
        while not stop.is_set():
            try:
                async with websockets.connect(vest.WS, ping_interval=None, open_timeout=20, max_size=2**23) as ws:
                    pid += 1
                    await ws.send(json.dumps({"method": "SUBSCRIBE", "params": chans, "id": pid}))
                    echo(f"ws connected, {len(chans)} channels")
                    backoff, last_ping, last_msg = 1, time.time(), time.time()
                    while not stop.is_set():
                        if time.time() - last_ping >= 15:
                            pid += 1
                            await ws.send(json.dumps({"method": "PING", "params": [], "id": pid}))
                            last_ping = time.time()
                        try:
                            raw = await asyncio.wait_for(ws.recv(), timeout=2)
                        except asyncio.TimeoutError:
                            if time.time() - last_msg > 90:
                                raise ConnectionError("no messages for 90 s")
                            continue
                        last_msg = time.time()
                        m = json.loads(raw)
                        ch = m.get("channel")
                        if not ch or "@" not in ch:
                            continue
                        sym, kind = ch.split("@", 1)
                        if sym not in det.st:
                            continue
                        data = m.get("data") or {}
                        if kind == "depth":
                            b, a = data.get("bids"), data.get("asks")
                            if b and a:
                                bid, ask = float(b[0][0]), float(a[0][0])
                                if ask > bid > 0:
                                    spreads[sym] = (2e4 * (ask - bid) / (ask + bid), int(time.time() * 1000))
                                    stats["depth"] += 1
                            continue
                        prev = data.get("previous")
                        if not prev:
                            continue
                        ts = int(prev[0])
                        st = det.st[sym]
                        if st.last_ts is not None and ts <= st.last_ts:
                            continue
                        if st.last_ts is not None and ts > st.last_ts + MIN and ts - st.last_ts < 6 * 3_600_000:
                            await backfill(sym, st.last_ts, ts)
                        f = pd.DataFrame([[ts] + [float(x) for x in prev[1:6]]], columns=["ts", "o", "h", "l", "c", "v"])
                        before = len(jr.rows)
                        feed(det, jr, sym, f, emit=True)
                        stats["bars"] += 1
                        for e in jr.rows[before:]:
                            stats["events"] += 1
                            echo(f"EVENT {e['time_utc']} {sym} {e['type']} dir={e['dir']:+d} size={e['size_vs_typ']} "
                                 f"move={e['move_bp']}bp typ={e['typ_bp']}bp cost={e['cost_rt_bp']}bp")
            except Exception as e:
                if stop.is_set():
                    break
                echo(f"ws disconnected ({type(e).__name__}: {e}); reconnect in {backoff}s")
                try:
                    await asyncio.wait_for(stop.wait(), timeout=backoff)
                except asyncio.TimeoutError:
                    pass
                backoff = min(backoff * 2, 60)

    async def timer(stop: asyncio.Event):
        t0 = last_save = last_hb = time.time()
        while not stop.is_set():
            await asyncio.sleep(1)
            now = time.time()
            if now - last_save >= 30:
                jr.save(); last_save = now
            if now - last_hb >= 600:
                pend = sum(len(v) for v in jr.pending.values())
                echo(f"heartbeat: {stats['bars']} bars, {stats['events']} new events, {stats['depth']} book updates, "
                     f"{len(jr.rows)} journal rows, {pend} pending horizons")
                last_hb = now
            if minutes and now - t0 >= minutes * 60:
                stop.set()

    async def main():
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sg in (_signal.SIGINT, _signal.SIGTERM):
            try:
                loop.add_signal_handler(sg, stop.set)
            except (NotImplementedError, RuntimeError):
                pass
        await asyncio.gather(ws_loop(stop), timer(stop))

    asyncio.run(main())
    jr.save()
    echo(f"scanner stop: {stats['bars']} bars, {stats['events']} new events, {len(jr.rows)} journal rows")


def summary(path: Path = JOURNAL) -> pd.DataFrame:
    """Per event type: n, mean forward return (bp, typ units, net) at each horizon."""
    df = pd.read_csv(path)
    agg = {"n": ("id", "size")}
    for k in HORIZONS:
        agg[f"fwd{k}_bp"] = (f"fwd{k}_bp", "mean")
        agg[f"fwd{k}_net"] = (f"fwd{k}_net", "mean")
        agg[f"n{k}"] = (f"fwd{k}_bp", "count")
    return df.groupby(["type"]).agg(**agg).round(2)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--minutes", type=float, default=None, help="stop after N minutes (default: run forever)")
    ap.add_argument("--symbols", nargs="*", help="subset of Vest symbols (default: all markets)")
    ap.add_argument("--no-depth", action="store_true", help="don't subscribe to order books (spread)")
    ap.add_argument("--warm-days", type=float, default=21)
    ap.add_argument("--replay", action="store_true", help="run detectors over cached history instead")
    ap.add_argument("--summary", action="store_true", help="print per-type forward-return summary")
    a = ap.parse_args()
    if a.summary:
        pd.set_option("display.width", 250)
        print(summary(REPLAY if a.replay else JOURNAL).to_string())
    elif a.replay:
        replay(a.symbols)
    else:
        live(a.symbols, a.minutes, depth=not a.no_depth, warm_days=a.warm_days)
