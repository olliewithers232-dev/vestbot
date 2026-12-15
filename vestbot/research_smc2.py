"""SMC tournament round 2 (brain F49). Pre-registered families, trial count reported.

  A  HTF limit entries      tf 60/240 (and 15 for reference) x src swing/pd/htf x trig choch/ifvg x
                            entry brk/fvg/ob x target r2/r3 (resting limit, honest fills)
  B  market entry           same setups, enter at the next open after the trigger (no adverse
                            selection of limit fills), stop at the sweep extreme, target 2R/3R
  D  trapped-SMC-traders    after a reversal setup, if price breaks the sweep extreme within 12 bars
                            (the SMC stop gets run), enter in the BREAK direction at that price
                            (stop order + slippage), stop at the trigger close, target 2R
  filters (slices of A/B)   bias  = the setup side agrees with the daily trend (prior UTC-day close vs
                                    20-day SMA of closes)
                            noise = price at the trigger is beyond the day's noise band (F48) in the
                                    setup's direction (a confirmed trend day)
  C  BOS+FVG continuation   tf 15/60, all / noise-aligned only

Selection rule (fixed before running): dev (< 2026-07-01) n >= 60 and t >= 2.5, then holdout
(Jul-Dec 2026) mean R > 0 and t > 1 -> 'prevails'; survivors are checked on Vest's own data.
Run: python -m vestbot.research_smc2
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from vestbot import backtest as B
from vestbot.research_pro import sessions
from vestbot.research_smc import MARKETS, MIN_RISK_BP, run_sig
from vestbot.strats import smc

DEV_END = pd.Timestamp("2026-07-01", tz="UTC")


def noise_state(df1m, times, px, cls):
    """+1 if px is above the day's upper noise band at that minute, -1 below the lower, 0 inside/undefined."""
    start, n, tz = ("00:00", 1440, "UTC") if cls == "crypto" else ("09:30", 390, "America/New_York")
    days, S = sessions(df1m, start=start, n_min=n, tz=tz)
    o0 = S["o"][:, 0]
    pc = np.concatenate([[np.nan], S["c"][:-1, -1]])
    sig = pd.DataFrame(np.abs(S["c"] / o0[:, None] - 1)).rolling(14, min_periods=14).mean().shift(1).to_numpy()
    ub = np.fmax(o0, pc)[:, None] * (1 + sig)
    lb = np.fmin(o0, pc)[:, None] * (1 - sig)
    dpos = {d: i for i, d in enumerate(days)}
    out = np.zeros(len(times))
    sh, sm = int(start[:2]), int(start[3:])
    for i, (t, p) in enumerate(zip(times, px)):
        tl = t.tz_convert(tz)
        d = dpos.get(tl.normalize().tz_localize(None))
        m = tl.hour * 60 + tl.minute - (sh * 60 + sm) - 1
        if d is None or not (0 <= m < n) or not np.isfinite(ub[d, m]):
            continue
        out[i] = 1 if p > ub[d, m] else (-1 if p < lb[d, m] else 0)
    return out


def daily_bias(df1m, times):
    dc = df1m["c"].resample("1D").last().dropna()
    b = np.sign(dc - dc.rolling(20).mean()).shift(1)   # known at the start of each UTC day
    return b.reindex(pd.DatetimeIndex(times).floor("D")).fillna(0).to_numpy()


def trap(df1m, st, tf, costs, min_risk_bp, wait=12, target_r=2.0):
    """Stop entry at the sweep extreme (st.stop) in the opposite direction of the SMC setup."""
    o, h, l, c = (df1m[k].to_numpy() for k in ("o", "h", "l", "c"))
    N = len(o)
    rows = []
    busy = -1
    for s in st.itertuples():
        i = s.idx
        if i <= busy or i >= N:
            continue
        side = -s.side                 # we trade the failure
        entry_lvl = s.stop             # the SMC stop (sweep extreme - 0.1 ATR)
        stop = s.px                    # back above the trigger close = the reversal worked after all
        fill = -1
        for j in range(i, min(i + wait * tf, N)):
            if (s.side > 0 and h[j] >= stop) or (s.side < 0 and l[j] <= stop):
                break                  # reversal kept going: no trap
            if (s.side > 0 and l[j] <= entry_lvl) or (s.side < 0 and h[j] >= entry_lvl):
                fill = j
                break
        if fill < 0:
            continue
        e = (min(entry_lvl, o[fill]) if side < 0 else max(entry_lvl, o[fill])) * (1 + side * (costs.half_spread + costs.stop_slip))
        risk = (e - stop) * side
        if risk <= 0 or 1e4 * risk / e < min_risk_bp:
            continue
        tgt = e + side * target_r * risk
        r = None
        for j in range(fill, min(fill + 48 * tf, N)):
            if (side > 0 and l[j] <= stop) or (side < 0 and h[j] >= stop):
                x = stop * (1 - side * (costs.half_spread + costs.stop_slip)); r = ((x - e) * side) / risk; break
            if (side > 0 and h[j] >= tgt * (1 + costs.tgt_through)) or (side < 0 and l[j] <= tgt * (1 - costs.tgt_through)):
                r = target_r; break
        if r is None:
            j = min(fill + 48 * tf, N - 1)
            r = ((c[j] * (1 - side * costs.half_spread) - e) * side) / risk
        r -= 2 * costs.taker * e / risk
        rows.append(dict(time=df1m.index[i], side=side, r=r))
        busy = j
    return pd.DataFrame(rows)


