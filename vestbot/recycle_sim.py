"""Event-driven simulation of the ACCOUNT-RECYCLING model on Vest Instant accounts.

Trades from several markets (often overlapping in time) run in ONE account:
- each trade risks `risk` USD (size = risk / stop distance); P&L = r * risk
- breach: if at any moment equity (balance + open P&L) could reach -floor -> account lost,
  every open position is gone with it, buy a new account (cost `fee`). Intra-trade worst case is
  approximated with each trade's MAE (max adverse excursion, from 1m lows/highs), assumed to
  coincide across concurrent positions (conservative).
- claim: when realized balance >= claim_at and nothing is open -> claim `split` x balance, reset.
Outputs a per-month ledger: claims, accounts bought, net.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import backtest as B


def trades_with_mae(df1m: pd.DataFrame, sig: pd.DataFrame, target_r=1.5, max_bars=960,
                    costs=B.CLASS_COSTS["crypto"]) -> pd.DataFrame:
    t = B.simulate(df1m, sig, target_r=target_r, max_bars=max_bars, costs=costs, min_risk_bp=0,
                   min_rr=0, keep_cols=("idx", "stop"))
    if len(t) == 0:
        return t
    H, L, O = df1m["h"].to_numpy(), df1m["l"].to_numpy(), df1m["o"].to_numpy()
    mae = []
    for r in t.itertuples():
        i, j = int(r.idx), int(r.idx) + int(r.bars)
        entry = O[i]
        risk = abs(entry - r.stop)
        worst = (L[i:j + 1].min() - entry) if r.side > 0 else (entry - H[i:j + 1].max())
        mae.append(max(min(worst / risk, 0.0), -1.0) if risk > 0 else 0.0)
    t["mae_r"] = mae  # 0 .. -1 (stop), in R
    t["exit_time"] = df1m.index[(t["idx"] + t["bars"]).clip(upper=len(df1m) - 1).to_numpy()]
    return t


def run(trades: pd.DataFrame, risk=150.0, fee=200.0, floor=200.0, claim_at=100.0, split=0.95, max_open=99):
    ev = trades.sort_values("time").reset_index(drop=True)
    bal = 0.0
    open_pos: list[dict] = []
    log = []

    def close_until(t):
        nonlocal bal, open_pos
        for p in sorted([p for p in open_pos if p["exit"] <= t], key=lambda p: p["exit"]):
            open_pos.remove(p)
            bal += p["r"] * risk
            if bal <= -floor:
                return p["exit"]
        return None

    def breach(t):
        nonlocal bal, open_pos
        log.append((t, "buy", -fee))
        bal, open_pos = 0.0, []

    for row in ev.itertuples():
        bt = close_until(row.time)
        if bt is not None:
            breach(bt)
        if not open_pos and bal >= claim_at:
            log.append((row.time, "claim", split * bal))
            bal = 0.0
        if len(open_pos) >= max_open:
            continue
        # worst case while this trade is open: all open positions at their MAE at once
        worst = bal + row.mae_r * risk + sum(p["mae"] * risk for p in open_pos)
        if worst <= -floor:
            breach(row.time)
            continue
        open_pos.append({"exit": row.exit_time, "r": row.r, "mae": row.mae_r})
    bt = close_until(pd.Timestamp.max.tz_localize("UTC"))
    if bt is not None:
        breach(bt)
    if not open_pos and bal >= claim_at:
        log.append((ev["exit_time"].max(), "claim", split * bal))
        bal = 0.0
    lg = pd.DataFrame(log, columns=["time", "event", "usd"])
    return lg, bal


def monthly(lg: pd.DataFrame) -> pd.DataFrame:
    if len(lg) == 0:
        return pd.DataFrame()
    lg = lg.copy()
    lg["month"] = lg["time"].dt.strftime("%Y-%m")
    g = lg.pivot_table(index="month", columns="event", values="usd", aggfunc=["sum", "count"], fill_value=0)
    out = pd.DataFrame(index=g.index)
    out["claims_usd"] = g[("sum", "claim")] if ("sum", "claim") in g else 0
    out["n_claims"] = g[("count", "claim")] if ("count", "claim") in g else 0
    out["accounts_bought"] = g[("count", "buy")] if ("count", "buy") in g else 0
    out["accounts_usd"] = g[("sum", "buy")] if ("sum", "buy") in g else 0
    out["net_usd"] = out["claims_usd"] + out["accounts_usd"]
    return out.round(0)
