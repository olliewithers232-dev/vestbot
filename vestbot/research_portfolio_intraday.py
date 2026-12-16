"""Workshop D (brain F52): account recycling of the F51 core portfolio with INTRADAY paths.
Each stream is marked to market every minute (trades in R x 1% risk; noise/TOM at 1x notional),
combined with the F51 equal-risk weights, then 30-day paths are block-bootstrapped by whole days
(keeps cross-stream correlation and the intraday shape). The static floor is checked every minute.
Run: python -m vestbot.research_portfolio_intraday
"""
import numpy as np
import pandas as pd
from numba import njit

from vestbot import backtest as B
from vestbot import duka, flowdata
from vestbot.research_pro import noise_area, sessions
from vestbot.strats import crypto as CR
from vestbot.strats import flowflip as FF

T0, T1 = pd.Timestamp("2025-01-15", tz="UTC"), pd.Timestamp("2026-12-01", tz="UTC")
GRID = pd.date_range(T0, T1, freq="1min", inclusive="left")
DEV_END = pd.Timestamp("2026-07-01", tz="UTC")


def trade_mtm(df, trades, risk_pct=0.01):
    """Minute equity curve (fraction of account) from trades with idx (entry bar), exit bar,
    entry, risk, side, final r."""
    c = df["c"].to_numpy()
    inc = np.zeros(len(df))
    for t in trades.itertuples():
        i0, i1 = int(t.i0), int(min(t.i1, len(c) - 1))
        path = t.side * (c[i0:i1 + 1] - t.entry) / t.risk * risk_pct
        if len(path):
            path[-1] = t.r * risk_pct
            inc[i0] += path[0]
            inc[i0 + 1:i1 + 1] += np.diff(path)
    return pd.Series(inc, index=df.index).reindex(GRID, fill_value=0.0)


def noise_mtm(df, start, n, tz, cost, **kw):
    days, S = sessions(df, start=start, n_min=n, tz=tz)
    pos = noise_area(days, S, **kw)
    c = S["c"]
    r = np.zeros_like(c)
    r[:, 1:] = c[:, 1:] / c[:, :-1] - 1
    held = np.zeros_like(pos)
    held[:, 1:] = pos[:, :-1]
    turn = np.abs(np.diff(np.concatenate([np.zeros((len(pos), 1)), pos], axis=1), axis=1))
    turn[:, -1] += np.abs(pos[:, -1])
    inc = held * r - cost * turn
    sh, sm = int(start[:2]), int(start[3:])
    ts = (pd.DatetimeIndex(days).tz_localize(tz).repeat(n) +
          pd.to_timedelta(np.tile(np.arange(n), len(days)) + sh * 60 + sm, unit="min")).tz_convert("UTC")
    s = pd.Series(inc.ravel(), index=ts)
    s = s[~s.index.duplicated()]
    return s.reindex(GRID, fill_value=0.0)


@njit(cache=True)
def recycle(paths, k, acct, floor, fee, claim_at, split):
    """paths: [sims, minutes] fraction-of-account increments. Returns net, buys, claims per sim."""
    S, N = paths.shape
    out = np.zeros((S, 3))
    for s in range(S):
        bal, net, buys, claims = 0.0, -fee, 1.0, 0.0
        for j in range(N):
            bal += k * paths[s, j] * acct
            if bal <= -floor:
                net -= fee; buys += 1; bal = 0.0
            elif bal >= claim_at and (j % 1440 == 1439):   # claim at the end of a day (payout request)
                net += split * bal; claims += 1; bal = 0.0
        out[s, 0], out[s, 1], out[s, 2] = net, buys, claims
    return out


