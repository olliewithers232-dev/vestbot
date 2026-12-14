"""Shared research harness: the ONLY sanctioned way to score a strategy idea.

- get(market) loads 1m data for a market, TRUNCATED at the end of the development period.
  The holdout (2026-07-01 onward) is reserved for the lead's final test. Do not load it.
- evaluate(df, sig, cls) scores a signal set: net R in IS (2025) and OOS (2026H1), 2x-cost
  stress, a random-direction baseline (same timestamps and bracket), drawdown and trade counts.
Signal format: DataFrame with idx (1m bar to enter at its OPEN, i.e. the bar after the decision),
side (+1/-1), stop (price), optional tgt (price), optional max_bars (per-signal time exit).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import backtest as B
from . import data as BIN
from . import duka

DEV_END = pd.Timestamp("2026-07-01", tz="UTC")
IS_END = pd.Timestamp("2026-01-01", tz="UTC")

# market -> (loader, cost class, Vest API symbol)
MARKETS = {
    "SPX": (lambda: duka.load("USA500IDXUSD"), "index", "SPX-USD-PERP"),
    "NDX": (lambda: duka.load("USATECHIDXUSD"), "index", "NDX-USD-PERP"),
    "DJ30": (lambda: duka.load("USA30IDXUSD"), "index", "YM-USD-PERP"),
    "RUS2000": (lambda: duka.load("USSC2000IDXUSD"), "index", "RTY-USD-PERP"),
    "GOLD": (lambda: duka.load("XAUUSD"), "commodity", "GC-PERP"),
    "SILVER": (lambda: duka.load("XAGUSD"), "commodity", "SI-PERP"),
    "WTI": (lambda: duka.load("LIGHTCMDUSD"), "commodity", "CL-PERP"),
    "EURUSD": (lambda: duka.load("EURUSD"), "fx", "EUR-USD-PERP"),
    "GBPUSD": (lambda: duka.load("GBPUSD"), "fx", "GBP-USD-PERP"),
    "USDJPY": (lambda: duka.load("USDJPY"), "fx", "JPY-USD-PERP"),  # Vest lists JPY-USD (inverse)
    "BTC": (lambda: BIN.load("BTCUSDT"), "crypto", "BTC-PERP"),
    "ETH": (lambda: BIN.load("ETHUSDT"), "crypto", "ETH-PERP"),
    "SOL": (lambda: BIN.load("SOLUSDT"), "crypto", "SOL-PERP"),
}
_cache: dict = {}


def get(market: str) -> pd.DataFrame:
    if market not in _cache:
        df = MARKETS[market][0]()
        _cache[market] = df[df.index < DEV_END]
    return _cache[market]


def costs(market: str, k: float = 1.0) -> B.Costs:
    return B.CLASS_COSTS[MARKETS[market][1]].scaled(k) if k != 1 else B.CLASS_COSTS[MARKETS[market][1]]


def _random(sig: pd.DataFrame, df: pd.DataFrame, seed: int) -> pd.DataFrame:
    rs = np.random.default_rng(seed)
    s = sig.copy().reset_index(drop=True)
    o = df["o"].to_numpy()[np.minimum(s["idx"].to_numpy(), len(df) - 1)]
    risk = (o - s["stop"].to_numpy()) * s["side"].to_numpy()
    rew = ((s["tgt"].to_numpy() - o) * s["side"].to_numpy()) if "tgt" in s else None
    flip = rs.random(len(s)) < 0.5
    s.loc[flip, "side"] *= -1
    s["stop"] = o - s["side"].to_numpy() * risk
    if rew is not None:
        s["tgt"] = o + s["side"].to_numpy() * rew
    return s


def evaluate(market: str, sig: pd.DataFrame, target_r: float = 2.0, max_bars: int = 60,
             min_risk_bp: float = 0.0, n_random: int = 3) -> dict:
    """Score a signal set on one market. Returns a flat dict (one row of a results table)."""
    df = get(market)
    sig = sig[sig["idx"] < len(df)]
    out = {"market": market}
    kw = dict(target_r=target_r, max_bars=max_bars, min_risk_bp=min_risk_bp, min_rr=0.0)
    tr = B.simulate(df, sig, costs=costs(market), **kw)
    tr2 = B.simulate(df, sig, costs=costs(market, 2.0), **kw)
    trg = B.simulate(df, sig, costs=B.ZERO, **kw)
    for name, part in (("IS", tr[tr.time < IS_END]), ("OOS", tr[tr.time >= IS_END])):
        st = B.stats(part)
        out[f"n_{name}"] = st.get("n", 0)
        out[f"avgR_{name}"] = st.get("avgR", np.nan)
    st = B.stats(tr)
    out.update({"n": st.get("n", 0), "avgR": st.get("avgR", np.nan), "win%": st.get("win%"),
                "maxDD_R": st.get("maxDD_R"), "lose_streak": st.get("lose_streak"),
                "per_mo": st.get("per_mo"), "gross_avgR": round(trg["r"].mean(), 3) if len(trg) else np.nan,
                "stress2x_avgR": round(tr2["r"].mean(), 3) if len(tr2) else np.nan,
                "risk_bp_med": round(tr["risk_bp"].median(), 1) if len(tr) else np.nan})
    rnd = []
    for seed in range(n_random):
        t = B.simulate(df, _random(sig, df, seed), costs=costs(market), **kw)
        rnd.append(t["r"].mean() if len(t) else np.nan)
    out["random_avgR"] = round(float(np.nanmean(rnd)), 3) if rnd else np.nan
    out["edge_vs_random"] = round(out["avgR"] - out["random_avgR"], 3) if out["n"] else np.nan
    return out


def trades(market: str, sig: pd.DataFrame, target_r=2.0, max_bars=60, k_cost=1.0) -> pd.DataFrame:
    """Trade list (for portfolio combination / drawdown simulation)."""
    df = get(market)
    t = B.simulate(df, sig[sig["idx"] < len(df)], target_r=target_r, max_bars=max_bars,
                   costs=costs(market, k_cost), min_risk_bp=0, min_rr=0.0)
    t["market"] = market
    return t


def passes(row: dict, min_n: int = 100) -> bool:
    """Gate for a single config (neighbourhood stability is checked separately)."""
    return (row.get("n", 0) >= min_n and row.get("avgR_IS", -1) > 0 and row.get("avgR_OOS", -1) > 0
            and row.get("stress2x_avgR", -1) > 0 and row.get("edge_vs_random", -1) > 0.1)