def summ(tr):
    out = {}
    for per, g in (("dev", tr[tr.time < DEV_END]), ("hold", tr[tr.time >= DEV_END])):
        r = g.r.to_numpy()
        out[f"{per}_n"] = len(r)
        out[f"{per}_R"] = r.mean() if len(r) else np.nan
        out[f"{per}_t"] = r.mean() / r.std() * np.sqrt(len(r)) if len(r) > 2 and r.std() > 0 else np.nan
    return out


def main():
    rows, trades = [], []

    def add(cfg, tr):
        if tr is None or len(tr) == 0:
            return
        rows.append(cfg | summ(tr))
        trades.append(tr[["time", "side", "r"]].assign(**cfg))

    for mkt, (cls, loader) in MARKETS.items():
        df = loader()
        df = df[~df.index.duplicated()].sort_index()
        costs = B.CLASS_COSTS[cls]
        mr = MIN_RISK_BP[cls]
        for tf in (15, 60, 240):
            for src, trig in itertools.product(("swing", "pd", "htf"), ("choch", "ifvg")):
                st = smc.reversal_setups(df, tf=tf, src=src, trigger=trig)
                if st.empty:
                    continue
                st["bias"] = daily_bias(df, st.time)
                st["noise"] = noise_state(df, st.time, st.px, cls)
                feat = st.set_index("time")[["bias", "noise"]]
                base = dict(mkt=mkt, tf=tf, src=src, trig=trig)
                # A: limit entries
                for entry, target in itertools.product(("brk", "fvg", "ob"), ("r2", "r3")):
                    tr = run_sig(df, st, entry, target, tf, costs, mr)
                    if len(tr):
                        tr = tr.join(feat, on="time", rsuffix="_")
                        al = tr.side == tr.bias
                        nz = tr.side == tr.noise
                        for flt, m in (("all", slice(None)), ("bias", al), ("noise", nz)):
                            add(base | dict(fam="A", entry=entry, target=target, flt=flt), tr[m])
                # B: market entry at the next open
                for tr_r in (2.0, 3.0):
                    sig = st[["idx", "side", "stop"]].copy()
                    tr = B.simulate(df, sig, target_r=tr_r, max_bars=48 * tf, costs=costs, min_risk_bp=mr,
                                    min_rr=0.0)
                    if len(tr):
                        tr = tr.join(feat, on="time", rsuffix="_")
                        for flt, m in (("all", slice(None)), ("bias", tr.side == tr.bias), ("noise", tr.side == tr.noise)):
                            add(base | dict(fam="B", entry="mkt", target=f"r{int(tr_r)}", flt=flt), tr[m])
                # D: trapped SMC traders
                add(base | dict(fam="D", entry="stop", target="r2", flt="all"), trap(df, st, tf, costs, mr))
            if tf in (15, 60):
                ct = smc.continuation_setups(df, tf=tf).assign(liq=np.nan)
                if len(ct):
                    ct["noise"] = noise_state(df, ct.time, ct.px, cls)
                    for target in ("r2", "r3"):
                        tr = run_sig(df, ct, "fvg", target, tf, costs, mr)
                        if len(tr):
                            tr = tr.join(ct.set_index("time")[["noise"]], on="time")
                            for flt, m in (("all", slice(None)), ("noise", tr.side == tr.noise)):
                                add(dict(mkt=mkt, tf=tf, src="-", trig="bos", fam="C", entry="fvg", target=target,
                                         flt=flt), tr[m])
            print(f"{mkt} tf={tf}: {len(rows)} configs", flush=True)
    res = pd.DataFrame(rows)
    res.to_csv("data/smc2_configs.csv", index=False)
    pd.concat(trades).to_parquet("data/smc2_trades.parquet")
    pd.set_option("display.width", 230)
    K = len(res)
    print(f"\nTRIALS: {K} configs. dev mean R {res.dev_R.mean():+.3f}; positive dev {100 * (res.dev_R > 0).mean():.0f}%")
    for col in ("fam", "tf", "flt", "mkt", "entry"):
        print(f"\nby {col}:\n" + res.groupby(col)[["dev_R", "hold_R"]].mean().round(3).to_string())
    win = res[(res.dev_n >= 60) & (res.dev_t >= 2.5) & (res.hold_R > 0) & (res.hold_t > 1)]
    print(f"\nPREVAILS (dev n>=60, t>=2.5; holdout R>0, t>1): {len(win)}")
    if len(win):
        print(win.round(3).to_string(index=False))
    top = res[res.dev_n >= 60].sort_values("dev_t", ascending=False).head(25)
    print("\nTOP 25 by dev t:\n" + top.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
