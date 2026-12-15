"""SMC novel filters (brain F47): SMT divergence (BTC<->ETH, NDX<->SPX), flip-leg aggressor flow
(Binance taker buys, crypto), liquidity stack (levels taken by one sweep). Reversal setups on 15m and
60m, sources swing/htf/eq, triggers choch/ifvg, entries fvg/ob/brk, 2R. Dev < 2026-07-01 chooses.
Run: python -m vestbot.research_smc_novel"""
import itertools

import numpy as np
import pandas as pd

from vestbot import backtest as B
from vestbot.research_smc import MARKETS, MIN_RISK_BP, run_sig
from vestbot.strats import smc

PAIR = {"BTC": "ETH", "ETH": "BTC", "NDX": "SPX", "SPX": "NDX"}


def smt(setups, partner):
    t = partner.index
    L, H = partner.l.to_numpy(), partner.h.to_numpy()
    out = []
    for r in setups.itertuples():
        a, b, c = (int(t.searchsorted(x)) for x in (r.birth_t, r.sweep_t, r.time))
        if b - a < 1 or c - b < 1:
            out.append(np.nan); continue
        if r.side > 0:
            out.append(float(L[b:c].min() > L[a:b].min()))   # partner held its low = divergence
        else:
            out.append(float(H[b:c].max() < H[a:b].max()))
    return np.array(out)


def main():
    data = {}
    for m, (cls, loader) in MARKETS.items():
        d = loader(); data[m] = d[~d.index.duplicated()].sort_index()
    rows = []
    for mkt, (cls, _) in MARKETS.items():
        df = data[mkt]
        for tf, src, trig in itertools.product((15, 60), ("swing", "htf", "eq"), ("choch", "ifvg")):
            st = smc.reversal_setups(df, tf=tf, src=src, trigger=trig)
            if st.empty:
                continue
            st["smt"] = smt(st, data[PAIR[mkt]])
            for entry in ("fvg", "ob", "brk"):
                tr = run_sig(df, st, entry, "r2", tf, B.CLASS_COSTS[cls], MIN_RISK_BP[cls])
                if tr.empty:
                    continue
                tr = tr.join(st.set_index("time")[["smt", "leg_flow", "n_hit"]], on="time")
                rows.append(tr.assign(mkt=mkt, tf=tf, src=src, trig=trig, entry=entry))
        print(mkt, "done", flush=True)
    t = pd.concat(rows)
    t.to_parquet("data/smc_novel_trades.parquet")
    t["per"] = np.where(t.time < pd.Timestamp("2026-07-01", tz="UTC"), "dev", "hold")
    pd.set_option("display.width", 200)

    def show(name, key):
        g = t.groupby(["per", key], observed=True).r.agg(["mean", "count"]).unstack(0).round(3)
        print(f"\n-- {name}\n{g.to_string()}")
        g2 = t.groupby(["mkt", "per", key], observed=True).r.mean().unstack([1, 2]).round(3)
        print(g2.to_string())
    show("SMT divergence (1 = partner did NOT confirm the sweep)", "smt")
    t["stack"] = np.minimum(t.n_hit, 3)
    show("liquidity stack (levels taken by the sweep, 3 = 3+)", "stack")
    c = t[t.mkt.isin(["BTC", "ETH"])].copy()
    e = np.nanquantile(c[c.per == "dev"].leg_flow, [0, .2, .4, .6, .8, 1]); e[0], e[-1] = -np.inf, np.inf
    c["flow_q"] = pd.cut(c.leg_flow, e)
    g = c.groupby(["per", "flow_q"], observed=True).r.agg(["mean", "count"]).unstack(0).round(3)
    print(f"\n-- flip-leg aggressor share WITH the trade (crypto, dev quintiles)\n{g.to_string()}")
    combo = c[(c.smt == 1) & (c.leg_flow >= e[4])]
    print("\n-- combo SMT=1 & top-quintile flip flow:",
          combo.groupby("per").r.agg(["mean", "count"]).round(3).to_dict())


if __name__ == "__main__":
    main()
