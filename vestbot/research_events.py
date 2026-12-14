"""Build a pooled dataset of loose sweep events + context features + outcomes.

Used to discover which CONDITIONS give sweep reversals an edge, choosing filters on the
in-sample period (2025) and checking them on the out-of-sample period (2026).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import backtest as B
from . import data
from .strategies import TF_MIN, atr, resample, _entry_idx

SYMS = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "BNBUSDT", "SUIUSDT"]


def events(df1m: pd.DataFrame, tf="5min", lookback=48, min_age=6, buf_atr=0.1) -> pd.DataFrame:
    b = resample(df1m, tf)
    a = atr(b)
    win = lookback - min_age + 1
    hi_lvl = b["h"].rolling(win).max().shift(min_age)
    lo_lvl = b["l"].rolling(win).min().shift(min_age)
    recent_hi = b["h"].rolling(min_age - 1).max().shift(1)
    recent_lo = b["l"].rolling(min_age - 1).min().shift(1)
    rng = (b["h"] - b["l"]).replace(0, np.nan)
    ema = b["c"].ewm(span=96, adjust=False).mean()
    ema_slow = b["c"].ewm(span=288, adjust=False).mean()
    vol_ma = b["v"].rolling(48).mean().shift(1)
    day = b.index.floor("D")
    day_hi = b["h"].groupby(day).cummax().groupby(day).shift(1)
    day_lo = b["l"].groupby(day).cummin().groupby(day).shift(1)
    # daily ATR proxy for regime: today's range so far vs 20-day avg range
    d_rng = (df1m["h"].groupby(df1m.index.floor("D")).max() - df1m["l"].groupby(df1m.index.floor("D")).min())
    d_rng_avg = d_rng.rolling(20).mean().shift(1)
    out = []
    for side in (-1, 1):
        if side == -1:
            lvl, ext, recent = hi_lvl, b["h"], recent_hi
            pen = b["h"] - hi_lvl
            m = (recent < lvl) & (pen > 0) & (b["c"] < lvl)
            wick = (b["h"] - b["c"]) / rng
            major = b["h"] > day_hi  # sweep also takes out the day's high so far
        else:
            lvl, ext, recent = lo_lvl, b["l"], recent_lo
            pen = lo_lvl - b["l"]
            m = (recent > lvl) & (pen > 0) & (b["c"] > lvl)
            wick = (b["c"] - b["l"]) / rng
            major = b["l"] < day_lo
        m = m.fillna(False).to_numpy()
        t = b.index[m]
        f = pd.DataFrame(index=t)
        f["side"] = side
        f["stop"] = (ext + (-side) * buf_atr * a).to_numpy()[m]
        f["idx"] = _entry_idx(df1m, t, tf)
        f["pen_atr"] = (pen / a).to_numpy()[m]
        f["wick"] = wick.to_numpy()[m]
        f["vol_x"] = (b["v"] / vol_ma).to_numpy()[m]
        # +ve = sweep is WITH the short-term trend extension (fading the trend); -ve = against
        f["trend"] = (-side * (b["c"] - ema) / a).to_numpy()[m]
        f["trend_slow"] = (-side * (b["c"] - ema_slow) / a).to_numpy()[m]
        f["mom12"] = (-side * (b["c"].shift(1) - b["c"].shift(13)) / a).to_numpy()[m]
        f["major"] = major.to_numpy()[m].astype(int)
        f["atr_bp"] = (1e4 * a / b["c"]).to_numpy()[m]
        f["day_rng_x"] = ((b["h"].groupby(day).cummax() - b["l"].groupby(day).cummin()).to_numpy()[m]
                          / d_rng_avg.reindex(day).to_numpy()[m])
        f["hour"] = t.hour
        f["dow"] = t.dayofweek
        out.append(f)
    ev = pd.concat(out).sort_values("idx")
    ev = ev.replace([np.inf, -np.inf], np.nan).dropna()
    return ev.reset_index(names="t")


FEATS = ["pen_atr", "wick", "vol_x", "trend", "trend_slow", "mom12", "major", "atr_bp",
         "day_rng_x", "hour", "dow"]


def build(tf="5min", target_r=2.0, max_bars=60, syms=SYMS, **kw) -> pd.DataFrame:
    zero = B.ZERO
    allr = []
    for s in syms:
        df = data.load(s)
        ev = events(df, tf=tf, **kw)
        tr = B.simulate(df, ev, target_r=target_r, max_bars=max_bars, costs=zero,
                        min_risk_bp=0, overlap=True, keep_cols=tuple(FEATS) + ("t",))
        tr["sym"] = s
        allr.append(tr)
    d = pd.concat(allr, ignore_index=True)
    d["oos"] = d["time"] >= pd.Timestamp("2026-01-01", tz="UTC")
    # approximate cost of a round trip in R (market in, taker out) under default costs
    c = B.CLASS_COSTS["crypto"]
    d["costR"] = (2 * c.taker + 2 * c.half_spread + c.entry_slip) * 1e4 / d["risk_bp"]
    return d


def bucket_report(d: pd.DataFrame, feat: str, q: int = 5) -> pd.DataFrame:
    is_ = d[~d.oos]
    edges = np.unique(np.quantile(is_[feat], np.linspace(0, 1, q + 1)))
    if len(edges) < 3:
        edges = np.unique(np.concatenate([[-np.inf], np.sort(is_[feat].unique()), [np.inf]]))
    cut = pd.cut(d[feat], edges, include_lowest=True, duplicates="drop")
    g = d.groupby([cut, "oos"], observed=True)["r"].agg(["mean", "count"]).unstack("oos")
    g.columns = [f"{a}_{'OOS' if b else 'IS'}" for a, b in g.columns]
    return g.round(3)
