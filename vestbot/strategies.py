"""Liquidity-sweep signal generators.

Every generator returns a DataFrame with columns idx (1m bar to enter at), side, stop
and optionally tgt. Signals use only information available at the close of the signal bar.

Core pattern (short side; long is the mirror):
  a liquidity level exists above price (swing high / session high / prior-day high),
  a bar trades THROUGH it by a meaningful amount but CLOSES BACK BELOW it (failed breakout),
  -> short at the next bar open, stop just above the sweep wick, target in R multiples or the
     opposite liquidity.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

TF_MIN = {"1min": 1, "3min": 3, "5min": 5, "15min": 15, "30min": 30, "1h": 60, "4h": 240}


def resample(df1m: pd.DataFrame, tf: str) -> pd.DataFrame:
    if tf == "1min":
        return df1m[["o", "h", "l", "c", "v"]]
    return df1m[["o", "h", "l", "c", "v"]].resample(tf, label="left", closed="left").agg(
        {"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}).dropna()


def atr(b: pd.DataFrame, n: int = 14) -> pd.Series:
    pc = b["c"].shift(1)
    tr = pd.concat([b["h"] - b["l"], (b["h"] - pc).abs(), (b["l"] - pc).abs()], axis=1).max(axis=1)
    return tr.rolling(n).mean()


def _entry_idx(df1m: pd.DataFrame, bar_times: pd.DatetimeIndex, tf: str) -> np.ndarray:
    close_t = bar_times + pd.Timedelta(minutes=TF_MIN[tf])
    return np.searchsorted(df1m.index.values, close_t.values)


def _emit(df1m, b, tf, short_mask, long_mask, a, buf_atr, tgt_short=None, tgt_long=None):
    rows = []
    for mask, side, ext, tgt in ((short_mask, -1, b["h"], tgt_short), (long_mask, 1, b["l"], tgt_long)):
        m = mask.fillna(False).to_numpy()
        if not m.any():
            continue
        times = b.index[m]
        stop = (ext + (-side) * buf_atr * a).to_numpy()[m]
        d = pd.DataFrame({"idx": _entry_idx(df1m, times, tf), "side": side, "stop": stop, "t": times})
        if tgt is not None:
            d["tgt"] = tgt.to_numpy()[m]
        rows.append(d)
    if not rows:
        return pd.DataFrame(columns=["idx", "side", "stop"])
    return pd.concat(rows).sort_values("idx").reset_index(drop=True)


def _hours_mask(index: pd.DatetimeIndex, hours) -> np.ndarray:
    if hours is None:
        return np.ones(len(index), bool)
    return np.isin(index.hour, list(hours))


def swing_sweep(df1m, tf="5min", lookback=48, min_age=6, min_pen=0.05, max_pen=1.0,
                rej=0.5, buf_atr=0.1, hours=None, sides="both", trend_len=0):
    """Sweep of the highest high / lowest low of the prior `lookback` bars, where that
    extreme is at least `min_age` bars old and untouched since (a resting liquidity pool).
    min_pen/max_pen: penetration beyond the level in ATRs. rej: close must be in the
    far `rej` fraction of the bar (wick rejection). trend_len>0: only fade sweeps against a
    move that is counter to the slow trend (i.e. trade with the trend: short sweeps of highs
    only in downtrends)."""
    b = resample(df1m, tf)
    a = atr(b)
    win = lookback - min_age + 1
    hi_lvl = b["h"].rolling(win).max().shift(min_age)
    lo_lvl = b["l"].rolling(win).min().shift(min_age)
    recent_hi = b["h"].rolling(min_age - 1).max().shift(1)
    recent_lo = b["l"].rolling(min_age - 1).min().shift(1)
    rng = (b["h"] - b["l"]).replace(0, np.nan)
    hm = pd.Series(_hours_mask(b.index, hours), index=b.index)

    pen_s = b["h"] - hi_lvl
    short = ((recent_hi < hi_lvl) & (pen_s > min_pen * a) & (pen_s <= max_pen * a)
             & (b["c"] < hi_lvl) & ((b["h"] - b["c"]) / rng >= rej) & hm)
    pen_l = lo_lvl - b["l"]
    long = ((recent_lo > lo_lvl) & (pen_l > min_pen * a) & (pen_l <= max_pen * a)
            & (b["c"] > lo_lvl) & ((b["c"] - b["l"]) / rng >= rej) & hm)
    if trend_len:
        ma = b["c"].rolling(trend_len).mean()
        short &= b["c"] < ma
        long &= b["c"] > ma
    if sides == "long":
        short[:] = False
    elif sides == "short":
        long[:] = False
    return _emit(df1m, b, tf, short, long, a, buf_atr)


def _daily_levels(df1m, start_h, end_h):
    """High/low of the [start_h, end_h) UTC window each day, aligned to every 1m bar of
    that day AFTER the window closes (NaN before it)."""
    hrs = df1m.index.hour
    win = (hrs >= start_h) & (hrs < end_h)
    day = df1m.index.floor("D")
    w = df1m[win]
    hi = w["h"].groupby(w.index.floor("D")).max()
    lo = w["l"].groupby(w.index.floor("D")).min()
    return hi, lo, day


def level_sweep(df1m, kind="asia", tf="5min", trade_hours=range(7, 17), min_pen=0.05,
                max_pen=1.5, rej=0.4, buf_atr=0.1, target="R", first_only=True, sides="both"):
    """Sweep of a fixed daily level.
    kind='asia': 00:00-07:00 UTC range, traded during trade_hours.
    kind='pdhl': prior UTC day's high/low.
    target='R' uses fixed-R targets from the simulator; 'mid' targets the range midpoint,
    'opp' the opposite side of the range."""
    b = resample(df1m, tf)
    a = atr(b)
    bday = b.index.floor("D")
    if kind == "asia":
        hi, lo, _ = _daily_levels(df1m, 0, 7)
        hi_lvl = pd.Series(hi.reindex(bday).to_numpy(), index=b.index)
        lo_lvl = pd.Series(lo.reindex(bday).to_numpy(), index=b.index)
        valid = b.index.hour >= 7
    else:
        dh = df1m["h"].groupby(df1m.index.floor("D")).max().shift(1)
        dl = df1m["l"].groupby(df1m.index.floor("D")).min().shift(1)
        hi_lvl = pd.Series(dh.reindex(bday).to_numpy(), index=b.index)
        lo_lvl = pd.Series(dl.reindex(bday).to_numpy(), index=b.index)
        valid = np.ones(len(b), bool)
    hm = pd.Series(_hours_mask(b.index, trade_hours) & valid, index=b.index)
    rng = (b["h"] - b["l"]).replace(0, np.nan)
    # level must not have been traded through earlier today (fresh liquidity)
    day_hi_sofar = b["h"].where(hm).groupby(bday).cummax().groupby(bday).shift(1)
    day_lo_sofar = b["l"].where(hm).groupby(bday).cummin().groupby(bday).shift(1)
    fresh_s = (day_hi_sofar.isna() | (day_hi_sofar <= hi_lvl)) if first_only else True
    fresh_l = (day_lo_sofar.isna() | (day_lo_sofar >= lo_lvl)) if first_only else True
    pen_s = b["h"] - hi_lvl
    short = (fresh_s & (pen_s > min_pen * a) & (pen_s <= max_pen * a) & (b["c"] < hi_lvl)
             & ((b["h"] - b["c"]) / rng >= rej) & hm)
    pen_l = lo_lvl - b["l"]
    long = (fresh_l & (pen_l > min_pen * a) & (pen_l <= max_pen * a) & (b["c"] > lo_lvl)
            & ((b["c"] - b["l"]) / rng >= rej) & hm)
    if sides == "long":
        short[:] = False
    elif sides == "short":
        long[:] = False
    ts = tl = None
    if target == "mid":
        mid = (hi_lvl + lo_lvl) / 2
        ts, tl = mid, mid
    elif target == "opp":
        ts, tl = lo_lvl, hi_lvl
    return _emit(df1m, b, tf, short, long, a, buf_atr, ts, tl)
