"""Professional day-trading strategies, tested on Dukascopy NDX/SPX 1m (Vest-validated proxy for the
Vest NQ/ES perps) and Binance BTC/ETH. Positions are decided on minute CLOSES and filled at that close
plus costs (half spread + slippage + taker per side). Day = 09:30-16:00 New York for indices.
Dev < 2026-07-01, holdout after.

Strategies (brain F48+):
  noise   Zarattini, Aziz & Barbon (2024) 'Beat the Market': noise area = day open (gap-adjusted with the
          previous close) +/- sigma(t), sigma(t) = 14-day mean |close(t)/open - 1| at the same minute of
          the session. Checks at HH:00/HH:30 from 10:00: long above the upper band, short below the lower.
          Exit/flip at a check when price crosses back past max(UB, VWAP) / min(LB, VWAP). Flat at 16:00.
  vwap    Zarattini & Aziz (2023) VWAP trend: long when the 1m close > session VWAP, short when below,
          from 09:31 to 16:00 (every-minute flips; also a 5m-check variant).
Run: python -m vestbot.research_pro
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from vestbot import backtest as B
from vestbot import duka, flowdata

DEV_END = pd.Timestamp("2026-07-01")
NY = "America/New_York"


def sessions(df1m: pd.DataFrame, start="09:30", n_min=390, tz=NY):
    """Stack sessions into arrays [days, n_min] of o,h,l,c,v (forward-filled inside the session)."""
    d = df1m.copy()
    d.index = d.index.tz_convert(tz)
    d = d.between_time(start, (pd.Timestamp(start) + pd.Timedelta(minutes=n_min - 1)).strftime("%H:%M"))
    day = d.index.normalize()
    m = np.asarray(d.index.hour * 60 + d.index.minute - (pd.Timestamp(start).hour * 60 + pd.Timestamp(start).minute))
    keep = (m >= 0) & (m < n_min)
    d, day, m = d[keep], day[keep], m[keep]
    days = pd.Index(sorted(set(day)))
    di = days.get_indexer(day)
    out = {}
    for k in ("o", "h", "l", "c", "v"):
        a = np.full((len(days), n_min), np.nan)
        a[di, m] = d[k].to_numpy()
        out[k] = a
    c = pd.DataFrame(out["c"]).ffill(axis=1).to_numpy()
    good = np.isfinite(out["c"]).sum(1) >= 0.9 * n_min
    for k in out:
        if k != "c":
            out[k] = np.where(np.isfinite(out[k]), out[k], c if k != "v" else 0.0)
    out["c"] = c
    out = {k: v[good] for k, v in out.items()}
    return days[good].tz_localize(None), out


def pnl(pos: np.ndarray, c: np.ndarray, prev_close_pos=None, cost=0.0) -> np.ndarray:
    """pos[d, t] = position held AFTER the close of minute t (decided at that close).
    Daily return = sum_t pos[t-1] * (c[t]/c[t-1]-1) - cost * |pos[t]-pos[t-1]| (cost per unit traded)."""
    r = np.zeros_like(c)
    r[:, 1:] = c[:, 1:] / c[:, :-1] - 1
    held = np.zeros_like(pos)
    held[:, 1:] = pos[:, :-1]
    turn = np.abs(np.diff(np.concatenate([np.zeros((len(pos), 1)), pos], axis=1), axis=1))
    turn[:, -1] += np.abs(pos[:, -1])  # flat at the session end
    return (held * r).sum(1) - cost * turn.sum(1), turn.sum(1)


def vwap(S):
    tp = (S["h"] + S["l"] + S["c"]) / 3
    v = np.where(S["v"] > 0, S["v"], 1e-9)
    return np.cumsum(tp * v, 1) / np.cumsum(v, 1)


def noise_area(days, S, lookback=14, check_every=30, first_check=30, vwap_trail=True, mult=1.0,
               prev_close=None):
    o0 = S["o"][:, 0]
    pc = np.concatenate([[np.nan], S["c"][:-1, -1]])
    move = np.abs(S["c"] / o0[:, None] - 1)
    sig = pd.DataFrame(move).rolling(lookback, min_periods=lookback).mean().shift(1).to_numpy() * mult
    ub = np.fmax(o0, pc)[:, None] * (1 + sig)
    lb = np.fmin(o0, pc)[:, None] * (1 - sig)
    vw = vwap(S)
    D, T = S["c"].shape
    pos = np.zeros((D, T))
    for d in range(D):
        if not np.isfinite(sig[d]).all():
            continue
        p = 0
        for t in range(T - 1):
            if t >= first_check and (t - first_check) % check_every == 0:
                c = S["c"][d, t]
                if p == 1 and c < (max(ub[d, t], vw[d, t]) if vwap_trail else ub[d, t]):
                    p = 0
                elif p == -1 and c > (min(lb[d, t], vw[d, t]) if vwap_trail else lb[d, t]):
                    p = 0
                if p == 0:
                    p = 1 if c > ub[d, t] else (-1 if c < lb[d, t] else 0)
            pos[d, t] = p
    return pos


def vwap_trend(days, S, every=1, start=1):
    vw = vwap(S)
    c = S["c"]
    D, T = c.shape
    sig = np.sign(c - vw)
    pos = np.zeros((D, T))
    last = np.zeros(D)
    for t in range(T - 1):
        if t >= start and (t - start) % every == 0:
            last = sig[:, t]
        pos[:, t] = last
    return pos


def report(name, days, ret, turn, vol_target=None):
    s = pd.Series(ret, index=days)
    out = []
    for per, x in (("dev", s[s.index < DEV_END]), ("hold", s[s.index >= DEV_END])):
        sh = x.mean() / x.std() * np.sqrt(252) if x.std() > 0 else np.nan
        out.append(f"{per}: {x.mean() * 1e4:+6.2f}bp/day Sharpe {sh:+.2f} win {(x > 0).mean():.0%} (n={len(x)})")
    print(f"  {name:38s} turns/day {turn.mean():5.1f} | " + " | ".join(out))
    return s


def main():
    mk = {"NDX": (duka.load("USATECHIDXUSD"), "index"), "SPX": (duka.load("USA500IDXUSD"), "index")}
    for name, (df, cls) in mk.items():
        C = B.CLASS_COSTS[cls]
        cost = C.half_spread + C.entry_slip + C.taker
        days, S = sessions(df[~df.index.duplicated()].sort_index())
        print(f"\n===== {name}: {len(days)} sessions, cost per side {cost * 1e4:.2f}bp")
        for lbl, pos in (
                ("noise 14d, 30m checks, VWAP trail", noise_area(days, S)),
                ("noise 14d, 30m checks, band trail", noise_area(days, S, vwap_trail=False)),
                ("noise 14d, 60m checks, VWAP trail", noise_area(days, S, check_every=60)),
                ("noise 14d x1.5, 30m, VWAP trail", noise_area(days, S, mult=1.5)),
                ("vwap trend 1m flips", vwap_trend(days, S)),
                ("vwap trend 5m checks", vwap_trend(days, S, every=5)),
                ("vwap trend 30m checks", vwap_trend(days, S, every=30, start=30))):
            for cl, cst in (("gross", 0.0), ("net", cost)):
                r, turn = pnl(pos, S["c"], cost=cst)
                report(f"{lbl} [{cl}]", days, r, turn)


if __name__ == "__main__":
    main()
