"""Workshop C (brain F54): do the strategies filter each other? The noise-band state of the UTC day
at the signal time (+1 above the upper band, -1 below the lower, 0 inside) vs cascade_fast longs and
wick-flush longs (BTC/ETH, all costs). Pre-registered filters: 'not down' (state != -1), 'up only'.
Dev < 2026-07-01 chooses, holdout judges. Run: python -m vestbot.research_regime"""
import numpy as np
import pandas as pd

from vestbot import backtest as B
from vestbot import flowdata
from vestbot.research_smc2 import noise_state
from vestbot.strats import crypto as CR
from vestbot.strats import flowflip as FF

DEV_END = pd.Timestamp("2026-07-01", tz="UTC")
rows = []
k = B.CLASS_COSTS["crypto"]
for sym in ("BTCUSDT", "ETHUSDT"):
    df = flowdata.load(sym)
    df = df[~df.index.duplicated()].sort_index()
    c = df["c"].to_numpy()
    sig = CR.signals_shock(df[["o", "h", "l", "c", "v"]], tf=30, k=2.0, mode="cont", vol_mult=5.0)
    sig = sig[sig.side > 0]
    tr = B.simulate(df, sig, target_r=1.5, max_bars=960, costs=k)
    idx = df.index.get_indexer(tr.time)
    tr["state"] = noise_state(df, tr.time, c[np.maximum(idx - 1, 0)], "crypto")
    rows.append(tr[["time", "r", "state"]].assign(strat="cascade", sym=sym))
    ws = FF.signals_wick(df, move_k=8.0, limit_at="bottom", fill_from=1, sides="long")
    wt = FF.simulate_wick(df, ws, target_r=2.0)
    widx = df.index.get_indexer(wt.time)
    wt["state"] = noise_state(df, wt.time, c[np.maximum(widx - 1, 0)], "crypto")
    rows.append(wt[["time", "r", "state"]].assign(strat="wick", sym=sym))
t = pd.concat(rows)
t["per"] = np.where(t.time < DEV_END, "dev", "hold")
tt = lambda x: x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 else np.nan
pd.set_option("display.width", 200)
for s, g in t.groupby("strat"):
    print(f"\n== {s}")
    print(g.groupby(["state", "per"]).r.agg(["mean", "count"]).unstack("per").round(3).to_string())
    for flt, m in (("all", g.state > -9), ("not down (state != -1)", g.state != -1), ("up only (state = +1)", g.state == 1),
                   ("inside only (state = 0)", g.state == 0)):
        x = g[m]
        print(f"  {flt:26s} " + " | ".join(f"{p} n={len(y):3d} {y.mean():+.3f}R t={tt(y):+.2f}"
                                             for p, y in ((p, x[x.per == p].r) for p in ("dev", "hold"))))
