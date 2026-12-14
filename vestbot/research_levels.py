"""Grid runner for the level-based variants with baselines and IS/OOS split."""
from __future__ import annotations

import itertools
from dataclasses import replace

import pandas as pd

from . import backtest as B
from . import levels as LV

SPLIT = pd.Timestamp("2026-01-01", tz="UTC")

GRIDS = {
    "V1_asia": dict(kind=["asia"], kmax=[0.5, 1.0], R=[1, 3], target=[2.0, 0], H=[30, 60]),
    "V2_pdhl": dict(kind=["pdhl"], kmax=[0.5, 1.0], displacement=[False, True], target=[2.0, 3.0], H=[30, 60]),
    "V6_or": dict(kind=["or"], or_minutes=[15, 30], kmax=[0.25, 0.5], target=[2.0, 0], H=[60]),
}


def run_one(df, cfg: LV.Cfg, costs: B.Costs):
    sig = LV.signals(df, cfg, costs)
    tgt_r = cfg.target if cfg.target else 2.0
    tr = B.simulate(df, sig, target_r=tgt_r, max_bars=cfg.H, costs=costs, min_risk_bp=0, min_rr=2.0)
    return tr


def summarize(tr):
    out = {}
    for name, part in (("IS", tr[tr.time < SPLIT]), ("OOS", tr[tr.time >= SPLIT])):
        s = B.stats(part)
        out[f"n_{name}"] = s.get("n", 0)
        out[f"avgR_{name}"] = s.get("avgR")
        out[f"win_{name}"] = s.get("win%")
        out[f"dd_{name}"] = s.get("maxDD_R")
    return out


def grid(datasets: dict, variant: str, base: LV.Cfg, costs_by_sym: dict, baselines=True):
    """datasets: {symbol: df1m}. Pools trades across symbols per config."""
    g = GRIDS[variant]
    keys = list(g)
    rows = []
    for vals in itertools.product(*(g[k] for k in keys)):
        cfg = replace(base, **dict(zip(keys, vals)))
        modes = ["fade", "random", "breakout"] if baselines else ["fade"]
        for mode in modes:
            c2 = replace(cfg, mode=mode)
            trs = []
            for sym, df in datasets.items():
                tr = run_one(df, c2, costs_by_sym[sym])
                tr["sym"] = sym
                trs.append(tr)
            tr = pd.concat(trs, ignore_index=True)
            rows.append({"variant": variant, **dict(zip(keys, vals)), "mode": mode, **summarize(tr)})
    return pd.DataFrame(rows)
