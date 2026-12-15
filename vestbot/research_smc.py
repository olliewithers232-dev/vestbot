"""SMC sweep (brain F46+): every liquidity source x trigger x entry x target on BTC/ETH/NDX/SPX, 5m/15m.
Resting LIMIT entries via backtest.simulate_limit (fill only when price trades THROUGH the limit; fill
bar touching the stop = loss; cancelled if the target trades first). Dev < 2026-07-01 chooses,
Jul-Dec 2026 judges. Writes every trade with its setup features to data/smc_trades.parquet.
Run: python -m vestbot.research_smc
"""
from __future__ import annotations

import gc
import itertools

import numpy as np
import pandas as pd

from vestbot import backtest as B
from vestbot import duka, flowdata
from vestbot.strats import smc

DEV_END = pd.Timestamp("2026-07-01", tz="UTC")
MARKETS = {"BTC": ("crypto", lambda: flowdata.load("BTCUSDT")[["o", "h", "l", "c", "v", "buy_v"]]),
           "ETH": ("crypto", lambda: flowdata.load("ETHUSDT")[["o", "h", "l", "c", "v", "buy_v"]]),
           "NDX": ("index", lambda: duka.load("USATECHIDXUSD")[["o", "h", "l", "c", "v"]]),
           "SPX": ("index", lambda: duka.load("USA500IDXUSD")[["o", "h", "l", "c", "v"]])}
MIN_RISK_BP = {"crypto": 15.0, "index": 8.0}
SRCS = ("swing", "eq", "pd", "asia", "htf")
TRIGS = ("choch", "ifvg")
TARGETS = ("r2", "r3", "liq")


def run_sig(df, setups, entry, target, tf, costs, min_risk_bp):
    s = setups.dropna(subset=[f"lim_{entry}"]).copy()
    if s.empty:
        return pd.DataFrame()
    s["limit"] = s[f"lim_{entry}"]
    risk = (s.limit - s.stop) * s.side
    s = s[(risk > 0) & (1e4 * risk / s.limit >= min_risk_bp) & ((s.px - s.limit) * s.side > 0)]
    if s.empty:
        return pd.DataFrame()
    risk = (s.limit - s.stop) * s.side
    if target == "liq":
        rr = (s.liq - s.limit) * s.side / risk
        s["tgt"] = np.where(np.isfinite(rr) & (rr >= 1.5), s.liq, s.limit + s.side * 3 * risk)
    else:
        s["tgt"] = s.limit + s.side * float(target[1:]) * risk
    tr = B.simulate_limit(df, s[["idx", "side", "limit", "stop", "tgt"]], expire=12 * tf,
                          max_bars=48 * tf, costs=costs)
    tr = tr[tr.filled]
    if tr.empty:
        return tr
    feats = s.set_index("time")
    keep = [c for c in ("kz", "hour", "depth_atr", "disp_atr", "vol_ratio", "against_share", "age",
                        "bars_to_trigger", "atr_bp") if c in feats]
    tr = tr.join(feats[keep], on="time")
    return tr


def summarize(tr: pd.DataFrame) -> dict:
    out = {}
    for per, g in (("dev", tr[tr.time < DEV_END]), ("hold", tr[tr.time >= DEV_END])):
        r = g.r.to_numpy()
        out[f"{per}_n"] = len(r)
        out[f"{per}_R"] = r.mean() if len(r) else np.nan
        out[f"{per}_t"] = r.mean() / r.std() * np.sqrt(len(r)) if len(r) > 2 and r.std() > 0 else np.nan
    return out


def main():
    allt, rows = [], []
    for mkt, (cls, loader) in MARKETS.items():
        df = loader()
        df = df[~df.index.duplicated()].sort_index()
        costs = B.CLASS_COSTS[cls]
        for tf in (5, 15):
            for src, trig in itertools.product(SRCS, TRIGS):
                st = smc.reversal_setups(df, tf=tf, src=src, trigger=trig)
                if st.empty:
                    continue
                entries = smc.ENTRIES + (("ifvg",) if trig == "ifvg" else ())
                for entry, target in itertools.product(entries, TARGETS):
                    tr = run_sig(df, st, entry, target, tf, costs, MIN_RISK_BP[cls])
                    if tr.empty:
                        continue
                    cfg = dict(mkt=mkt, model="rev", tf=tf, src=src, trig=trig, entry=entry, target=target)
                    rows.append(cfg | summarize(tr) | {"setups": len(st)})
                    allt.append(tr.assign(**cfg))
            ct = smc.continuation_setups(df, tf=tf)
            for target in ("r2", "r3"):
                ct2 = ct.assign(liq=np.nan)
                tr = run_sig(df, ct2, "fvg", target, tf, costs, MIN_RISK_BP[cls])
                if len(tr):
                    cfg = dict(mkt=mkt, model="bos", tf=tf, src="-", trig="bos", entry="fvg", target=target)
                    rows.append(cfg | summarize(tr) | {"setups": len(ct)})
                    allt.append(tr.assign(**cfg))
            print(f"{mkt} tf={tf} done ({len(rows)} configs)", flush=True)
        del df
        gc.collect()
    res = pd.DataFrame(rows)
    res.to_csv("data/smc_configs.csv", index=False)
    pd.concat(allt).to_parquet("data/smc_trades.parquet")
    pd.set_option("display.width", 220)
    print("\nconfigs:", len(res), "| dev avgR across all configs: mean %+.3f, share > 0: %.0f%%"
          % (res.dev_R.mean(), 100 * (res.dev_R > 0).mean()))
    for col in ("mkt", "tf", "src", "trig", "entry", "target", "model"):
        g = res.groupby(col)[["dev_R", "hold_R"]].mean().round(3)
        print(f"\nby {col}:\n{g.to_string()}")
    top = res[res.dev_n >= 80].sort_values("dev_t", ascending=False).head(30)
    print("\nTOP 30 by dev t (n>=80):\n" + top.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
