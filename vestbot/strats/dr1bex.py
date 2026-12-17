"""dr1bex family (brain/dr1bex_plan.md steps 2-3): his session levels rebuilt from 1-minute NDX data, and
a pre-registered 1-minute proxy of his setup. THIS IS OUR APPROXIMATION, NOT HIS RULE: his trigger is
CME aggressor flow on 30-second bars (not in this data) and his level grading is private.

Levels for ET trading day D (prices in OUR series, i.e. the cash-index CFD; add the NQ basis to compare
with his futures prices):
  asia_high/low     18:00 ET (D-1) .. 03:00 ET
  london_high/low   03:00 .. 09:30 ET
  pd_high/low       previous trading day: 'rth' = 09:30-16:00 ET, 'full' = 18:00 ET (D-2) .. 17:00 ET (D-1)
  pd_vah/poc/val    70% value area of the previous trading day's volume profile (same two session choices);
                    each 1m bar's volume is spread evenly over its range in `tick`-point bins (Dukascopy tick
                    volume, NOT CME volume)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ET = "America/New_York"


def _t(day: pd.Timestamp, hhmm: str, days: int = 0) -> pd.Timestamp:
    h, m = map(int, hhmm.split(":"))
    return (day + pd.Timedelta(days=days)).replace(hour=h, minute=m).tz_convert("UTC")


def trading_days(df: pd.DataFrame) -> list[pd.Timestamp]:
    """ET dates (tz-aware midnight) that have a regular session in the data."""
    loc = df.index.tz_convert(ET)
    rth = (loc.hour * 60 + loc.minute >= 570) & (loc.hour * 60 + loc.minute < 960)
    days = pd.Series(1, index=loc[rth].normalize()).groupby(level=0).size()
    return [d for d, n in days.items() if n > 300]


def value_area(bars: pd.DataFrame, tick: float = 1.0, frac: float = 0.70) -> tuple[float, float, float]:
    if not len(bars):
        return np.nan, np.nan, np.nan
    lo, hi = np.floor(bars["l"].min() / tick) * tick, np.ceil(bars["h"].max() / tick) * tick
    nb = int(round((hi - lo) / tick)) + 1
    prof = np.zeros(nb)
    for l, h, v in zip(bars["l"].to_numpy(), bars["h"].to_numpy(), bars["v"].to_numpy()):
        a, b = int((l - lo) / tick), int((h - lo) / tick)
        prof[a:b + 1] += (v if v > 0 else 1e-9) / (b - a + 1)
    poc = int(prof.argmax())
    a = b = poc
    tot, need = prof[poc], frac * prof.sum()
    while tot < need and (a > 0 or b < nb - 1):
        up = prof[b + 1] if b + 1 < nb else -1
        dn = prof[a - 1] if a > 0 else -1
        if up >= dn:
            b += 1
            tot += up
        else:
            a -= 1
            tot += dn
    return lo + b * tick, lo + poc * tick, lo + a * tick   # VAH, POC, VAL


def day_levels(df: pd.DataFrame, D: pd.Timestamp, prev: pd.Timestamp, mode: str = "rth", tick: float = 1.0) -> dict:
    """Levels known at 09:30 ET of day D (prev = the previous trading day, both tz-aware ET midnights)."""
    sl = lambda a, b: df[(df.index >= a) & (df.index < b)]
    asia = sl(_t(D, "18:00", -1), _t(D, "03:00"))
    london = sl(_t(D, "03:00"), _t(D, "09:30"))
    if mode == "rth":
        pdb = sl(_t(prev, "09:30"), _t(prev, "16:00"))
    else:
        pdb = sl(_t(prev, "18:00", -1), _t(prev, "17:00"))
    vah, poc, val = value_area(pdb, tick)
    g = lambda x, f: float(getattr(x[f[0]], f[1])()) if len(x) else np.nan
    return {"asia_high": g(asia, ("h", "max")), "asia_low": g(asia, ("l", "min")),
            "london_high": g(london, ("h", "max")), "london_low": g(london, ("l", "min")),
            "pd_high": g(pdb, ("h", "max")), "pd_low": g(pdb, ("l", "min")),
            "pd_vah": vah, "pd_poc": poc, "pd_val": val}


def all_levels(df: pd.DataFrame, mode: str = "rth", tick: float = 1.0) -> pd.DataFrame:
    days = trading_days(df)
    rows = []
    for prev, D in zip(days[:-1], days[1:]):
        rows.append({"day": D, **day_levels(df, D, prev, mode, tick)})
    return pd.DataFrame(rows).set_index("day")


# ---------------------------------------------------------------- step 3: pre-registered 1m proxy
LEVEL_KEYS = ("asia_high", "asia_low", "london_high", "london_low", "pd_high", "pd_low", "pd_vah", "pd_poc", "pd_val")


def signals_level_reject(df1m: pd.DataFrame, min_levels: int = 1, vol_mult: float = 0.0, buf_bp: float = 2.0,
                         levels: pd.DataFrame | None = None, stack_pts: float = 10.0) -> pd.DataFrame:
    """A 1m bar trades INTO one of the day's frozen levels (step 2: session + RTH previous-day + RTH value area)
    from the side it came from and CLOSES back on that side -> enter at the next open, against the poke.
    09:30-11:00 ET trigger bars; no entries 09:58-10:05 ET (a 10:00 release blackout applied every day, as we
    have no calendar). Needs >= min_levels levels within stack_pts points of the touched level (itself included)
    and trigger-bar volume >= vol_mult x the mean volume at that minute over the previous 20 sessions (0 = any).
    Stop: beyond the further of the level and the bar extreme, + buf_bp of price. Target: the nearest level
    at least 1.5R away in the trade direction, else no trade. Exit by 15:59 ET at the latest."""
    if levels is None:
        levels = all_levels(df1m, "rth", 1.0)
    loc = df1m.index.tz_convert(ET)
    mod = (loc.hour * 60 + loc.minute).to_numpy()
    day = loc.normalize()
    o, h, l, c, v = (df1m[k].to_numpy() for k in ("o", "h", "l", "c", "v"))
    # volume at the same minute over the previous 20 sessions (09:30-11:00 only)
    w = (mod >= 570) & (mod < 660)
    vt = pd.DataFrame({"d": day[w], "m": mod[w], "v": v[w]}).pivot_table(index="d", columns="m", values="v", aggfunc="sum")
    vbase = vt.rolling(20, min_periods=10).mean().shift(1)
    rows = []
    lv_by_day = {d: r for d, r in levels.iterrows()}
    idx_all = np.where(w)[0]
    for i in idx_all:
        if i < 1 or i + 1 >= len(df1m):
            continue
        d = day[i]
        if d not in lv_by_day:
            continue
        entry_m = mod[i] + 1
        if 598 <= entry_m < 605 or entry_m > 660:
            continue
        lv = np.array([lv_by_day[d][k] for k in LEVEL_KEYS], dtype=float)
        lv = lv[np.isfinite(lv)]
        if not len(lv):
            continue
        if vol_mult > 0:
            try:
                b = vbase.at[d, mod[i]]
            except KeyError:
                continue
            if not np.isfinite(b) or v[i] < vol_mult * b:
                continue
        best = None
        for L in lv:
            stack = int((np.abs(lv - L) <= stack_pts).sum())
            if stack < min_levels:
                continue
            if c[i - 1] < L <= h[i] and c[i] < L:
                side = -1
            elif c[i - 1] > L >= l[i] and c[i] > L:
                side = 1
            else:
                continue
            if best is None or stack > best[2]:
                best = (side, L, stack)
        if best is None:
            continue
        side, L, stack = best
        e = c[i]
        stop = (max(L, h[i]) * (1 + buf_bp / 1e4)) if side < 0 else (min(L, l[i]) * (1 - buf_bp / 1e4))
        risk = (e - stop) * side
        if risk <= 0:
            continue
        cands = lv[(lv - e) * side >= 1.5 * risk]
        if not len(cands):
            continue
        tgt = cands.min() if side > 0 else cands.max()
        rows.append((i + 1, side, stop, tgt, max(1, 959 - entry_m), L, stack))
    return pd.DataFrame(rows, columns=["idx", "side", "stop", "tgt", "max_bars", "level", "stack"])


FINALISTS: list = []   # filled only if a config passes the gate (plan step 3); a fail is the expected outcome
