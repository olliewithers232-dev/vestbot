"""'Spam random trades' (user request 2026-12-16; brain F57).
Random entry minutes on BTC/ETH (Binance 1m + taker flow, funding, OI) and NDX/SPX (Dukascopy 1m).
Every entry is scored LONG and SHORT after Vest costs, for:
  fwd15/fwd60/fwd240   hold H minutes (net bp)
  brk                  bracket: stop 1 x one-hour sigma, target 2x, max 24h (R)
Features at entry (data <= t only): returns z-scored at 5/15/60/240/1440 min, vol ratio (1h vs 1d),
vol level vs 30d, position in the 24h range, signed noise ratio (move from the UTC-day/session open
vs the 14-day typical move at that minute), distance from day VWAP, trend vs 1d/5d SMA, volume surge,
hour, weekday; crypto: taker buy share 15m/60m, funding, OI change 1h/24h, taker long/short ratio.
Then: (1) bucket scan of each feature on dev vs holdout (what works, and does it persist), and
(2) LightGBM trained on dev only, judged on the holdout by prediction decile (day-clustered t-stats).
Run: python -m vestbot.research_random
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from numba import njit

from vestbot import backtest as B
from vestbot import duka, flowdata

DEV_END = pd.Timestamp("2026-07-01", tz="UTC")
N_PER_MKT = 150_000
RNG = np.random.default_rng(42)


@njit(cache=True)
def bracket(h, l, c, idx, dist, max_bars, cost_frac):
    """R of a long and a short bracket from close[idx]: stop dist, target 2*dist (stop first if both)."""
    n = len(idx)
    rl, rs = np.full(n, np.nan), np.full(n, np.nan)
    N = len(c)
    for k in range(n):
        i = idx[k]
        e, d = c[i], dist[k]
        if not (d > 0) or i + 1 >= N:
            continue
        last = min(i + max_bars, N - 1)
        # long
        x = np.nan
        for t in range(i + 1, last + 1):
            if l[t] <= e - d:
                x = -1.0
                break
            if h[t] >= e + 2 * d:
                x = 2.0
                break
        if np.isnan(x):
            x = (c[last] - e) / d
        rl[k] = x - cost_frac * e / d
        x = np.nan
        for t in range(i + 1, last + 1):
            if h[t] >= e + d:
                x = -1.0
                break
            if l[t] <= e - 2 * d:
                x = 2.0
                break
        if np.isnan(x):
            x = (e - c[last]) / d
        rs[k] = x - cost_frac * e / d
    return rl, rs


def features(df: pd.DataFrame, cls: str, sym: str) -> pd.DataFrame:
    c = df["c"]
    lr = np.log(c).diff()
    sd1 = lr.rolling(1440, min_periods=600).std()
    F = pd.DataFrame(index=df.index)
    for k in (5, 15, 60, 240, 1440):
        F[f"z{k}"] = np.log(c / c.shift(k)) / (sd1 * np.sqrt(k))
    F["volratio"] = lr.rolling(60).std() / sd1
    F["vol30"] = sd1 / sd1.rolling(30 * 1440, min_periods=5 * 1440).mean()
    hi, lo = df["h"].rolling(1440).max(), df["l"].rolling(1440).min()
    F["rng24"] = (c - lo) / (hi - lo)
    # session open: UTC day (crypto) / 09:30 NY (index; outside the session -> NaN)
    if cls == "crypto":
        key = df.index.floor("D")
        mins = (df.index.hour * 60 + df.index.minute).to_numpy()
    else:
        ny = df.index.tz_convert("America/New_York")
        key = ny.normalize()
        mins = (ny.hour * 60 + ny.minute - 570).to_numpy()
    day_open = df["o"].groupby(key).transform("first") if cls == "crypto" else \
        df["o"].where(mins == 0).groupby(key).transform("max")
    mv = np.log(c / day_open)
    if cls != "crypto":  # BUGFIX (F57): before 09:30 the session open is in the FUTURE -> no value
        mv = mv.where(mins >= 0)
    F["open_move"] = mv / (sd1 * np.sqrt(np.maximum(mins, 1)))
    # signed noise ratio: move from the open vs the 14-day mean |move| at the same minute of day
    absmv = pd.DataFrame({"k": key, "m": mins, "a": mv.abs().to_numpy()}, index=df.index)
    piv = absmv.pivot_table(index="k", columns="m", values="a", aggfunc="last")
    sig = piv.rolling(14, min_periods=10).mean().shift(1)
    sig_long = sig.stack().rename("sig")
    j = absmv.join(sig_long, on=["k", "m"])
    F["noise"] = mv / j["sig"].to_numpy()
    tp = (df["h"] + df["l"] + c) / 3
    vv = df["v"].clip(lower=1e-9)
    vw = (tp * vv).groupby(key).cumsum() / vv.groupby(key).cumsum()
    F["vwap_dist"] = np.log(c / vw) / (sd1 * np.sqrt(60))
    F["sma1d"] = np.log(c / c.rolling(1440).mean()) / (sd1 * np.sqrt(1440))
    F["sma5d"] = np.log(c / c.rolling(7200).mean()) / (sd1 * np.sqrt(7200))
    F["volsurge"] = df["v"].rolling(60).sum() / df["v"].rolling(60).sum().rolling(7 * 1440, min_periods=1440).median()
    F["hour"] = df.index.hour
    F["dow"] = df.index.dayofweek
    if cls == "crypto":
        for k in (15, 60):
            F[f"buy{k}"] = df["buy_v"].rolling(k).sum() / df["v"].rolling(k).sum()
        fu = pd.read_parquet(f"data/{sym}_funding.parquet").sort_values("time")
        fu["time"] = pd.to_datetime(fu["time"], utc=True).dt.as_unit("ns")
        tidx = pd.DataFrame({"t": df.index.as_unit("ns")})
        F["funding"] = pd.merge_asof(tidx, fu.rename(columns={"time": "t"}), on="t",
                                     direction="backward")["last_funding_rate"].to_numpy()
        me = pd.read_parquet(f"data/{sym}_metrics.parquet").sort_values("time")
        me["time"] = (pd.to_datetime(me["time"], utc=True) + pd.Timedelta(minutes=5)).dt.as_unit("ns")  # conservative availability lag
        me = me.set_index("time")
        oi = me["sum_open_interest"]
        mm = pd.DataFrame({"oi1h": np.log(oi / oi.shift(12)), "oi24h": np.log(oi / oi.shift(288)),
                           "taker_ls": me["sum_taker_long_short_vol_ratio"], "top_ls": me["sum_toptrader_long_short_ratio"]})
        mm = mm.reset_index().rename(columns={"time": "t"})
        mg = pd.merge_asof(tidx, mm, on="t", direction="backward")
        for col in ("oi1h", "oi24h", "taker_ls", "top_ls"):
            F[col] = mg[col].to_numpy()
    return F


def build(mkt, cls, df, sym=None):
    df = df[~df.index.duplicated()].sort_index()
    F = features(df, cls, sym)
    k = B.CLASS_COSTS[cls]
    cost = 2 * (k.half_spread + k.entry_slip + k.taker)  # round trip, market in and out
    c = df["c"].to_numpy()
    lo_i = int(df.index.searchsorted(df.index[0] + pd.Timedelta(days=31)))
    cand = np.arange(lo_i, len(df) - 1500)
    if cls == "index":  # only minutes with data in a normal trading day; keep RTH + overnight (Vest trades ~24h)
        pass
    idx = np.sort(RNG.choice(cand, size=min(N_PER_MKT, len(cand)), replace=False))
    out = F.iloc[idx].copy()
    out["mkt"] = mkt
    for H in (15, 60, 240):
        f = np.log(c[idx + H] / c[idx]) * 1e4
        out[f"L{H}"] = f - cost * 1e4
        out[f"S{H}"] = -f - cost * 1e4
    lr = np.log(df["c"]).diff()
    sd1 = lr.rolling(1440, min_periods=600).std().to_numpy()
    dist = c[idx] * sd1[idx] * np.sqrt(60)
    rl, rs = bracket(df["h"].to_numpy(), df["l"].to_numpy(), c, idx.astype(np.int64), dist, 1440, cost)
    out["Lbrk"], out["Sbrk"] = rl, rs
    return out


def day_t(x: pd.Series) -> float:
    d = x.groupby(x.index.floor("D")).mean()
    return d.mean() / d.std() * np.sqrt(len(d)) if len(d) > 2 and d.std() > 0 else np.nan


def main():
    import lightgbm as lgb
    groups = {"crypto": [("BTC", "BTCUSDT"), ("ETH", "ETHUSDT")], "index": [("NDX", "USATECHIDXUSD"), ("SPX", "USA500IDXUSD")]}
    pd.set_option("display.width", 230)
    import sys
    only = sys.argv[1:] or list(groups)
    for cls, mk in ((k, v) for k, v in groups.items() if k in only):
        parts = []
        for name, sym in mk:
            df = flowdata.load(sym)[["o", "h", "l", "c", "v", "buy_v"]] if cls == "crypto" else duka.load(sym)[["o", "h", "l", "c", "v"]]
            parts.append(build(name, cls, df, sym))
            print(f"{name}: {len(parts[-1])} random entries", flush=True)
        D = pd.concat(parts).dropna(subset=["z1440", "L60"])
        D.to_parquet(f"data/random_{cls}.parquet")
        dev, hold = D[D.index < DEV_END], D[D.index >= DEV_END + pd.Timedelta(days=1)]
        feats = [c for c in D.columns if c not in ("mkt",) and not c[0] in "LS" or c in ("sma1d", "sma5d")]
        feats = [c for c in feats if not (c.startswith("L") or c.startswith("S")) or c in ("sma1d", "sma5d")]
        print(f"\n######## {cls.upper()}: dev {len(dev)}, holdout {len(hold)} random entries; features {feats}")
        print("\nUNCONDITIONAL (net of costs): long/short 60m bp, bracket R")
        for nm, g in (("dev", dev), ("hold", hold)):
            print(f"  {nm}: L60 {g.L60.mean():+.2f}bp S60 {g.S60.mean():+.2f}bp | Lbrk {g.Lbrk.mean():+.3f}R Sbrk {g.Sbrk.mean():+.3f}R")
        # (1) bucket scan: quintiles on dev, applied to holdout; best side per bucket
        print("\nBUCKET SCAN (dev quintile edges): bracket R for LONG / SHORT, dev -> holdout; * = same sign & both > 0")
        rows = []
        for f in feats:
            x = dev[f].dropna()
            if x.nunique() < 5:
                continue
            e = np.unique(np.nanquantile(x, [0, .2, .4, .6, .8, 1]))
            if len(e) < 3:
                continue
            e[0], e[-1] = -np.inf, np.inf
            for q, (a, b) in enumerate(zip(e[:-1], e[1:])):
                md, mh = (dev[f] > a) & (dev[f] <= b), (hold[f] > a) & (hold[f] <= b)
                for side in ("L", "S"):
                    rd, rh = dev.loc[md, f"{side}brk"], hold.loc[mh, f"{side}brk"]
                    rows.append(dict(feature=f, q=q + 1, lo=a, hi=b, side=side, dev_R=rd.mean(), dev_t=day_t(rd),
                                     hold_R=rh.mean(), hold_t=day_t(rh), n_dev=len(rd), n_hold=len(rh)))
        S = pd.DataFrame(rows)
        S["both"] = (S.dev_R > 0) & (S.hold_R > 0)
        S.to_csv(f"data/random_buckets_{cls}.csv", index=False)
        print(S[S.both].sort_values("dev_t", ascending=False).head(20).round(3).to_string(index=False))
        # (2) LightGBM on dev, judged on the holdout
        for target in ("brk", "60"):
            y_dev = dev[f"L{target}"] - dev[f"S{target}"]   # > 0 favours long
            params = dict(objective="regression", learning_rate=0.03, num_leaves=15, min_data_in_leaf=2000,
                          feature_fraction=0.7, bagging_fraction=0.7, bagging_freq=1, lambda_l2=10, verbose=-1)
            m = lgb.train(params, lgb.Dataset(dev[feats], y_dev), num_boost_round=300)
            for nm, g in (("dev (in-sample)", dev), ("HOLDOUT", hold)):
                p = m.predict(g[feats])
                side = np.where(p > 0, "L", "S")
                real = np.where(side == "L", g[f"L{target}"], g[f"S{target}"])
                r = pd.Series(real, index=g.index)
                dec = pd.qcut(np.abs(p), 10, labels=False, duplicates="drop")
                top = r[dec >= 9]
                print(f"  LGBM target={target:>3s} {nm:16s} all: {r.mean():+.3f} (day-t {day_t(r):+.2f}) | "
                      f"top-decile |pred|: {top.mean():+.3f} (day-t {day_t(top):+.2f}, n={len(top)})")
            imp = pd.Series(m.feature_importance("gain"), index=feats).sort_values(ascending=False)
            print(f"  importance ({target}):", (imp / imp.sum()).head(8).round(3).to_dict())


if __name__ == "__main__":
    main()
