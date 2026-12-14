"""Crypto family (BTC, ETH, SOL; Binance USD-M 1m proxy for Vest perps).

Ideas (grids fixed before looking at results, see brain/strategies/crypto.md):
  shock    : large-candle reversal vs continuation on 15m/60m bars (|body| > k x ATR14)
  cascade  : liquidation-cascade proxy = large candle AND volume spike; fade vs continuation
  tod      : intraday time-series momentum into the 00:00 UTC daily close
             (Shen, Urquhart & Wang 2022; Wen et al. 2022)
  pdr      : breakout of the prior UTC day's range on 1h/4h closes, ATR stop, optional
             daily trend filter (Hudson & Urquhart 2021; Liu & Tsyvinski 2021)
All signals: idx = 1m bar whose OPEN is the entry (strictly after the decision bar closes).
Every stop is at least MIN_STOP_BP from the entry estimate so costs stay <= ~0.1R.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_STOP_BP = 50.0


def _resample(df: pd.DataFrame, minutes: int) -> pd.DataFrame:
    r = df.resample(f"{minutes}min", label="left", closed="left").agg(
        {"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}).dropna()
    return r


def _atr(b: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = b["c"].shift(1)
    tr = pd.concat([b["h"] - b["l"], (b["h"] - pc).abs(), (b["l"] - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def _entry_idx(df: pd.DataFrame, ts: pd.DatetimeIndex) -> np.ndarray:
    """1m index of the first bar at or after ts (ts = decision bar close)."""
    return df.index.searchsorted(ts, side="left")


def _widen(entry: np.ndarray, stop: np.ndarray, side: np.ndarray, min_bp: float) -> np.ndarray:
    dist = np.maximum((entry - stop) * side, entry * min_bp / 1e4)
    return entry - side * dist


def _finish(df, idx, side, stop, extra=None):
    ok = idx < len(df)
    out = pd.DataFrame({"idx": idx[ok], "side": side[ok].astype(int), "stop": stop[ok]})
    if extra:
        for k, v in extra.items():
            out[k] = np.asarray(v)[ok]
    return out.sort_values("idx").reset_index(drop=True)


# ---------------------------------------------------------------- idea 1: shock
def signals_shock(df1m: pd.DataFrame, tf: int = 60, k: float = 3.0, mode: str = "fade",
                  vol_mult: float = 0.0, buf_atr: float = 0.25, min_bp: float = MIN_STOP_BP):
    """A closed `tf`-minute bar whose body |c-o| exceeds k x ATR14 (ATR of the PREVIOUS 14 bars).
    Optional vol_mult: bar volume must also exceed vol_mult x median volume of the prior 7 days.
    fade: trade against the bar, stop beyond the bar extreme + buf_atr x ATR (>= min_bp).
    cont: trade with the bar, same stop distance on the other side (symmetric risk)."""
    b = _resample(df1m, tf)
    atr = _atr(b).shift(1)
    body = b["c"] - b["o"]
    cond = body.abs() > k * atr
    if vol_mult > 0:
        nwin = int(7 * 1440 / tf)
        vmed = b["v"].rolling(nwin, min_periods=nwin // 2).median().shift(1)
        cond &= b["v"] > vol_mult * vmed
    ev = b[cond.fillna(False)]
    if len(ev) == 0:
        return pd.DataFrame(columns=["idx", "side", "stop"])
    a = atr[cond.fillna(False)].to_numpy()
    idx = _entry_idx(df1m, ev.index + pd.Timedelta(minutes=tf))
    idx = np.minimum(idx, len(df1m) - 1)
    entry = df1m["o"].to_numpy()[idx]
    up = (ev["c"] > ev["o"]).to_numpy()
    fade_side = np.where(up, -1, 1)
    extreme = np.where(up, ev["h"].to_numpy(), ev["l"].to_numpy())
    fade_stop = extreme - fade_side * buf_atr * a
    fade_stop = _widen(entry, fade_stop, fade_side, min_bp)
    dist = (entry - fade_stop) * fade_side
    if mode == "fade":
        side, stop = fade_side, fade_stop
    else:
        side = -fade_side
        stop = entry - side * dist
    return _finish(df1m, idx, side, stop)


def signals_cascade(df1m, tf=15, k=2.0, vol_mult=3.0, mode="fade"):
    return signals_shock(df1m, tf=tf, k=k, mode=mode, vol_mult=vol_mult)


# ---------------------------------------------------------------- idea 3: time-of-day momentum
def signals_tod(df1m: pd.DataFrame, pred: str = "sofar", t_dec: str = "23:00",
                stop_atr: float = 1.0, min_abs_bp: float = 0.0, min_bp: float = MIN_STOP_BP):
    """Intraday time-series momentum into the UTC daily close.
    pred='first30': sign of the 00:00-00:30 UTC return; pred='sofar': 00:00 -> t_dec return.
    Enter at t_dec in that direction, time exit at 24:00 UTC (max_bars column).
    Stop = max(stop_atr x ATR14(1h), min_bp). Skip days with |predictor| < min_abs_bp."""
    h1 = _resample(df1m, 60)
    atr1h = _atr(h1)
    c = df1m["c"]; o = df1m["o"]
    hh, mm = map(int, t_dec.split(":"))
    days = pd.date_range(df1m.index[0].normalize(), df1m.index[-1].normalize(), freq="D")
    rows = []
    idx_all = df1m.index
    for d in days:
        t0 = d
        td = d + pd.Timedelta(hours=hh, minutes=mm)
        end = d + pd.Timedelta(days=1)
        i0 = idx_all.searchsorted(t0)
        ie = idx_all.searchsorted(td)
        iend = idx_all.searchsorted(end)
        if ie >= len(df1m) or i0 >= len(df1m) or idx_all[i0] != t0 or idx_all[ie] != td:
            continue
        p0 = o.iat[i0]
        if pred == "first30":
            i30 = idx_all.searchsorted(d + pd.Timedelta(minutes=30))
            p1 = o.iat[i30]
        else:
            p1 = o.iat[ie]  # open of the entry bar = close of the decision bar
        ret_bp = 1e4 * (p1 / p0 - 1)
        if ret_bp == 0 or abs(ret_bp) < min_abs_bp:
            continue
        side = 1 if ret_bp > 0 else -1
        # last fully closed 1h bar before td
        a = atr1h[atr1h.index <= td - pd.Timedelta(hours=1)]
        if len(a) == 0 or np.isnan(a.iat[-1]):
            continue
        entry = o.iat[ie]
        dist = max(stop_atr * a.iat[-1], entry * min_bp / 1e4)
        rows.append((ie, side, entry - side * dist, max(iend - 1 - ie, 1)))
    if not rows:
        return pd.DataFrame(columns=["idx", "side", "stop", "max_bars"])
    s = pd.DataFrame(rows, columns=["idx", "side", "stop", "max_bars"])
    return s


# ---------------------------------------------------------------- idea 4: prior-day range breakout
def signals_pdr(df1m: pd.DataFrame, tf: int = 60, stop_atr: float = 0.5, trend: str = "none",
                min_bp: float = MIN_STOP_BP):
    """First `tf`-bar close above the prior UTC day's high (long) / below its low (short) per day.
    Stop = stop_atr x daily ATR14 (as of the prior day close), >= min_bp.
    trend='sma20': longs only if prior daily close > SMA20 of daily closes, shorts if below."""
    d = _resample(df1m, 1440)
    datr = _atr(d)
    sma = d["c"].rolling(20).mean()
    prev = pd.DataFrame({"pdh": d["h"], "pdl": d["l"], "atr": datr, "pc": d["c"], "sma": sma})
    prev.index = prev.index + pd.Timedelta(days=1)  # known at the start of the next day
    b = _resample(df1m, tf)
    day = b.index.floor("D")
    pv = prev.reindex(day)
    pv.index = b.index
    o = df1m["o"].to_numpy()
    rows = []
    done = set()
    for ts, close, pdh, pdl, a, pc, sm in zip(b.index, b["c"].to_numpy(), pv["pdh"].to_numpy(),
                                              pv["pdl"].to_numpy(), pv["atr"].to_numpy(),
                                              pv["pc"].to_numpy(), pv["sma"].to_numpy()):
        if np.isnan(pdh) or np.isnan(a):
            continue
        dkey = ts.floor("D")
        for side, hit in ((1, close > pdh), (-1, close < pdl)):
            if not hit or (dkey, side) in done:
                continue
            done.add((dkey, side))
            if trend == "sma20":
                if np.isnan(sm) or (side == 1 and pc <= sm) or (side == -1 and pc >= sm):
                    continue
            i = df1m.index.searchsorted(ts + pd.Timedelta(minutes=tf))
            if i >= len(df1m):
                continue
            entry = o[i]
            dist = max(stop_atr * a, entry * min_bp / 1e4)
            rows.append((i, side, entry - side * dist))
    if not rows:
        return pd.DataFrame(columns=["idx", "side", "stop"])
    return pd.DataFrame(rows, columns=["idx", "side", "stop"]).sort_values("idx").reset_index(drop=True)


# ---------------------------------------------------------------- grids (fixed in advance)
def grid():
    """(idea, params, target_r, max_bars) for every config tested."""
    out = []
    for tf in (15, 60):
        for k in (2.0, 3.0, 4.0):
            for mode in ("fade", "cont"):
                for tr in (1.0, 2.0):
                    out.append(("shock", dict(tf=tf, k=k, mode=mode), tr, 16 * tf))
    for tf in (15, 60):
        for k in (1.5, 2.5):
            for vm in (3.0, 5.0):
                for mode in ("fade", "cont"):
                    out.append(("cascade", dict(tf=tf, k=k, vol_mult=vm, mode=mode), 1.5, 16 * tf))
    for pred in ("first30", "sofar"):
        for t in ("22:00", "23:00", "23:30"):
            for mab in (0.0, 100.0):
                out.append(("tod", dict(pred=pred, t_dec=t, stop_atr=1.0, min_abs_bp=mab), 50.0, 1440))
    for tf in (60, 240):
        for sa in (0.5, 1.0):
            for trend in ("none", "sma20"):
                for tr in (1.5, 3.0):
                    out.append(("pdr", dict(tf=tf, stop_atr=sa, trend=trend), tr, 2880))
    return out


SIGNALS = {"shock": signals_shock, "cascade": signals_cascade, "tod": signals_tod, "pdr": signals_pdr}

# Gate-passing (pooled BTC/ETH/SOL, RC.passes + >=70% positive neighbours), ranked by confidence.
# All three large-candle configs are ONE effect (60-80% of their events overlap): pick one.
FINALISTS = [
    {"idea": "cascade", "markets": ["BTC", "ETH", "SOL"],
     "params": {"tf": 60, "k": 2.5, "vol_mult": 5.0, "mode": "cont"}, "target_r": 1.5, "max_bars": 960,
     "note": "primary: large 1h candle + 5x volume -> CONTINUATION; survives 1-5 min entry delay (+0.04..+0.12R)"},
    {"idea": "shock", "markets": ["BTC", "ETH", "SOL"],
     "params": {"tf": 60, "k": 3.0, "mode": "cont"}, "target_r": 2.0, "max_bars": 960,
     "note": "same effect, best dev numbers but FRAGILE: +0.20R at 0-min delay, +0.00R at 1-min delay"},
    {"idea": "pdr", "markets": ["BTC", "ETH", "SOL"],
     "params": {"tf": 240, "stop_atr": 0.5, "trend": "sma20"}, "target_r": 3.0, "max_bars": 2880,
     "note": "low confidence: +0.065R, driven by shorts in 2026Q1, maxDD 42R pooled"},
]
