"""Level-based liquidity-sweep engine (spec: brain/research_strategy.md §1, variants V1/V2/V6).

For each liquidity level (Asia range high/low, prior-day high/low, opening-range high/low):
  breach  = first closed 1m bar beyond the level by > max(1 tick, 0.02A) inside the window
  void    if depth beyond the level exceeds kmax*A (or kmax*ORW for OR) before the reclaim
  reclaim = a 1m bar CLOSES back inside within R bars of the breach (breach bar counts as 1)
  entry   = open of the next 1m bar (market), stop = sweep extreme -/+ max(2 tick, 0.1A)
  skip    if risk > 1.5A, or round-trip cost > max_cost_r * risk (cost floor)
Every level is consumed by its first breach (one trade per level), with no lookahead:
a level is used only after it is known, and A = ATR(14) of the last CLOSED 5m bar.
mode='fade' trades the reversal; mode='breakout' trades the breach direction (baseline B2);
mode='random' flips a coin for direction at fade timestamps (baseline B0).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .backtest import Costs


@dataclass
class Cfg:
    kind: str = "asia"            # asia | pdhl | or
    market: str = "crypto"        # crypto | index | fx (session conventions)
    kmax: float = 0.75            # max sweep depth in A (or in ORW for kind='or')
    R: int = 3                    # reclaim within R bars of the breach
    rejection: bool = True        # reclaim bar closes in the far third of its range
    displacement: bool = False    # reclaim bar body >= 0.5A or volume >= 1.5x median(30)
    target: float = 2.0           # R multiple, or 0 => opposing level (T_LIQ, needs >= 2R)
    H: int = 45                   # time exit in minutes
    or_minutes: int = 30          # opening range length (kind='or')
    tick: float = 0.0
    max_cost_r: float = 0.10      # cost floor: round-trip cost <= this fraction of risk
    trend_guard: float = 1.0      # skip fades if today's move in the sweep direction > x*D
    shock_guard: float = 4.0      # stand down 30m after a 1m bar with range > x*A
    mode: str = "fade"            # fade | breakout | random
    entry: str = "market"         # market | limit (rest at level + lim_off*A after reclaim)
    lim_off: float = 0.0
    sides: str = "both"
    seed: int = 7
    extra: dict = field(default_factory=dict)


def _atr5(df1m: pd.DataFrame) -> np.ndarray:
    """ATR(14) of the last CLOSED 5m bar, mapped onto each 1m bar."""
    b = df1m[["h", "l", "c"]].resample("5min", label="left", closed="left").agg(
        {"h": "max", "l": "min", "c": "last"}).dropna()
    pc = b["c"].shift(1)
    tr = pd.concat([b["h"] - b["l"], (b["h"] - pc).abs(), (b["l"] - pc).abs()], axis=1).max(axis=1)
    a = tr.rolling(14).mean()
    a.index = a.index + pd.Timedelta(minutes=5)  # value known when the bar closes
    return a.reindex(df1m.index, method="ffill").to_numpy()


def _daily_atr(df1m: pd.DataFrame, day_key: pd.Series) -> pd.Series:
    g = df1m.groupby(day_key.to_numpy())
    rng = g["h"].max() - g["l"].min()
    return rng.rolling(14).mean().shift(1)  # prior days only


def _sessions(df1m: pd.DataFrame, cfg: Cfg):
    """Return list of (level_price, side(+1 = level ABOVE price/BUY_SIDE), win_start_idx,
    win_end_idx, opposing_level, day_label)."""
    idx = df1m.index
    ts = idx.values
    out = []
    if cfg.market == "crypto":
        local = idx
    else:
        local = idx.tz_convert("America/New_York")
    if cfg.market == "fx":
        # FX/gold day rolls at 17:00 NY
        day = (local - pd.Timedelta(hours=17)).normalize().tz_localize(None)
    else:
        day = local.normalize().tz_localize(None)
    day = pd.Series(day, index=idx)
    mins = local.hour * 60 + local.minute

    def win(mask_day_rows, lo_min, hi_min):
        sel = np.where(mask_day_rows & (mins >= lo_min) & (mins < hi_min))[0]
        return sel

    days = day.unique()
    day_arr = day.to_numpy()
    starts = np.searchsorted(day_arr, days, side="left")
    ends = np.searchsorted(day_arr, days, side="right")
    H, L = df1m["h"].to_numpy(), df1m["l"].to_numpy()
    prev = None
    for k, d in enumerate(days):
        s, e = starts[k], ends[k]
        if e - s < 60:
            continue
        m_rows = np.zeros(len(idx), bool); m_rows[s:e] = True
        dm = mins[s:e]
        if cfg.kind == "asia":
            if cfg.market == "crypto":
                a_sel = np.where(dm < 6 * 60)[0] + s
                windows = [(7 * 60, 10 * 60), (13 * 60 + 30, 16 * 60 + 30)]  # London 07-10 UTC, NY 08:30-11:30 NY ~ 13:30-16:30 UTC
            else:  # fx/gold: Asia 19:00-00:00 NY (start of the 17:00-roll day)
                a_sel = np.where((dm >= 19 * 60) | (dm < 0))[0] + s
                windows = [(2 * 60, 5 * 60), (8 * 60, 11 * 60)]
            if len(a_sel) < 30:
                continue
            hi, lo = H[a_sel].max(), L[a_sel].min()
            for w0, w1 in windows:
                sel = np.where((dm >= w0) & (dm < w1))[0] + s
                if len(sel) < 10:
                    continue
                out.append((hi, 1, sel[0], sel[-1], lo, d))
                out.append((lo, -1, sel[0], sel[-1], hi, d))
        elif cfg.kind == "pdhl":
            if cfg.market == "index":
                rth = np.where((dm >= 9 * 60 + 30) & (dm < 16 * 60))[0] + s
                w0, w1 = 9 * 60 + 35, 11 * 60
            else:
                rth = np.arange(s, e)
                w0, w1 = 7 * 60, 20 * 60
            if prev is not None:
                sel = np.where((dm >= w0) & (dm < w1))[0] + s
                if len(sel) >= 10:
                    out.append((prev[0], 1, sel[0], sel[-1], prev[1], d))
                    out.append((prev[1], -1, sel[0], sel[-1], prev[0], d))
            if len(rth) >= 30:
                prev = (H[rth].max(), L[rth].min())
        elif cfg.kind == "or":
            o0 = 9 * 60 + 30
            if cfg.market == "crypto":  # 09:30 NY in UTC differs with DST; use NY clock
                dm = (idx[s:e].tz_convert("America/New_York").hour * 60
                      + idx[s:e].tz_convert("America/New_York").minute)
            or_sel = np.where((dm >= o0) & (dm < o0 + cfg.or_minutes))[0] + s
            if len(or_sel) < cfg.or_minutes * 0.8:
                continue
            hi, lo = H[or_sel].max(), L[or_sel].min()
            sel = np.where((dm >= o0 + cfg.or_minutes) & (dm < 11 * 60 + 30))[0] + s
            if len(sel) < 10:
                continue
            out.append((hi, 1, sel[0], sel[-1], lo, d))
            out.append((lo, -1, sel[0], sel[-1], hi, d))
    return out, day


def signals(df1m: pd.DataFrame, cfg: Cfg, costs: Costs) -> pd.DataFrame:
    O, H, L, C, V = (df1m[k].to_numpy() for k in ("o", "h", "l", "c", "v"))
    A = _atr5(df1m)
    levels, day = _sessions(df1m, cfg)
    D = _daily_atr(df1m, day)
    day_open = df1m["o"].groupby(day.to_numpy()).transform("first").to_numpy()
    vol_med = pd.Series(V).rolling(30).median().shift(1).to_numpy()
    rng1 = H - L
    shock_until = -1
    shock_bars = np.where(rng1 > cfg.shock_guard * np.nan_to_num(A, nan=np.inf))[0]
    rt_frac = 2 * costs.taker + 2 * costs.half_spread + costs.entry_slip + costs.stop_slip
    rs = np.random.default_rng(cfg.seed)
    rows = []
    for lvl, side_lvl, w0, w1, opp, d in levels:
        a0 = A[w0]
        if not np.isfinite(a0) or a0 <= 0:
            continue
        Dd = D.get(d, np.nan)
        # skip gap-through levels / already too close at window open
        if side_lvl == 1 and C[w0] >= lvl - 0.25 * a0:
            continue
        if side_lvl == -1 and C[w0] <= lvl + 0.25 * a0:
            continue
        eps = max(cfg.tick, 0.02 * a0)
        # first breach
        seg = np.where(H[w0:w1 + 1] > lvl + eps)[0] if side_lvl == 1 else np.where(L[w0:w1 + 1] < lvl - eps)[0]
        if len(seg) == 0:
            continue
        b = w0 + seg[0]
        a = A[b] if np.isfinite(A[b]) else a0
        depth_cap = cfg.kmax * (abs(lvl - opp) if cfg.kind == "or" else a)
        if cfg.mode == "breakout":
            # baseline B2: trade the breach direction at next open, stop beyond level by 0.1A
            entry_i = b + 1
            if entry_i >= len(O):
                continue
            side = side_lvl
            stop = lvl - side * max(2 * cfg.tick, 0.1 * a)
            rows.append((entry_i, side, stop, np.nan, b, d, np.nan))
            continue
        ext = H[b] if side_lvl == 1 else L[b]
        entry_i = -1
        for j in range(b, min(b + cfg.R, w1 + 1)):
            ext = max(ext, H[j]) if side_lvl == 1 else min(ext, L[j])
            depth = (ext - lvl) * side_lvl
            if depth > depth_cap:
                break
            back_inside = C[j] < lvl if side_lvl == 1 else C[j] > lvl
            if not back_inside:
                continue
            rngj = H[j] - L[j]
            if cfg.rejection and rngj > 0:
                q = (H[j] - C[j]) / rngj if side_lvl == 1 else (C[j] - L[j]) / rngj
                if q < 0.67:
                    break
            if cfg.displacement:
                body = abs(C[j] - O[j])
                if not (body >= 0.5 * a or (np.isfinite(vol_med[j]) and V[j] >= 1.5 * vol_med[j])):
                    break
            entry_i = j + 1
            break
        if entry_i < 0 or entry_i >= len(O):
            continue
        # global guards
        recent_shock = shock_bars[(shock_bars < entry_i) & (shock_bars >= entry_i - 30)]
        if len(recent_shock):
            continue
        if np.isfinite(Dd) and cfg.trend_guard:
            move = (ext - day_open[b]) * side_lvl
            if move > cfg.trend_guard * Dd:
                continue
        side = -side_lvl
        buf = max(2 * cfg.tick, 0.1 * a)
        stop = ext + side_lvl * buf
        risk = (O[entry_i] - stop) * side
        if risk <= 0 or risk > 1.5 * a:
            continue
        if rt_frac * O[entry_i] > cfg.max_cost_r * risk:
            continue
        tgt = np.nan
        if cfg.target == 0:
            tgt = opp
            if (tgt - O[entry_i]) * side < 2 * risk:
                continue
        if cfg.entry == "limit":
            lim = lvl + side * cfg.lim_off * a  # long: at/above the reclaimed level
            lrisk = (lim - stop) * side
            if lrisk <= 0 or lrisk > 1.5 * a:
                continue
            ltgt = opp if cfg.target == 0 else lim + side * cfg.target * lrisk
            if cfg.target == 0 and (ltgt - lim) * side < 2 * lrisk:
                continue
            rows.append((entry_i, side, stop, ltgt, b, d, lim))
            continue
        if cfg.mode == "random":
            side = 1 if rs.random() < 0.5 else -1
            stop = O[entry_i] - side * risk
            tgt = np.nan
        rows.append((entry_i, side, stop, tgt, b, d, np.nan))
    if not rows:
        return pd.DataFrame(columns=["idx", "side", "stop"])
    s = pd.DataFrame(rows, columns=["idx", "side", "stop", "tgt", "breach", "day", "limit"])
    if s["limit"].isna().all():
        s = s.drop(columns="limit")
    if s["tgt"].isna().all():
        s = s.drop(columns="tgt")
    return s.sort_values("idx").reset_index(drop=True)
