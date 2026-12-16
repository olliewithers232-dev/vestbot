"""Forward record (research queue #4, brain F55): replay every live strategy's EXACT rules on Vest's own
1m data from the day each strategy was fixed, independent of whether the paper bots were up (the cloud
copy sleeps between scheduled runs). Persists to state/forward_trades.csv (merged; Vest keeps only
~4 weeks of 1m, so old rows are kept). Compare with the backtest expectations in EXPECT.
Not covered: wick_flush (needs the live trades-stream flow), selloff_idx / tom_idx (rare; their bots log).
Run: python -m vestbot.forward
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest as B
from . import vest

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "state" / "forward_trades.csv"
START = {"cascade": "2026-12-14", "cascade_trend": "2026-12-16 03:30", "orb_eth": "2026-12-14 22:38",
         "smc": "2026-12-15 22:01", "noiseE": "2026-12-15 20:40", "noiseB": "2026-12-15 20:40",
         "noiseN": "2026-12-16 03:11"}
# backtest expectation per trade (R) or per session (% of notional at 1x)
EXPECT = {"cascade": "+0.14R/trade (F22/F54)", "cascade_trend": "+0.18R/trade (F54)",
          "orb_eth": "+0.12R/trade (F37; Dec -0.56R)", "smc": "+0.09R/trade (F49)",
          "noiseE": "+0.05..+0.15%/day (F48/F51)", "noiseB": "~0 (fails dev, tracked)",
          "noiseN": "+0.01%/session (F48)"}


def _bars(sym, days=40):
    d = vest.klines_history(sym, "1m", start_ms=int((time.time() - days * 86400) * 1000))
    d.index = pd.to_datetime(d["ts"], unit="ms", utc=True)
    return d[~d.index.duplicated()].sort_index()[["o", "h", "l", "c", "v"]]


def _closed(df, tr, max_col=None):
    """Keep trades whose exit bar is inside the data (a trade still running is not counted yet)."""
    i0 = df.index.get_indexer(tr["time"])
    return tr[(i0 + tr["bars"].to_numpy()) < len(df) - 1]


def run() -> pd.DataFrame:
    from .research_pro import noise_area, pnl, sessions
    from .research_smc2 import noise_state
    from .strats import crypto as CR
    from .strats import orb as ORB
    k = B.CLASS_COSTS["crypto"]
    rows = []
    data = {s: _bars(s) for s in ("BTC-PERP", "ETH-PERP", "NDX-USD-PERP")}
    for sym in ("BTC-PERP", "ETH-PERP"):
        df = data[sym]
        c = df["c"].to_numpy()
        sig = CR.signals_shock(df, tf=30, k=2.0, mode="cont", vol_mult=5.0)
        sig = sig[sig.side > 0]
        if len(sig):
            tr = _closed(df, B.simulate(df, sig, target_r=1.5, max_bars=960, costs=k))
            if len(tr):
                idx = df.index.get_indexer(tr.time)
                st = noise_state(df, tr.time, c[np.maximum(idx - 1, 0)], "crypto")
                for t, r, s in zip(tr.time, tr.r, st):
                    rows.append(dict(strat="cascade", sym=sym, time=t, side=1, value=r, unit="R"))
                    if s == 1:
                        rows.append(dict(strat="cascade_trend", sym=sym, time=t, side=1, value=r, unit="R"))
        days, S = sessions(df, start="00:00", n_min=1440, tz="UTC")
        if len(days):
            r, _ = pnl(noise_area(days, S, check_every=60, first_check=60), S["c"], cost=k.half_spread + k.entry_slip + k.taker)
            for d, x in zip(days, r):
                if x != 0:
                    rows.append(dict(strat="noiseE" if sym == "ETH-PERP" else "noiseB", sym=sym,
                                     time=pd.Timestamp(d, tz="UTC") + pd.Timedelta(hours=23, minutes=59), side=0,
                                     value=100 * x, unit="%/day@1x"))
    # ORB on ETH
    df = data["ETH-PERP"]
    sg = ORB.signals(df, or_min=15, mode="breakout", stop="opp")
    if len(sg):
        tr = B.simulate(df, sg, target_r=10.0, max_bars=400, costs=k, keep_cols=("max_bars",)) if "keep_cols" in B.simulate.__code__.co_varnames else B.simulate(df, sg, target_r=10.0, max_bars=400, costs=k)
        tr = _closed(df, tr)
        rows += [dict(strat="orb_eth", sym="ETH-PERP", time=t, side=s, value=r, unit="R") for t, s, r in zip(tr.time, tr.side, tr.r)]
    # NDX noise (session)
    nd = data["NDX-USD-PERP"]
    days, S = sessions(nd)
    if len(days):
        ki = B.CLASS_COSTS["index"]
        r, _ = pnl(noise_area(days, S), S["c"], cost=ki.half_spread + ki.entry_slip + ki.taker)
        for d, x in zip(days, r):
            if x != 0:
                rows.append(dict(strat="noiseN", sym="NDX-USD-PERP", time=pd.Timestamp(d).tz_localize("America/New_York").tz_convert("UTC") + pd.Timedelta(hours=6, minutes=29),
                                 side=0, value=100 * x, unit="%/session@1x"))
    # SMC breaker (rolling hourly detection exactly as the live bot, then honest limit fills)
    from . import smcbot as SB
    for sym in ("BTC-PERP", "ETH-PERP"):
        df = data[sym]
        t0 = max(pd.Timestamp(START["smc"], tz="UTC"), df.index[0] + pd.Timedelta(days=SB.WARM_DAYS))
        orders = []
        for h in pd.date_range(t0.ceil("h"), df.index[-1].floor("h"), freq="1h"):
            w = df[(df.index < h) & (df.index >= h - pd.Timedelta(days=SB.WARM_DAYS))]
            for o in SB.detect(w, h)[:1]:
                orders.append(dict(idx=int(df.index.searchsorted(h)), side=o["side"], limit=o["limit"], stop=o["stop"], tgt=o["target"]))
        if orders:
            tr = B.simulate_limit(df, pd.DataFrame(orders), expire=SB.EXPIRE_MIN, max_bars=SB.HOLD_MIN, costs=k)
            tr = tr[tr.filled]
            tr = _closed(df, tr)
            rows += [dict(strat="smc", sym=sym, time=t, side=s, value=r, unit="R") for t, s, r in zip(tr.time, tr.side, tr.r)]
    new = pd.DataFrame(rows)
    if len(new):
        new = new[[t >= pd.Timestamp(START[s], tz="UTC") for s, t in zip(new.strat, new.time)]]
    old = pd.read_csv(OUT, parse_dates=["time"]) if OUT.exists() else pd.DataFrame()
    allr = pd.concat([old, new]) if len(old) else new
    if len(allr):
        allr["time"] = pd.to_datetime(allr["time"], utc=True)
        allr = allr.drop_duplicates(["strat", "sym", "time"], keep="last").sort_values("time")
        OUT.parent.mkdir(exist_ok=True)
        allr.to_csv(OUT, index=False)
    return allr


def summary(allr: pd.DataFrame) -> str:
    lines = [f"Forward record since go-live (Vest's own prices; {OUT.name}):"]
    for s in START:
        g = allr[allr.strat == s] if len(allr) else allr
        if not len(g):
            lines.append(f"  {s:14s} n=0    (since {START[s]}) | expected {EXPECT[s]}")
            continue
        lines.append(f"  {s:14s} n={len(g):<4d} mean {g.value.mean():+.3f} {g.unit.iloc[0]:13s} sum {g.value.sum():+.2f} "
                     f"| expected {EXPECT[s]}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summary(run()))
