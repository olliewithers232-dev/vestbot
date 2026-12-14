"""The user's original idea, taken literally: BUY LIQUIDITY-SWEEP PEAKS AND RIDE THE CANDLE.

A candle on timeframe `tf` sweeps a liquidity peak (the highest high of the prior `lookback` bars,
at least `min_age` bars old and untouched since) and CLOSES beyond it with a strong body
(> k x ATR14), optionally on a volume spike (> vm x median volume of the prior 100 bars).
Enter in the candle's direction at the next 1m open and ride it for `hold` minutes.
Protective stop: the candle's opposite extreme ('ext') or its midpoint ('mid'), at least min_bp
away. The mirror trade (sweep of a trough -> short) is included unless sides='long'.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..strategies import TF_MIN, atr, resample


def signals(df1m: pd.DataFrame, tf="1min", lookback=60, min_age=5, k=1.5, vm=0.0,
            stop="ext", hold=5, min_bp=10.0, sides="both") -> pd.DataFrame:
    b = resample(df1m, tf)
    a = atr(b).shift(1)
    win = lookback - min_age + 1
    hi = b["h"].rolling(win).max().shift(min_age)
    lo = b["l"].rolling(win).min().shift(min_age)
    rec_hi = b["h"].rolling(min_age - 1).max().shift(1)
    rec_lo = b["l"].rolling(min_age - 1).min().shift(1)
    body = b["c"] - b["o"]
    strong = body.abs() > k * a
    if vm > 0:
        vmed = b["v"].rolling(100, min_periods=50).median().shift(1)
        strong &= b["v"] > vm * vmed
    up = (rec_hi < hi) & (b["h"] > hi) & (b["c"] > hi) & (body > 0) & strong
    dn = (rec_lo > lo) & (b["l"] < lo) & (b["c"] < lo) & (body < 0) & strong
    if sides == "long":
        dn[:] = False
    rows = []
    close_t = b.index + pd.Timedelta(minutes=TF_MIN[tf])
    ent = np.searchsorted(df1m.index.values, close_t.values)
    O = df1m["o"].to_numpy()
    for mask, side in ((up.fillna(False).to_numpy(), 1), (dn.fillna(False).to_numpy(), -1)):
        if not mask.any():
            continue
        idx = ent[mask]
        ok = idx < len(O)
        idx = idx[ok]
        hh, ll = b["h"].to_numpy()[mask][ok], b["l"].to_numpy()[mask][ok]
        far = ll if side == 1 else hh
        st = far if stop == "ext" else (hh + ll) / 2
        e = O[idx]
        dist = np.maximum((e - st) * side, e * min_bp / 1e4)
        rows.append(pd.DataFrame({"idx": idx, "side": side, "stop": e - side * dist,
                                  "max_bars": hold}))
    if not rows:
        return pd.DataFrame(columns=["idx", "side", "stop", "max_bars"])
    return pd.concat(rows).sort_values("idx").reset_index(drop=True)
