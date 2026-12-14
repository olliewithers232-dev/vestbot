"""The user's discretionary process as rules (2026-12-14):
"the flush hits a previous low/high AREA (where liquidity sits, or an HVN zone); as soon as buyers
(sellers) start taking over I enter; I ride it until there is a lot of pressure from the opposite side."

Needs per-minute aggressor flow: df with o,h,l,c,v,buy_v (taker-buy volume), delta = buy_v - sell_v.
Zones (support for longs; mirror for shorts):
  swing: lowest low of the prior `swing_h` hours, at least 60 min old and untouched in the last 60 min
  hvn:   the prior UTC day's top-`n_hvn` volume-profile bins (0.1% wide), volume spread over each bar's range
  zone = centre +- zone_w (fraction of price)
Flush: price comes from above the zone (close 15 bars ago > zone top) into the zone, and the 15-min
  net aggressor flow <= -flush_k x median |15-min net flow| (prior 1 day).
Flip (entry): within `flip_wait` bars after the flush bar, a bar with buy share >= flip_share and close >
  the previous bar's high, while the flush low hasn't broken more than max_depth below the zone -> buy next open.
Stop: flush low - 0.15%, at least min_stop away.
Exit: 'opposite pressure' = a bar with delta <= -press_k x median |1m delta| (prior 6h) and close < the
  previous low -> exit at next open; or the stop; or target_r (if set); or `hold` minutes.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def hvn_levels(df: pd.DataFrame, n_hvn=3, bin_frac=0.001) -> pd.DataFrame:
    """Per UTC day: the top-n HVN price levels of the PREVIOUS day (known at the day start)."""
    day = df.index.floor("D")
    out = {}
    for d, g in df.groupby(day):
        mid = g["c"].median()
        w = mid * bin_frac
        tp = (g["h"] + g["l"] + g["c"]) / 3
        bins = np.floor(tp / w).astype(np.int64)
        prof = g["v"].groupby(bins).sum().sort_values(ascending=False)
        out[d + pd.Timedelta(days=1)] = [(b + 0.5) * w for b in prof.index[:n_hvn]]
    return pd.DataFrame.from_dict(out, orient="index")


def signals(df: pd.DataFrame, swing_h=12, zone_w=0.0015, flush_k=2.0, flip_wait=20, flip_share=0.6,
            max_depth=0.005, min_stop=0.0035, sides="long", use_hvn=True, cooldown=30, move_k=0.0):
    O, H, L, C = (df[k].to_numpy() for k in ("o", "h", "l", "c"))
    V, BV = df["v"].to_numpy(), df["buy_v"].to_numpy()
    D = BV - (V - BV)
    n = len(df)
    flow15 = pd.Series(D, index=df.index).rolling(15).sum()
    med15 = flow15.abs().rolling(1440, min_periods=600).median().shift(1).to_numpy()
    flow15 = flow15.to_numpy()
    share = np.where(V > 0, BV / np.maximum(V, 1e-12), 0.5)
    # size of the 15-min move into the zone vs a typical 15-min move (prior day): 'big flush' filter
    mv15 = pd.Series(C, index=df.index).diff(15).abs()
    typ15 = mv15.rolling(1440, min_periods=600).median().shift(1).to_numpy()
    C15 = np.r_[np.full(15, np.nan), C[:-15]]
    hv = hvn_levels(df) if use_hvn else None
    day_idx = df.index.floor("D")
    zones = []  # list of (side, centre array)
    for side in ((1, -1) if sides == "both" else (1,)):
        win = swing_h * 60
        if side == 1:
            lvl = df["l"].rolling(win - 60, min_periods=win // 2).min().shift(60)
            rec = df["l"].rolling(59).min().shift(1)
            lvl = lvl.where(rec > lvl)
        else:
            lvl = df["h"].rolling(win - 60, min_periods=win // 2).max().shift(60)
            rec = df["h"].rolling(59).max().shift(1)
            lvl = lvl.where(rec < lvl)
        zones.append((side, lvl.to_numpy()))
        if hv is not None:
            for j in range(hv.shape[1]):
                zones.append((side, hv[j].reindex(day_idx).to_numpy()))
    cands = []  # (bar, side, zone centre, zone bottom) across ALL zones, processed in time order
    for side, zc in zones:
        top = zc * (1 + zone_w) if side == 1 else zc * (1 - zone_w)
        bot = zc * (1 - zone_w) if side == 1 else zc * (1 + zone_w)
        came = np.r_[np.full(15, False), (C[:-15] > top[15:]) if side == 1 else (C[:-15] < top[15:])]
        inzone = (L <= top) if side == 1 else (H >= top)
        heavy = (flow15 * side <= -flush_k * med15)
        if move_k > 0:  # price must have dropped (rallied) into the zone by >= move_k x typical 15m move
            ext15 = L if side == 1 else H
            heavy &= ((C15 - ext15) * side) >= move_k * typ15
        for i in np.where(came & inzone & heavy & np.isfinite(zc))[0]:
            cands.append((int(i), side, float(zc[i]), float(bot[i])))
    cands.sort()
    rows = []
    last = {1: -10**9, -1: -10**9}
    for i, side, zc_i, bot_i in cands:
        if i - last[side] < cooldown or i + 2 >= n:
            continue
        ext = L[i] if side == 1 else H[i]
        for j in range(i + 1, min(i + flip_wait, n - 2)):
            ext = min(ext, L[j]) if side == 1 else max(ext, H[j])
            if (bot_i - ext) * side > max_depth * C[i]:
                break
            flip = (share[j] >= flip_share and C[j] > H[j - 1]) if side == 1 else \
                   (share[j] <= 1 - flip_share and C[j] < L[j - 1])
            if flip:
                e = O[j + 1]
                stop = ext * (1 - side * 0.0015)
                if (e - stop) * side < min_stop * e:
                    stop = e * (1 - side * min_stop)
                rows.append((j + 1, side, stop, i, zc_i))
                last[side] = j
                break
        else:
            last[side] = max(last[side], i - cooldown + 5)  # brief pause after a flush with no flip
    return pd.DataFrame(rows, columns=["idx", "side", "stop", "flush_i", "zone"]).sort_values("idx").reset_index(drop=True)


def simulate(df: pd.DataFrame, sig: pd.DataFrame, press_k=4.0, target_r=None, hold=360,
             taker=0.0001, half_spread=0.00005, entry_slip=0.00005, stop_slip=0.0003):
    """Order-flow exit simulator. R net of Vest-like crypto costs (market in/out, stop slippage)."""
    O, H, L, C = (df[k].to_numpy() for k in ("o", "h", "l", "c"))
    V, BV = df["v"].to_numpy(), df["buy_v"].to_numpy()
    D = BV - (V - BV)
    medd = pd.Series(np.abs(D)).rolling(360, min_periods=120).median().shift(1).to_numpy()
    n = len(df)
    out = []
    busy = -1
    for r in sig.itertuples():
        i, side = int(r.idx), int(r.side)
        if i <= busy or i >= n:
            continue
        entry = O[i] * (1 + side * (half_spread + entry_slip))
        risk = (entry - r.stop) * side
        if risk <= 0:
            continue
        tgt = entry + side * target_r * risk if target_r else None
        px, why, j = None, "time", min(i + hold, n - 1)
        for k in range(i, min(i + hold, n - 1)):
            if (L[k] <= r.stop) if side == 1 else (H[k] >= r.stop):
                px = (min(O[k], r.stop) if side == 1 else max(O[k], r.stop)) if k > i else r.stop
                px *= (1 - side * (half_spread + stop_slip)); why, j = "stop", k
                break
            if tgt is not None and ((H[k] >= tgt) if side == 1 else (L[k] <= tgt)):
                px, why, j = tgt, "target", k
                break
            if k > i and k >= 1 and np.isfinite(medd[k]) and D[k] * side <= -press_k * medd[k] and \
                    ((C[k] < L[k - 1]) if side == 1 else (C[k] > H[k - 1])):
                px = O[k + 1] * (1 - side * half_spread); why, j = "pressure", k + 1
                break
        if px is None:
            px = C[j] * (1 - side * half_spread)
        fee = taker * entry + (0 if why == "target" else taker * px)
        out.append((df.index[i], side, ((px - entry) * side - fee) / risk, why, j - i, 1e4 * risk / entry))
        busy = j
    return pd.DataFrame(out, columns=["time", "side", "r", "exit", "bars", "risk_bp"])


def signals_wick(df: pd.DataFrame, move_k=8.0, flush_k=2.0, limit_at="zone", fill_from=1, wait=20,
                 stop_frac=0.004, swing_h=12, zone_w=0.0015, sides="long", cooldown=30):
    """The user's actual entry: a LIMIT order resting in the zone during a qualifying flush,
    filled on the wick (before knowing how the candle closes). limit_at: 'zone' (centre) or
    'bottom' (zone edge, deeper). fill_from: 0 = can fill inside the flush bar itself (optimistic:
    assumes the 8x move was seen intrabar), 1 = from the next bar (conservative).
    Returns idx = fill bar, entry = limit price, stop."""
    base = signals.__wrapped__ if hasattr(signals, "__wrapped__") else None  # noqa: F841
    O, H, L, C = (df[k].to_numpy() for k in ("o", "h", "l", "c"))
    V, BV = df["v"].to_numpy(), df["buy_v"].to_numpy()
    D = BV - (V - BV)
    n = len(df)
    flow15 = pd.Series(D, index=df.index).rolling(15).sum()
    med15 = flow15.abs().rolling(1440, min_periods=600).median().shift(1).to_numpy()
    flow15 = flow15.to_numpy()
    typ15 = pd.Series(C, index=df.index).diff(15).abs().rolling(1440, min_periods=600).median().shift(1).to_numpy()
    C15 = np.r_[np.full(15, np.nan), C[:-15]]
    hv = hvn_levels(df)
    day_idx = df.index.floor("D")
    zones = []
    for side in ((1, -1) if sides == "both" else (1,)):
        win = swing_h * 60
        if side == 1:
            lvl = df["l"].rolling(win - 60, min_periods=win // 2).min().shift(60)
            lvl = lvl.where(df["l"].rolling(59).min().shift(1) > lvl)
        else:
            lvl = df["h"].rolling(win - 60, min_periods=win // 2).max().shift(60)
            lvl = lvl.where(df["h"].rolling(59).max().shift(1) < lvl)
        zones.append((side, lvl.to_numpy()))
        for j in range(hv.shape[1]):
            zones.append((side, hv[j].reindex(day_idx).to_numpy()))
    cands = []
    for side, zc in zones:
        top = zc * (1 + zone_w) if side == 1 else zc * (1 - zone_w)
        came = np.r_[np.full(15, False), (C[:-15] > top[15:]) if side == 1 else (C[:-15] < top[15:])]
        inz = (L <= top) if side == 1 else (H >= top)
        ext15 = L if side == 1 else H
        ok = came & inz & np.isfinite(zc) & (flow15 * side <= -flush_k * med15) & \
            (((C15 - ext15) * side) >= move_k * typ15)
        for i in np.where(ok)[0]:
            cands.append((int(i), side, float(zc[i])))
    cands.sort()
    rows, last = [], {1: -10**9, -1: -10**9}
    for i, side, zc_i in cands:
        if i - last[side] < cooldown or i + 2 >= n:
            continue
        lim = zc_i if limit_at == "zone" else zc_i * (1 - side * zone_w)
        for j in range(i + fill_from, min(i + wait, n - 1)):
            if (L[j] <= lim) if side == 1 else (H[j] >= lim):
                px = min(lim, O[j]) if side == 1 else max(lim, O[j])  # gap through -> filled at the open
                rows.append((j, side, px, px * (1 - side * stop_frac), i))
                last[side] = j
                break
    return pd.DataFrame(rows, columns=["idx", "side", "entry", "stop", "flush_i"])


def simulate_wick(df: pd.DataFrame, sig: pd.DataFrame, press_k=6.0, target_r=None, hold=360,
                  taker=0.0001, half_spread=0.00005, stop_slip=0.0003):
    """Maker (limit) entry at sig.entry inside bar idx (no fee, no spread). Conservative: if the fill
    bar also reaches the stop, it's a loss. Exits as in simulate()."""
    O, H, L, C = (df[k].to_numpy() for k in ("o", "h", "l", "c"))
    V, BV = df["v"].to_numpy(), df["buy_v"].to_numpy()
    D = BV - (V - BV)
    medd = pd.Series(np.abs(D)).rolling(360, min_periods=120).median().shift(1).to_numpy()
    n, out, busy = len(df), [], -1
    for r in sig.itertuples():
        i, side, entry, stop = int(r.idx), int(r.side), float(r.entry), float(r.stop)
        if i <= busy or i >= n - 1:
            continue
        risk = (entry - stop) * side
        tgt = entry + side * target_r * risk if target_r else None
        px, why, j = None, "time", min(i + hold, n - 1)
        for k in range(i, min(i + hold, n - 1)):
            if (L[k] <= stop) if side == 1 else (H[k] >= stop):
                px = (stop if k == i else (min(O[k], stop) if side == 1 else max(O[k], stop)))
                px *= (1 - side * (half_spread + stop_slip)); why, j = "stop", k
                break
            if k == i:
                continue  # after the fill inside bar i we can't know the order of the rest of the bar
            if tgt is not None and ((H[k] >= tgt) if side == 1 else (L[k] <= tgt)):
                px, why, j = tgt, "target", k
                break
            if np.isfinite(medd[k]) and D[k] * side <= -press_k * medd[k] and \
                    ((C[k] < L[k - 1]) if side == 1 else (C[k] > H[k - 1])):
                px = O[k + 1] * (1 - side * half_spread); why, j = "pressure", k + 1
                break
        if px is None:
            px = C[j] * (1 - side * half_spread)
        fee = 0 if why == "target" else taker * px
        out.append((df.index[i], side, ((px - entry) * side - fee) / risk, why, j - i))
        busy = j
    return pd.DataFrame(out, columns=["time", "side", "r", "exit", "bars"])
