"""Tweezer bottoms / tops (user request 2026-12-16; brain F56). Pre-registered grid, honest fills.

Pattern on timeframe tf (bar k = the 2nd candle, decided at its close):
  bottom: candle k-1 red (c < o), candle k green (c > o), |low(k) - low(k-1)| <= 0.1 ATR14(tf)
  top:    mirror (green then red, equal highs)
Context:
  any     no filter
  drop    the move INTO the pattern >= 2 ATR: close 11 bars earlier minus the tweezer low (bottom)
  level   tweezer low within 0.25 ATR of a confirmed swing low (fractal n=3, last 100 bars) or of the
          previous UTC day's low (mirror for tops)  -- the user's 'flush into a previous low'
Entry:
  mkt     market at the next 1m open after the 2nd candle closes (half spread + slippage + taker)
  stop    buy-stop 1 tick above max(high k-1, high k), valid for the next 3 tf bars (fills at the
          trigger or the bar open if it gapped, + half spread + stop slippage + taker)
Stop: the tweezer low - 0.1 ATR. Target 1.5 / 2 / 3 R (resting limit). Max hold 48 tf bars.
Baseline: the mirror trade (opposite side, same stop distance) on the same bars.
Selection (fixed before running): dev (< 2026-07-01) n >= 60 and t >= 2.5, then holdout mean > 0, t > 1.
Run: python -m vestbot.research_tweezer
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd
from numba import njit

from vestbot import backtest as B
from vestbot.research_smc import MARKETS
from vestbot.strats.smc import _atr, _swings, resample

DEV_END = pd.Timestamp("2026-07-01", tz="UTC")


@njit(cache=True)
def _run(o, h, l, c, start, side, trig, stop, tgt_r, window, max_bars, mkt, half, slip_in, slip_stop, taker, through):
    n = len(start)
    out = np.full(n, np.nan)
    N = len(o)
    for k in range(n):
        i0 = start[k]
        if i0 >= N:
            continue
        s = side[k]
        if mkt:
            j = i0
            e = o[j] * (1 + s * (half + slip_in))
        else:
            j = -1
            for t in range(i0, min(i0 + window[k], N)):
                if (s > 0 and l[t] <= stop[k]) or (s < 0 and h[t] >= stop[k]):
                    break  # invalidated before triggering
                if (s > 0 and h[t] >= trig[k]) or (s < 0 and l[t] <= trig[k]):
                    j = t
                    break
            if j < 0:
                continue
            base = max(trig[k], o[j]) if s > 0 else min(trig[k], o[j])
            e = base * (1 + s * (half + slip_stop))
        risk = (e - stop[k]) * s
        if risk <= 0:
            continue
        tgt = e + s * tgt_r * risk
        px = np.nan
        fee_out = taker
        last = min(j + max_bars, N - 1)
        for t in range(j, last + 1):
            if (s > 0 and l[t] <= stop[k]) or (s < 0 and h[t] >= stop[k]):
                b = stop[k]
                if t > j:
                    b = min(stop[k], o[t]) if s > 0 else max(stop[k], o[t])
                px = b * (1 - s * (half + slip_stop))
                break
            if t > j and ((s > 0 and h[t] >= tgt * (1 + through)) or (s < 0 and l[t] <= tgt * (1 - through))):
                px = tgt
                fee_out = 0.0
                break
        if np.isnan(px):
            px = c[last] * (1 - s * half)
        out[k] = (s * (px - e) - taker * e - fee_out * px) / risk
    return out


def setups(df1m, tf):
    b = resample(df1m, tf)
    o, h, l, c = (b[x].to_numpy() for x in ("o", "h", "l", "c"))
    atr = _atr(b)
    hi_p, lo_p = _swings(h, l, 3)
    day = b.index.normalize()
    g = b.groupby(day)
    pdl = g.l.min().shift(1).reindex(day).to_numpy()
    pdh = g.h.max().shift(1).reindex(day).to_numpy()
    rows = []
    for k in range(12, len(b)):
        a = atr[k]
        if not np.isfinite(a) or a <= 0:
            continue
        for side in (1, -1):
            if side > 0:
                if not (c[k - 1] < o[k - 1] and c[k] > o[k] and abs(l[k] - l[k - 1]) <= 0.1 * a):
                    continue
                ext = min(l[k], l[k - 1])
                drop = c[k - 11] - ext
                piv = lo_p[(lo_p + 3 <= k - 2) & (lo_p >= k - 100)]
                lv = l[piv]
                near = (len(lv) and np.min(np.abs(lv - ext)) <= 0.25 * a) or (np.isfinite(pdl[k]) and abs(pdl[k] - ext) <= 0.25 * a)
                trig = max(h[k], h[k - 1]) * 1.00001
            else:
                if not (c[k - 1] > o[k - 1] and c[k] < o[k] and abs(h[k] - h[k - 1]) <= 0.1 * a):
                    continue
                ext = max(h[k], h[k - 1])
                drop = ext - c[k - 11]
                piv = hi_p[(hi_p + 3 <= k - 2) & (hi_p >= k - 100)]
                lv = h[piv]
                near = (len(lv) and np.min(np.abs(lv - ext)) <= 0.25 * a) or (np.isfinite(pdh[k]) and abs(pdh[k] - ext) <= 0.25 * a)
                trig = min(l[k], l[k - 1]) * 0.99999
            rows.append(dict(t_close=b.index[k] + pd.Timedelta(minutes=tf), side=side, stop=ext - side * 0.1 * a,
                             trig=trig, drop=drop >= 2 * a, level=bool(near)))
    s = pd.DataFrame(rows)
    if len(s):
        s["idx"] = df1m.index.searchsorted(s.t_close)
    return s


def tstat(x):
    return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 and x.std() > 0 else np.nan


def main():
    res, allt = [], []
    for mkt, (cls, loader) in MARKETS.items():
        df = loader()
        df = df[~df.index.duplicated()].sort_index()
        k = B.CLASS_COSTS[cls]
        o, h, l, c = (df[x].to_numpy() for x in ("o", "h", "l", "c"))
        min_bp = 15.0 if cls == "crypto" else 8.0
        for tf in (5, 15, 60, 240):
            st = setups(df, tf)
            if st.empty:
                continue
            for entry, tr_r in itertools.product(("mkt", "stop"), (1.5, 2.0, 3.0)):
                args = (st.idx.to_numpy(np.int64), st.side.to_numpy(np.int64), st.trig.to_numpy(), st.stop.to_numpy(),
                        tr_r, np.full(len(st), 3 * tf, np.int64), 48 * tf, entry == "mkt", k.half_spread, k.entry_slip,
                        k.stop_slip, k.taker, k.tgt_through)
                r = _run(o, h, l, c, *args)
                # mirror baseline: opposite side, stop at the same distance on the other side of the entry
                ent = o[np.minimum(st.idx.to_numpy(), len(o) - 1)]
                mstop = ent + (ent - st.stop.to_numpy())
                mtrig = ent - (st.trig.to_numpy() - ent)
                rm = _run(o, h, l, c, st.idx.to_numpy(np.int64), -st.side.to_numpy(np.int64), mtrig, mstop, *args[4:])
                risk_bp = 1e4 * np.abs(ent - st.stop.to_numpy()) / ent
                d = st.assign(r=r, rm=rm, risk_bp=risk_bp)
                d = d[np.isfinite(d.r) & (d.risk_bp >= min_bp)]
                for ctx, side in itertools.product(("any", "drop", "level"), (1, -1)):
                    m = (d.side == side) & (True if ctx == "any" else d[ctx])
                    g = d[m]
                    dv, ho = g[g.t_close < DEV_END], g[g.t_close >= DEV_END]
                    res.append(dict(mkt=mkt, tf=tf, entry=entry, target=tr_r, ctx=ctx,
                                    pattern="bottom" if side > 0 else "top",
                                    dev_n=len(dv), dev_R=dv.r.mean(), dev_t=tstat(dv.r), dev_mirror=dv.rm.mean(),
                                    hold_n=len(ho), hold_R=ho.r.mean(), hold_t=tstat(ho.r), hold_mirror=ho.rm.mean()))
                    allt.append(g.assign(mkt=mkt, tf=tf, entry=entry, target=tr_r, ctx=ctx))
        print(mkt, "done", flush=True)
    R = pd.DataFrame(res)
    R.to_csv("data/tweezer_configs.csv", index=False)
    pd.set_option("display.width", 220)
    print(f"\nTRIALS {len(R)}; mean dev R {R.dev_R.mean():+.3f} (mirror {R.dev_mirror.mean():+.3f}); "
          f"positive dev {100 * (R.dev_R > 0).mean():.0f}%")
    for col in ("pattern", "ctx", "tf", "entry", "target", "mkt"):
        print(f"\nby {col}:\n" + R.groupby(col)[["dev_R", "dev_mirror", "hold_R", "hold_mirror"]].mean().round(3).to_string())
    win = R[(R.dev_n >= 60) & (R.dev_t >= 2.5) & (R.hold_R > 0) & (R.hold_t > 1)]
    print(f"\nPREVAILS (dev n>=60 t>=2.5, holdout R>0 t>1): {len(win)}")
    if len(win):
        print(win.round(3).to_string(index=False))
    print("\nTOP 20 by dev t (n>=60):\n" + R[R.dev_n >= 60].sort_values("dev_t", ascending=False).head(20).round(3).to_string(index=False))
    lv = R[(R.pattern == "bottom") & (R.ctx == "level")]
    print("\nTWEEZER BOTTOM AT A LEVEL (the user's version), all cells:\n" + lv.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
