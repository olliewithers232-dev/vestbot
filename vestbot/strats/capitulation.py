"""The user's entry, as a rule: CAPITULATION SWEEP of a multi-hour low (user's BTC trade 2026-12-13 16:39 UTC).

A 1m bar trades below the lowest low of the prior `lookback_h` hours (that low must be at least
`min_age` minutes old and untouched since) on a VOLUME CLIMAX (bar volume >= vmult x the median
1m volume of the prior 6h), without sweeping deeper than `max_depth` (fraction of price).
-> BUY at the next 1m open; stop below the sweep low (- buf), at least `min_stop` away;
target `target_r` R, time exit `hold` minutes. Mirror for highs (short) with sides='both'.
Literature: high-volume down-bursts tend to reverse (Christensen, Oomen & Reno 2022).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def signals(df1m: pd.DataFrame, lookback_h=12, min_age=60, vmult=8.0, max_depth=0.005,
            buf=0.0015, min_stop=0.0035, hold=360, sides="long", cooldown=60) -> pd.DataFrame:
    L, H, V, O = df1m["l"], df1m["h"], df1m["v"], df1m["o"].to_numpy()
    win = lookback_h * 60
    vmed = V.rolling(360, min_periods=120).median().shift(1)
    rows = []
    for side in ((1, -1) if sides == "both" else (1,)):
        if side == 1:
            lvl = L.rolling(win - min_age, min_periods=win // 2).min().shift(min_age)
            recent = L.rolling(min_age - 1).min().shift(1)
            ok = (recent > lvl) & (L < lvl) & ((lvl - L) / lvl <= max_depth)
            ext = L
        else:
            lvl = H.rolling(win - min_age, min_periods=win // 2).max().shift(min_age)
            recent = H.rolling(min_age - 1).max().shift(1)
            ok = (recent < lvl) & (H > lvl) & ((H - lvl) / lvl <= max_depth)
            ext = H
        ok &= V >= vmult * vmed
        idx = np.where(ok.fillna(False).to_numpy())[0]
        last = -10**9
        for i in idx:
            if i - last < cooldown or i + 1 >= len(O):
                continue
            last = i
            e = O[i + 1]
            stop = ext.iat[i] * (1 - side * buf)
            if (e - stop) * side < e * min_stop:
                stop = e * (1 - side * min_stop)
            rows.append((i + 1, side, stop, hold, df1m.index[i], float(lvl.iat[i])))
    out = pd.DataFrame(rows, columns=["idx", "side", "stop", "max_bars", "sweep_t", "level"])
    return out.sort_values("idx").reset_index(drop=True)
