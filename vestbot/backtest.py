"""Event backtester. Signals come in on any timeframe; exits are simulated on 1m bars.

Conservative fill rules:
- entry = open of the first 1m bar after the signal bar closes (no lookahead)
- if stop and target are both touched inside one 1m bar, the STOP is assumed hit first
- stop exits fill at stop price minus extra slippage; gaps through the stop fill at the bar open
- costs: fee + slippage per side, charged in price terms and converted to R
- one position per symbol at a time; signals during an open trade are skipped
Results are in R (multiples of the initial risk), so they are independent of account size.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


def njit(*_a, **_k):
    """Lazy numba: compile on first call, so processes that only need Costs/CLASS_COSTS (the live
    paper bots) never load numba (~50 MB RAM each)."""
    def deco(fn):
        cache = {}

        def wrapper(*args):
            f = cache.get("f")
            if f is None:
                from numba import njit as _nj
                f = cache["f"] = _nj(cache=True)(fn)
            return f(*args)
        wrapper.__wrapped__ = fn
        return wrapper
    return deco


@dataclass
class Costs:
    """Vest cost model (fractions of price). Market/stop fills cross half the spread plus
    extra slippage and pay the taker fee; take-profits are resting limits (maker fee 0)
    that only count as filled once price trades through them by `tgt_through`."""
    taker: float = 0.0001        # crypto/stocks 1bp; index/commodity 0.25bp; FX 0.15bp
    half_spread: float = 0.00005  # half the bid/ask spread
    entry_slip: float = 0.00005  # extra slippage on market entries
    stop_slip: float = 0.0002    # extra slippage on stop-outs (users report bad stop fills)
    tgt_through: float = 0.00005  # price must trade this far beyond the TP to count as filled

    def scaled(self, k: float) -> "Costs":
        return Costs(self.taker, self.half_spread * k, self.entry_slip * k, self.stop_slip * k,
                     self.tgt_through * k)


ZERO = Costs(0, 0, 0, 0, 0)

# base cost per Vest market class (measured/estimated; see brain/funded/pricing_and_execution.md)
CLASS_COSTS = {
    "crypto": Costs(0.0001, 0.00005, 0.0001, 0.0003, 0.00005),
    "index": Costs(0.000025, 0.00007, 0.00005, 0.0002, 0.00005),
    "commodity": Costs(0.000025, 0.0001, 0.0001, 0.0003, 0.00005),
    "fx": Costs(0.000015, 0.00004, 0.00003, 0.00012, 0.00003),
    "stock": Costs(0.0001, 0.00035, 0.0002, 0.0008, 0.0001),
}


@njit(cache=True)
def _simulate(o, h, l, c, sig_idx, sig_side, sig_stop, sig_tgt, sig_maxb, be_at_r,
              taker, half_spread, entry_slip, stop_slip, tgt_through, overlap):
    n = len(sig_idx)
    out_r = np.full(n, np.nan)
    out_exit = np.full(n, -1, np.int64)
    out_reason = np.zeros(n, np.int8)  # 1 stop, 2 target, 3 time, 4 breakeven-stop
    busy_until = -1
    N = len(o)
    for k in range(n):
        i = sig_idx[k]
        if (i <= busy_until and not overlap) or i >= N:
            continue
        side = sig_side[k]
        entry = o[i] * (1 + side * (half_spread + entry_slip))
        stop = sig_stop[k]
        risk = (entry - stop) * side
        if risk <= 0:
            continue
        tgt = sig_tgt[k]
        cur_stop = stop
        moved = False
        exit_px = np.nan
        exit_fee = taker
        reason = 0
        j = i
        last = min(i + sig_maxb[k], N - 1)
        while j <= last:
            if side == 1:
                if l[j] <= cur_stop:
                    px = min(o[j], cur_stop) if j > i else cur_stop
                    exit_px = px * (1 - half_spread - stop_slip)
                    reason = 4 if moved else 1
                    break
                if h[j] >= tgt * (1 + tgt_through):
                    exit_px = tgt
                    exit_fee = 0.0
                    reason = 2
                    break
                if be_at_r > 0 and not moved and h[j] >= entry + be_at_r * risk:
                    cur_stop = entry
                    moved = True
            else:
                if h[j] >= cur_stop:
                    px = max(o[j], cur_stop) if j > i else cur_stop
                    exit_px = px * (1 + half_spread + stop_slip)
                    reason = 4 if moved else 1
                    break
                if l[j] <= tgt * (1 - tgt_through):
                    exit_px = tgt
                    exit_fee = 0.0
                    reason = 2
                    break
                if be_at_r > 0 and not moved and l[j] <= entry - be_at_r * risk:
                    cur_stop = entry
                    moved = True
            j += 1
        if reason == 0:
            j = last
            exit_px = c[j] * (1 - side * half_spread)
            reason = 3
        fees = taker * entry + exit_fee * exit_px
        pnl = (exit_px - entry) * side - fees
        out_r[k] = pnl / risk
        out_exit[k] = j
        out_reason[k] = reason
        busy_until = j
    return out_r, out_exit, out_reason


def simulate(df1m: pd.DataFrame, sig: pd.DataFrame, target_r: float = 2.0,
             max_bars: int = 30, be_at_r: float = 0.0, costs: Costs = CLASS_COSTS["crypto"],
             min_risk_bp: float = 15.0, min_rr: float = 1.5, overlap: bool = False,
             keep_cols: tuple = ()) -> pd.DataFrame:
    """sig: DataFrame with columns idx (1m bar index to enter at), side (+1/-1), stop.
    Optional column tgt overrides the fixed-R target.
    min_risk_bp: skip trades whose stop distance is below this many basis points of price
    (tiny stops make costs eat the R multiple)."""
    if sig is None or len(sig) == 0:
        return pd.DataFrame(columns=["time", "side", "r", "reason", "bars"])
    o = df1m["o"].to_numpy(); h = df1m["h"].to_numpy()
    l = df1m["l"].to_numpy(); c = df1m["c"].to_numpy()
    sig = sig.sort_values("idx")
    sig = sig[sig["idx"] < len(o)].reset_index(drop=True)
    rid = np.arange(len(sig))
    idx = sig["idx"].to_numpy(np.int64)
    side = sig["side"].to_numpy(np.int64)
    stop = sig["stop"].to_numpy(np.float64)
    entry_est = o[idx]
    risk_est = (entry_est - stop) * side
    keep = risk_est >= entry_est * min_risk_bp / 1e4
    if "tgt" in sig:
        tgt = sig["tgt"].to_numpy(np.float64)
        # structural targets: require at least min_rr reward:risk, else skip the trade
        keep &= (tgt - entry_est) * side >= min_rr * risk_est
    else:
        tgt = entry_est + side * target_r * risk_est
    maxb = (sig["max_bars"].to_numpy(np.int64) if "max_bars" in sig
            else np.full(len(sig), max_bars, np.int64))
    idx, side, stop, tgt, rid, risk_est, maxb = (idx[keep], side[keep], stop[keep], tgt[keep],
                                                 rid[keep], risk_est[keep], maxb[keep])
    r, ex, reason = _simulate(o, h, l, c, idx, side, stop, tgt, maxb, be_at_r,
                              costs.taker, costs.half_spread, costs.entry_slip, costs.stop_slip,
                              costs.tgt_through, overlap)
    ok = ~np.isnan(r)
    out = pd.DataFrame({"time": df1m.index[idx[ok]], "side": side[ok], "r": r[ok],
                        "reason": reason[ok], "bars": ex[ok] - idx[ok],
                        "risk_bp": 1e4 * risk_est[ok] / o[idx[ok]]})
    for col in keep_cols:
        out[col] = sig[col].to_numpy()[rid[ok]]
    return out


def stats(tr: pd.DataFrame) -> dict:
    if len(tr) == 0:
        return {"n": 0}
    r = tr["r"].to_numpy()
    eq = np.cumsum(r)
    dd = np.max(np.maximum.accumulate(np.concatenate([[0], eq]))[1:] - eq) if len(eq) else 0
    # longest losing streak
    streak = best = 0
    for x in r:
        streak = streak + 1 if x < 0 else 0
        best = max(best, streak)
    months = max((tr["time"].max() - tr["time"].min()).days / 30.4, 1)
    wins = r[r > 0].sum(); losses = -r[r < 0].sum()
    return {"n": len(r), "per_mo": round(len(r) / months, 1), "win%": round(100 * (r > 0).mean(), 1),
            "avgR": round(r.mean(), 3), "totR": round(r.sum(), 1),
            "PF": round(wins / losses, 2) if losses > 0 else np.inf,
            "maxDD_R": round(dd, 1), "lose_streak": best}


@njit(cache=True)
def _simulate_limit(o, h, l, c, sig_idx, sig_side, sig_lim, sig_stop, sig_tgt, expire, max_bars,
                    taker, half_spread, stop_slip, tgt_through, overlap):
    """Limit (maker) entries. The order rests at sig_lim from bar sig_idx for `expire` bars.
    Fill when price trades THROUGH the limit by tgt_through. Cancel if the target is reached
    before the fill (missed trade) or the stop is breached before the fill.
    Conservative: if the fill bar also touches the stop, the trade is a loss."""
    n = len(sig_idx)
    out_r = np.full(n, np.nan)
    out_exit = np.full(n, -1, np.int64)
    out_reason = np.zeros(n, np.int8)  # 1 stop, 2 target, 3 time, 5 cancelled(unfilled)
    busy_until = -1
    N = len(o)
    for k in range(n):
        i = sig_idx[k]
        if (i <= busy_until and not overlap) or i >= N:
            continue
        side = sig_side[k]
        entry = sig_lim[k]
        stop = sig_stop[k]
        tgt = sig_tgt[k]
        risk = (entry - stop) * side
        if risk <= 0:
            continue
        fill = -1
        jmax = min(i + expire, N - 1)
        for j in range(i, jmax + 1):
            if side == 1:
                if l[j] <= entry * (1 - tgt_through):
                    fill = j
                    break
                if h[j] >= tgt:
                    break
            else:
                if h[j] >= entry * (1 + tgt_through):
                    fill = j
                    break
                if l[j] <= tgt:
                    break
        if fill < 0:
            out_reason[k] = 5
            out_exit[k] = jmax
            continue
        exit_px = np.nan
        exit_fee = taker
        reason = 0
        last = min(fill + max_bars, N - 1)
        j = fill
        while j <= last:
            if side == 1:
                if l[j] <= stop:
                    px = min(o[j], stop) if j > fill else stop
                    exit_px = px * (1 - half_spread - stop_slip)
                    reason = 1
                    break
                if j > fill and h[j] >= tgt * (1 + tgt_through):
                    exit_px = tgt; exit_fee = 0.0; reason = 2
                    break
            else:
                if h[j] >= stop:
                    px = max(o[j], stop) if j > fill else stop
                    exit_px = px * (1 + half_spread + stop_slip)
                    reason = 1
                    break
                if j > fill and l[j] <= tgt * (1 - tgt_through):
                    exit_px = tgt; exit_fee = 0.0; reason = 2
                    break
            j += 1
        if reason == 0:
            j = last
            exit_px = c[j] * (1 - side * half_spread)
            reason = 3
        pnl = (exit_px - entry) * side - exit_fee * exit_px
        out_r[k] = pnl / risk
        out_exit[k] = j
        out_reason[k] = reason
        busy_until = j
    return out_r, out_exit, out_reason


def simulate_limit(df1m, sig, target_r=2.0, expire=10, max_bars=45, costs=CLASS_COSTS["crypto"],
                   overlap=False):
    """sig columns: idx (first bar the limit is live), side, limit, stop, optional tgt."""
    if sig is None or len(sig) == 0:
        return pd.DataFrame(columns=["time", "side", "r", "reason", "bars", "filled"])
    o = df1m["o"].to_numpy(); h = df1m["h"].to_numpy()
    l = df1m["l"].to_numpy(); c = df1m["c"].to_numpy()
    sig = sig.sort_values("idx")
    sig = sig[sig["idx"] < len(o)].reset_index(drop=True)
    idx = sig["idx"].to_numpy(np.int64); side = sig["side"].to_numpy(np.int64)
    lim = sig["limit"].to_numpy(np.float64); stop = sig["stop"].to_numpy(np.float64)
    risk = (lim - stop) * side
    tgt = sig["tgt"].to_numpy(np.float64) if "tgt" in sig else lim + side * target_r * risk
    r, ex, reason = _simulate_limit(o, h, l, c, idx, side, lim, stop, tgt, expire, max_bars,
                                    costs.taker, costs.half_spread, costs.stop_slip,
                                    costs.tgt_through, overlap)
    keep = reason > 0
    return pd.DataFrame({"time": df1m.index[idx[keep]], "side": side[keep], "r": r[keep],
                         "reason": reason[keep], "bars": ex[keep] - idx[keep],
                         "risk_bp": 1e4 * risk[keep] / lim[keep], "filled": reason[keep] != 5})
