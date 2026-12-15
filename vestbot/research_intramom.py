"""Research #11: intraday momentum (Gao, Han, Li & Zhou 2018, JFE): the first half-hour return
(prior 16:00 close -> 10:00 NY) predicts the last half-hour return (15:30 -> 16:00 NY).
Trade: at 15:30 NY go in the direction of the first-half-hour return, exit 15:59 NY; index costs
(entry + exit at market). Dev <= 2026-06-30 (choose), holdout after (judge). Also the variant that
adds the 15:00-15:30 return (the paper's 'r12'). Run: python -m vestbot.research_intramom"""
import numpy as np
import pandas as pd

from vestbot.backtest import CLASS_COSTS
from vestbot.research_monday import load_1m

C = CLASS_COSTS["index"]
COST_BP = (2 * (C.half_spread + C.entry_slip + C.taker)) * 1e4


def px(s, hhmm):
    t = s.between_time(hhmm, hhmm)
    return t.o.iloc[0] if len(t) else np.nan


def table(path):
    d = load_1m(path)
    rows, prev = [], None
    for day, s in d.groupby(d.index.normalize()):
        s = s.between_time("09:30", "15:59")
        if len(s) < 380:
            continue
        r = dict(day=day, c_prev=prev, p1000=px(s, "10:00"), p1500=px(s, "15:00"), p1530=px(s, "15:30"),
                 c=s.c.iloc[-1])
        rows.append(r)
        prev = s.c.iloc[-1]
    t = pd.DataFrame(rows).dropna()
    t["r1"] = t.p1000 / t.c_prev - 1
    t["r12"] = t.p1530 / t.p1500 - 1
    t["rL"] = t.c / t.p1530 - 1
    return t


for name, p in [("NDX", "data/duka/USATECHIDXUSD_1m.parquet"), ("SPX", "data/duka/USA500IDXUSD_1m.parquet")]:
    t = table(p)
    print(f"\n{name}: {len(t)} days, cost {COST_BP:.1f}bp round trip")
    for per, g in (("dev", t[t.day <= "2026-06-30"]), ("hold", t[t.day > "2026-06-30"])):
        for sig in ("r1", "r1+r12"):
            x = g.r1 if sig == "r1" else g.r1 + g.r12
            for thr in (0.0, 0.005):
                m = x.abs() > thr
                pnl = (np.sign(x[m]) * g.rL[m]) * 1e4 - COST_BP
                print(f"  {per:4s} {sig:6s} |x|>{thr:.1%}: n={m.sum():3d} net {pnl.mean():+5.1f}bp/trade "
                      f"win {(pnl > 0).mean():.0%} corr(x,rL)={np.corrcoef(x, g.rL)[0, 1]:+.2f}")
