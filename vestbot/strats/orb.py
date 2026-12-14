"""Opening-range strategies at the US cash open (09:30 New York), as traded by prop/ORB traders.
dir      : Zarattini, Barbon & Aziz (2023) 5-min ORB: OR candle bullish -> long at the next open,
           bearish -> short; stop at the opposite side of the OR; exit at target_r (10R) or the close.
breakout : after the OR, the first 1m CLOSE beyond the OR high/low -> enter at the next open in that
           direction; stop at the opposite side ('opp') or the OR midpoint ('mid'); exit target_r or close.
Returns signals with per-signal max_bars so everything is flat by 15:59 NY.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def signals(df1m: pd.DataFrame, or_min=5, mode="dir", stop="opp", last_entry="12:00") -> pd.DataFrame:
    ny = df1m.index.tz_convert("America/New_York")
    mins = ny.hour * 60 + ny.minute
    day = ny.normalize()
    O, H, L, C = (df1m[k].to_numpy() for k in ("o", "h", "l", "c"))
    le = int(last_entry[:2]) * 60 + int(last_entry[3:])
    rows = []
    for d in np.unique(day[(mins == 570)]):
        if pd.Timestamp(d).dayofweek >= 5:
            continue
        idx = np.where(day == d)[0]
        m = mins[idx]
        orr = idx[(m >= 570) & (m < 570 + or_min)]
        close_i = idx[m == 959]
        if len(orr) < or_min * 0.8 or not len(close_i):
            continue
        hi, lo = H[orr].max(), L[orr].min()
        end = close_i[0]
        if mode == "dir":
            o0, c0 = O[orr[0]], C[orr[-1]]
            if c0 == o0:
                continue
            side = 1 if c0 > o0 else -1
            e = orr[-1] + 1
            st = lo if side == 1 else hi
            rows.append((e, side, st, end - e))
        else:
            after = idx[(m >= 570 + or_min) & (m < le)]
            for i in after:
                side = 1 if C[i] > hi else (-1 if C[i] < lo else 0)
                if side:
                    e = i + 1
                    st = (lo if side == 1 else hi) if stop == "opp" else (hi + lo) / 2
                    rows.append((e, side, st, end - e))
                    break
    out = pd.DataFrame(rows, columns=["idx", "side", "stop", "max_bars"])
    return out[out.max_bars > 0].reset_index(drop=True)


def signals_session(df1m: pd.DataFrame, open_utc="08:00", or_min=15, stop="opp", entry_window_min=150,
                    hold_min=480) -> pd.DataFrame:
    """Opening-range breakout at any UTC session open (crypto trades 24/7): Asia 00:00, London 08:00."""
    h, mi = int(open_utc[:2]), int(open_utc[3:])
    t = df1m.index
    mins = t.hour * 60 + t.minute
    day = t.normalize()
    O, H, L, C = (df1m[k].to_numpy() for k in ("o", "h", "l", "c"))
    o0 = h * 60 + mi
    rows = []
    for d in np.unique(day[mins == o0]):
        idx = np.where(day == d)[0]
        m = mins[idx]
        orr = idx[(m >= o0) & (m < o0 + or_min)]
        if len(orr) < or_min * 0.8:
            continue
        hi, lo = H[orr].max(), L[orr].min()
        for i in idx[(m >= o0 + or_min) & (m < o0 + or_min + entry_window_min)]:
            side = 1 if C[i] > hi else (-1 if C[i] < lo else 0)
            if side:
                st = (lo if side == 1 else hi) if stop == "opp" else (hi + lo) / 2
                rows.append((i + 1, side, st, hold_min))
                break
    out = pd.DataFrame(rows, columns=["idx", "side", "stop", "max_bars"])
    return out[out.idx < len(df1m)].reset_index(drop=True)
