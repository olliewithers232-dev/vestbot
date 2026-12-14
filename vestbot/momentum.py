"""Intraday 'noise area' momentum for index perps (Zarattini, Aziz & Barbon 2024, SPY).

Each RTH day (09:30-16:00 NY):
  sigma(m) = mean over the prior `lookback` days of |close(m)/open - 1| at minute-of-day m
  upper(m) = max(open, prev_close) * (1 + band * sigma(m))
  lower(m) = min(open, prev_close) * (1 - band * sigma(m))
  At each `step`-minute mark: close > upper -> long; close < lower -> short (flip allowed).
  Trailing stop (checked at marks): long exits if close < max(upper, vwap); short mirrors.
  Flat at 16:00. One position at a time. No overnight risk (Vest weekend locks/gaps avoided).
Returns per-trade results with % return and an R multiple, where R = initial distance to stop.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .backtest import Costs


def rth_frame(df1m: pd.DataFrame) -> pd.DataFrame:
    ny = df1m.index.tz_convert("America/New_York")
    m = ny.hour * 60 + ny.minute
    keep = (m >= 570) & (m < 960)
    d = df1m[keep].copy()
    d["day"] = ny[keep].normalize().tz_localize(None)
    d["mod"] = m[keep] - 570
    return d


def run(df1m: pd.DataFrame, costs: Costs, lookback=14, band=1.0, step=30, use_vwap=True,
        sides="both", first_entry=30) -> pd.DataFrame:
    d = rth_frame(df1m)
    days = d["day"].unique()
    # matrix day x minute-of-day of close and typical price*volume for vwap
    piv_c = d.pivot_table(index="day", columns="mod", values="c", aggfunc="last").reindex(columns=range(390))
    piv_o = d.groupby("day")["o"].first()
    piv_c = piv_c.ffill(axis=1)
    full = piv_c.notna().sum(axis=1) >= 370  # skip half days / missing data
    move = (piv_c.div(piv_o, axis=0) - 1).abs()
    sigma = move.where(full, np.nan).rolling(lookback, min_periods=lookback).mean().shift(1)
    prev_close = piv_c.iloc[:, -1].shift(1)
    tp = ((d["h"] + d["l"] + d["c"]) / 3)
    vol = d["v"].where(d["v"] > 0, 1.0)
    d["pv"] = tp * vol; d["vv"] = vol
    cum = d.groupby("day")[["pv", "vv"]].cumsum()
    d["vwap"] = cum["pv"] / cum["vv"]
    piv_vwap = d.pivot_table(index="day", columns="mod", values="vwap", aggfunc="last").reindex(columns=range(390)).ffill(axis=1)
    rows = []
    rt_entry = costs.taker + costs.half_spread + costs.entry_slip
    rt_exit = costs.taker + costs.half_spread + costs.entry_slip  # exits are market at marks
    for day in piv_c.index:
        if not full.get(day, False) or not np.isfinite(sigma.loc[day]).all() or not np.isfinite(prev_close.get(day, np.nan)):
            continue
        o = piv_o[day]; pc = prev_close[day]
        c = piv_c.loc[day].to_numpy(); sg = sigma.loc[day].to_numpy(); vw = piv_vwap.loc[day].to_numpy()
        up = max(o, pc) * (1 + band * sg); lo = min(o, pc) * (1 - band * sg)
        pos = 0; entry = np.nan; risk0 = np.nan; t_in = None
        for m in range(first_entry - 1, 390, step):
            px = c[m]
            if pos != 0:
                stop = max(up[m], vw[m]) if (use_vwap and pos == 1) else (up[m] if pos == 1 else (min(lo[m], vw[m]) if use_vwap else lo[m]))
                if (pos == 1 and px < stop) or (pos == -1 and px > stop) or m >= 389:
                    ret = pos * (px / entry - 1) - rt_entry - rt_exit
                    rows.append((day, t_in, m, pos, ret, ret / risk0 if risk0 > 0 else np.nan))
                    pos = 0
            if pos == 0 and m < 389:
                if px > up[m] and sides in ("both", "long"):
                    pos = 1
                elif px < lo[m] and sides in ("both", "short"):
                    pos = -1
                if pos != 0:
                    entry = px; t_in = m
                    stop0 = max(up[m], vw[m]) if (use_vwap and pos == 1) else (up[m] if pos == 1 else (min(lo[m], vw[m]) if use_vwap else lo[m]))
                    risk0 = abs(px - stop0) / px + rt_entry + rt_exit
        if pos != 0:  # force flat at close
            px = c[389]
            ret = pos * (px / entry - 1) - rt_entry - rt_exit
            rows.append((day, t_in, 389, pos, ret, ret / risk0 if risk0 > 0 else np.nan))
    return pd.DataFrame(rows, columns=["day", "t_in", "t_out", "side", "ret", "r"])


def daily_stats(tr: pd.DataFrame, lev: float = 1.0) -> dict:
    if len(tr) == 0:
        return {"n": 0}
    dret = tr.groupby("day")["ret"].sum() * lev
    eq = (1 + dret).cumprod()
    dd = (1 - eq / eq.cummax()).max()
    yrs = max((dret.index[-1] - dret.index[0]).days / 365.25, 0.1)
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    sharpe = dret.mean() / dret.std() * np.sqrt(252) if dret.std() > 0 else np.nan
    r = tr["r"].dropna()
    return {"trades": len(tr), "days": len(dret), "win%": round(100 * (tr.ret > 0).mean(), 1),
            "avgR": round(r.mean(), 3), "payoff": round(tr.ret[tr.ret > 0].mean() / -tr.ret[tr.ret < 0].mean(), 2),
            "CAGR%": round(100 * cagr, 1), "maxDD%": round(100 * dd, 1), "sharpe": round(sharpe, 2)}