def main():
    ck, ki = B.CLASS_COSTS["crypto"], B.CLASS_COSTS["index"]
    st = {}
    casc, wick = [], []
    for sym in ("BTCUSDT", "ETHUSDT"):
        df = flowdata.load(sym)
        df = df[~df.index.duplicated()].sort_index()
        o = df["o"].to_numpy()
        sig = CR.signals_shock(df[["o", "h", "l", "c", "v"]], tf=30, k=2.0, mode="cont", vol_mult=5.0)
        sig = sig[sig.side > 0].copy()
        tr = B.simulate(df, sig, target_r=1.5, max_bars=960, costs=ck)
        s2 = sig.assign(time=df.index[sig.idx.to_numpy()]).drop_duplicates("time").set_index("time")
        tr = tr.join(s2[["idx", "stop"]], on="time").dropna(subset=["idx"])
        tr["entry"] = o[tr.idx.astype(int)] * (1 + ck.half_spread + ck.entry_slip)
        tr["risk"] = (tr.entry - tr.stop).abs()
        tr["i0"], tr["i1"] = tr.idx.astype(int), tr.idx.astype(int) + tr.bars.astype(int)
        casc.append(trade_mtm(df, tr))
        ws = FF.signals_wick(df, move_k=8.0, limit_at="bottom", fill_from=1, sides="long")
        wt = FF.simulate_wick(df, ws, target_r=2.0)
        w2 = ws.assign(time=df.index[ws.idx.to_numpy()]).drop_duplicates("time").set_index("time")
        wt = wt.join(w2[["idx", "entry", "stop"]], on="time").dropna(subset=["idx"])
        wt["risk"] = (wt.entry - wt.stop).abs()
        wt["i0"], wt["i1"] = wt.idx.astype(int), wt.idx.astype(int) + wt.bars.astype(int)
        wick.append(trade_mtm(df, wt))
        if sym == "ETHUSDT":
            st["noiseE"] = noise_mtm(df, "00:00", 1440, "UTC", ck.half_spread + ck.entry_slip + ck.taker,
                                     check_every=60, first_check=60)
    st["cascade"], st["wick"] = casc[0] + casc[1], wick[0] + wick[1]
    nd = duka.load("USATECHIDXUSD")
    nd = nd[~nd.index.duplicated()].sort_index()
    st["noiseN"] = noise_mtm(nd, "09:30", 390, "America/New_York", ki.half_spread + ki.entry_slip + ki.taker)
    # TOM: hold NDX 1x from the last session's 15:59 close to the 3rd session's 15:59 close
    days, Sn = sessions(nd)
    m = pd.DatetimeIndex(days).to_period("M")
    rk = pd.Series(1, index=days).groupby(m).cumcount().to_numpy()
    rkr = pd.Series(1, index=days).groupby(m).cumcount(ascending=False).to_numpy()
    px = nd["c"].reindex(GRID).ffill()
    tom = np.zeros(len(GRID))
    for i in np.where(rkr == 0)[0]:
        if i + 3 < len(days) and rk[i + 3] == 2:
            a = pd.Timestamp(days[i]).tz_localize("America/New_York") + pd.Timedelta(hours=15, minutes=59)
            b = pd.Timestamp(days[i + 3]).tz_localize("America/New_York") + pd.Timedelta(hours=15, minutes=59)
            ia, ib = GRID.searchsorted(a.tz_convert("UTC")), GRID.searchsorted(b.tz_convert("UTC"))
            if ib >= len(GRID) or ia <= 0:
                continue
            path = px.iloc[ia:ib + 1].to_numpy() / px.iloc[ia] - 1
            path[-1] -= 2 * (ki.half_spread + ki.entry_slip + ki.taker)
            tom[ia + 1:ib + 1] += np.diff(path)
            tom[ia] += 0.0
    st["tom"] = pd.Series(np.nan_to_num(tom), index=GRID)
    M = pd.DataFrame(st).fillna(0.0)
    core = ["cascade", "wick", "noiseE", "noiseN", "tom"]
    daily = M.groupby(M.index.floor("D")).sum()
    w = 1 / daily[daily.index < DEV_END][core].std()
    w /= w.sum()
    P = (M[core] * w).sum(axis=1)
    dP = P.groupby(P.index.floor("D")).sum()
    eq = P.cumsum()
    print("weights:", w.round(3).to_dict())
    print(f"daily Sharpe dev {dP[dP.index < DEV_END].mean() / dP[dP.index < DEV_END].std() * np.sqrt(365):+.2f} "
          f"hold {dP[dP.index >= DEV_END].mean() / dP[dP.index >= DEV_END].std() * np.sqrt(365):+.2f}")
    mdd_min = (eq.cummax() - eq).max()
    eqd = dP.cumsum()
    print(f"max drawdown at unit scale: minute-level {mdd_min:.2%} vs daily-close {(eqd.cummax() - eqd).max():.2%}")
    # day blocks of minute paths
    days_all = P.index.floor("D")
    arr = P.to_numpy().reshape(-1, 1440)
    dlab = days_all[::1440]
    rng = np.random.default_rng(7)
    for label, mask in (("dev days", dlab < DEV_END), ("holdout days", dlab >= DEV_END)):
        pool = arr[np.asarray(mask)]
        n = len(pool)
        sims, blk = 3000, 5
        starts = rng.integers(0, n - blk, size=(sims, 6))
        paths = np.stack([np.concatenate([pool[s:s + blk] for s in row]).ravel()[:30 * 1440] for row in starts])
        print(f"\n== resampling {label} ({n} days)")
        for k in (1, 2, 4, 6, 8, 12):
            for floor in (200.0, 150.0):
                r = recycle(paths, float(k), 5000.0, floor, 200.0, 100.0, 0.95)
                print(f"  scale x{k:<3d} floor ${floor:.0f}: mean ${r[:, 0].mean():+6.0f}/mo median ${np.median(r[:, 0]):+6.0f} "
                      f"P(<0) {(r[:, 0] < 0).mean():.0%} accounts {r[:, 1].mean():.1f} claims {r[:, 2].mean():.1f}")


if __name__ == "__main__":
    main()
