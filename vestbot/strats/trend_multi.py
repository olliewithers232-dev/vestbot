"""trend_multi: time-series momentum / trend following across many Vest markets.

Ideas (grids fixed BEFORE looking at results; see brain/strategies/trend_multi.md):
  A. donchian  - close beyond the prior N-bar high/low on 1h/4h bars; ATR stop;
                 exit on the opposite N/2-bar channel (trail) or a 3R target; max hold 10 days.
  B. ema_cross - fast/slow EMA cross on 1h/4h bars; ATR stop; exit on the opposite cross;
                 max hold 20 days; non-crypto re-enters on the first bar of the week if the
                 trend state persisted over the weekend lock.
  C. volbreak  - range-expansion bar (true range > m x prior ATR, close in the outer 25% of the
                 bar, in the bar's direction); ATR stop; fixed R target; max hold 5 days.

All decisions are taken on the CLOSE of a higher-timeframe bar built only from 1m bars inside
it; entry is the OPEN of the next 1m bar (idx). Exits that are not stop/target are encoded as a
per-signal max_bars so the shared simulator exits at the close of the 1m bar that closes the
exit-decision bar. Non-crypto markets: no entries in the 4h before Friday 16:00 New York and
every position is closed by Friday 15:59 New York (weekend lock).

Run `python -m vestbot.strats.trend_multi` to regenerate data/results_trend_multi.csv.
"""
from __future__ import annotations

import itertools
from pathlib import Path

import numpy as np
import pandas as pd

from vestbot import research_common as RC

NY = "America/New_York"
ALL_MARKETS = ["SPX", "NDX", "DJ30", "RUS2000", "GOLD", "SILVER", "WTI",
               "EURUSD", "GBPUSD", "USDJPY", "BTC", "ETH", "SOL"]
CRYPTO = {"BTC", "ETH", "SOL"}
NO_TGT = 1000.0  # "no target" (exits by trail / time / stop only)

# ---------------------------------------------------------------- helpers

_bars_cache: dict = {}


def _bars(df1m: pd.DataFrame, tf: str) -> pd.DataFrame:
    key = (id(df1m), len(df1m), tf)
    if key not in _bars_cache:
        b = df1m.resample(tf, label="left", closed="left").agg(
            {"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
        b["end"] = b.index + pd.Timedelta(tf)
        # true range / Wilder ATR(20)
        pc = b["c"].shift(1)
        tr = np.maximum(b["h"] - b["l"], np.maximum((b["h"] - pc).abs(), (b["l"] - pc).abs()))
        b["tr"] = tr
        b["atr"] = tr.ewm(alpha=1 / 20, adjust=False, min_periods=20).mean()
        _bars_cache[key] = b
    return _bars_cache[key]


def _is_crypto(df1m: pd.DataFrame) -> bool:
    # crypto trades 24/7: weekend bars exist
    return bool((df1m.index[-20000:].dayofweek >= 5).mean() > 0.2)


def _week_cutoff(t: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Friday 16:00 New York of the trading week containing t (UTC)."""
    ny = t.tz_convert(NY)
    # days until Friday (Sat/Sun belong to the next week: Sunday evening open)
    dow = ny.dayofweek.to_numpy()
    add = np.where(dow <= 4, 4 - dow, 4 - dow + 7)
    fri = (ny.normalize() + pd.to_timedelta(add, unit="D"))
    # re-localize to handle DST correctly
    fri = pd.DatetimeIndex([pd.Timestamp(x.date()).tz_localize(NY) + pd.Timedelta(hours=16)
                            for x in fri]) if len(fri) else fri
    return fri.tz_convert("UTC")


def _next_true(mask: np.ndarray) -> np.ndarray:
    """nxt[k] = smallest j > k with mask[j] True, else len(mask)."""
    n = len(mask)
    nxt = np.full(n, n, np.int64)
    cur = n
    for k in range(n - 1, -1, -1):
        nxt[k] = cur
        if mask[k]:
            cur = k
    return nxt


def _build(df1m: pd.DataFrame, b: pd.DataFrame, ent: np.ndarray, side: np.ndarray,
           stop: np.ndarray, exit_k: np.ndarray | None, max_hold: pd.Timedelta,
           crypto: bool) -> pd.DataFrame:
    """ent: bar positions of decisions; exit_k: bar position whose close triggers the exit
    (or None). Returns the signal frame for the shared simulator."""
    if len(ent) == 0:
        return pd.DataFrame(columns=["idx", "side", "stop", "max_bars"])
    ts = df1m.index
    dec = b["end"].to_numpy()[ent]
    dec = pd.DatetimeIndex(dec)
    idx = ts.searchsorted(dec, "left")
    exit_t = dec + max_hold
    if exit_k is not None:
        ek = np.minimum(exit_k, len(b) - 1)
        et = pd.DatetimeIndex(b["end"].to_numpy()[ek])
        has = exit_k < len(b)
        exit_t = pd.DatetimeIndex(np.where(has & (et < exit_t), et, exit_t))
    keep = np.ones(len(ent), bool)
    if not crypto:
        cut = _week_cutoff(dec - pd.Timedelta(minutes=1)) - pd.Timedelta(minutes=1)
        keep &= (cut - dec) >= pd.Timedelta(hours=4)
        exit_t = pd.DatetimeIndex(np.where(cut < exit_t, cut, exit_t))
    ex_idx = ts.searchsorted(exit_t, "left") - 1
    mb = ex_idx - idx
    keep &= (mb >= 0) & (idx < len(ts))
    sig = pd.DataFrame({"idx": idx[keep].astype(np.int64), "side": side[keep].astype(np.int64),
                        "stop": stop[keep], "max_bars": mb[keep].astype(np.int64)})
    return sig.dropna().reset_index(drop=True)


# ---------------------------------------------------------------- ideas

def signals_donchian(df1m: pd.DataFrame, tf: str = "4h", n: int = 20, stop_atr: float = 2.0,
                     exit: str = "trail", max_hold_days: float = 10) -> pd.DataFrame:
    b = _bars(df1m, tf)
    hi = b["h"].rolling(n).max().shift(1).to_numpy()
    lo = b["l"].rolling(n).min().shift(1).to_numpy()
    c = b["c"].to_numpy(); atr = b["atr"].to_numpy()
    up = c > hi; dn = c < lo
    up_new = up & ~np.r_[False, up[:-1]]
    dn_new = dn & ~np.r_[False, dn[:-1]]
    ok = ~np.isnan(atr)
    ent = np.where((up_new | dn_new) & ok)[0]
    side = np.where(up_new[ent], 1, -1)
    stop = c[ent] - side * stop_atr * atr[ent]
    exit_k = None
    if exit == "trail":
        m = max(n // 2, 2)
        hi2 = b["h"].rolling(m).max().shift(1).to_numpy()
        lo2 = b["l"].rolling(m).min().shift(1).to_numpy()
        nx_long = _next_true(c < lo2)
        nx_short = _next_true(c > hi2)
        exit_k = np.where(side == 1, nx_long[ent], nx_short[ent])
    return _build(df1m, b, ent, side, stop, exit_k, pd.Timedelta(days=max_hold_days),
                  _is_crypto(df1m))


def signals_ema_cross(df1m: pd.DataFrame, tf: str = "4h", fast: int = 20, slow: int = 80,
                      stop_atr: float = 3.0, max_hold_days: float = 20) -> pd.DataFrame:
    b = _bars(df1m, tf)
    c = b["c"].to_numpy(); atr = b["atr"].to_numpy()
    ef = b["c"].ewm(span=fast, adjust=False, min_periods=slow).mean().to_numpy()
    es = b["c"].ewm(span=slow, adjust=False, min_periods=slow).mean().to_numpy()
    state = np.sign(ef - es)
    state[np.isnan(state)] = 0
    prev = np.r_[0, state[:-1]]
    cross = (state != prev) & (state != 0) & (prev != 0)
    crypto = _is_crypto(df1m)
    entry = cross.copy()
    if not crypto:
        # first bar of a new week (gap > 24h): re-enter if the trend state persisted
        gap = b.index.to_series().diff().dt.total_seconds().to_numpy() > 86400
        entry |= gap & (state != 0) & (state == prev)
    ok = ~np.isnan(atr)
    ent = np.where(entry & ok)[0]
    side = state[ent].astype(int)
    stop = c[ent] - side * stop_atr * atr[ent]
    nx_long = _next_true(state < 0)
    nx_short = _next_true(state > 0)
    exit_k = np.where(side == 1, nx_long[ent], nx_short[ent])
    return _build(df1m, b, ent, side, stop, exit_k, pd.Timedelta(days=max_hold_days), crypto)


def signals_volbreak(df1m: pd.DataFrame, tf: str = "4h", m: float = 1.5, stop_atr: float = 1.5,
                     max_hold_days: float = 5) -> pd.DataFrame:
    b = _bars(df1m, tf)
    o = b["o"].to_numpy(); h = b["h"].to_numpy(); l = b["l"].to_numpy(); c = b["c"].to_numpy()
    tr = b["tr"].to_numpy()
    atr_prev = b["atr"].shift(1).to_numpy()
    rng = np.maximum(h - l, 1e-12)
    pos = (c - l) / rng
    big = tr > m * atr_prev
    up = big & (c > o) & (pos >= 0.75)
    dn = big & (c < o) & (pos <= 0.25)
    atr = b["atr"].to_numpy()
    ent = np.where((up | dn) & ~np.isnan(atr_prev))[0]
    side = np.where(up[ent], 1, -1)
    stop = c[ent] - side * stop_atr * atr[ent]
    return _build(df1m, b, ent, side, stop, None, pd.Timedelta(days=max_hold_days),
                  _is_crypto(df1m))


# ---------------------------------------------------------------- pre-registered grids

def grid():
    """(idea, params, target_r). Fixed before any result was seen."""
    out = []
    for tf, n, k, ex in itertools.product(["1h", "4h"], [20, 55], [2.0, 3.0], ["trail", "tgt3"]):
        out.append(("donchian", dict(tf=tf, n=n, stop_atr=k, exit=ex),
                    3.0 if ex == "tgt3" else NO_TGT))
    for tf, (f, s), k in itertools.product(["1h", "4h"], [(20, 80), (50, 200)], [2.0, 3.0, 4.0]):
        out.append(("ema_cross", dict(tf=tf, fast=f, slow=s, stop_atr=k), NO_TGT))
    for tf, m, k, t in itertools.product(["1h", "4h"], [1.5, 2.0], [1.5, 2.5], [2.0, 4.0]):
        out.append(("volbreak", dict(tf=tf, m=m, stop_atr=k), t))
    return out


SIGFN = {"donchian": signals_donchian, "ema_cross": signals_ema_cross,
         "volbreak": signals_volbreak}


def available_markets() -> list[str]:
    out = []
    for mk in ALL_MARKETS:
        try:
            RC.get(mk)
            out.append(mk)
        except Exception:
            pass
    return out


def cfg_id(idea, params, target_r):
    p = ",".join(f"{k}={v}" for k, v in params.items())
    return f"{idea}|{p}|T={'none' if target_r >= NO_TGT else target_r}"


# ---------------------------------------------------------------- portfolio

def mtm_drawdown(tr: pd.DataFrame) -> float:
    """Max drawdown in R of the combined portfolio INCLUDING open PnL, on an hourly grid using
    the adverse extreme of each hour (conservative: every open position at its worst in the
    same hour). tr needs columns market, time, side, r, bars, risk_bp."""
    if len(tr) == 0:
        return 0.0
    t0 = pd.Timestamp("2024-12-31", tz="UTC")
    H = int((RC.DEV_END - t0) / pd.Timedelta("1h")) + 2
    open_v = np.zeros(H)
    real = np.zeros(H + 1)
    for mk, t in tr.groupby("market"):
        df = RC.get(mk)
        o = df["o"].to_numpy(); h = df["h"].to_numpy(); l = df["l"].to_numpy()
        hp = ((df.index - t0) // pd.Timedelta("1h")).to_numpy()
        i0 = df.index.searchsorted(pd.DatetimeIndex(t["time"]))
        for (i, side, r, bars, rbp) in zip(i0, t["side"], t["r"], t["bars"], t["risk_bp"]):
            j = i + int(bars)
            entry = o[i]
            risk = entry * rbp / 1e4
            adv = ((l[i:j + 1] - entry) if side == 1 else (entry - h[i:j + 1])) / risk
            hh = hp[i:j + 1]
            # worst value per hour while open (exit hour: realized r takes over afterwards)
            u, first = np.unique(hh, return_index=True)
            mins = np.minimum.reduceat(adv, first)
            open_v[u[:-1]] += mins[:-1]
            open_v[u[-1]] += min(mins[-1], r)
            real[u[-1] + 1] += r
    eq = open_v + np.cumsum(real)[:H]
    peak = np.maximum.accumulate(np.r_[0.0, eq])[1:]
    return float(np.max(peak - eq))


def portfolio_stats(tr: pd.DataFrame, tr2: pd.DataFrame, rows: list[dict], with_mtm=True) -> dict:
    tr = tr.sort_values("exit_time")
    r = tr["r"].to_numpy()
    eq = np.cumsum(r)
    dd = float(np.max(np.maximum.accumulate(np.r_[0, eq])[1:] - eq)) if len(r) else 0.0
    streak = best = 0
    for x in r:
        streak = streak + 1 if x < 0 else 0
        best = max(best, streak)
    days = (RC.DEV_END - pd.Timestamp("2025-01-01", tz="UTC")).days
    n = len(r)
    nr = sum(x["n"] for x in rows if x["n"])
    rnd = (sum(x["random_avgR"] * x["n"] for x in rows if x["n"] and not np.isnan(x["random_avgR"]))
           / nr) if nr else np.nan
    isr = tr[tr.time < RC.IS_END]["r"]; oos = tr[tr.time >= RC.IS_END]["r"]
    mdd = mtm_drawdown(tr) if with_mtm and n else np.nan
    out = {"market": "PORTFOLIO", "n": n, "n_IS": len(isr), "n_OOS": len(oos),
           "avgR": round(r.mean(), 3) if n else np.nan,
           "avgR_IS": round(isr.mean(), 3) if len(isr) else np.nan,
           "avgR_OOS": round(oos.mean(), 3) if len(oos) else np.nan,
           "stress2x_avgR": round(tr2["r"].mean(), 3) if len(tr2) else np.nan,
           "random_avgR": round(rnd, 3), "win%": round(100 * (r > 0).mean(), 1) if n else np.nan,
           "maxDD_R": round(dd, 1), "maxDD_R_mtm": round(mdd, 1), "lose_streak": best,
           "trades_per_day": round(n / days, 2), "totR": round(r.sum(), 1)}
    out["edge_vs_random"] = round(out["avgR"] - rnd, 3) if n else np.nan
    ddref = max(dd, mdd if not np.isnan(mdd) else 0)
    out["risk_pct_for_2pct_dd"] = round(2.0 / ddref, 3) if ddref > 0 else np.nan
    out["gross_avgR"] = round(np.nansum([x["gross_avgR"] * x["n"] for x in rows if x["n"]]) / nr, 3) if nr else np.nan
    return out


def run(out_csv="data/results_trend_multi.csv"):
    markets = available_markets()
    print("markets:", markets, flush=True)
    rows = []
    for idea, params, target_r in grid():
        cid = cfg_id(idea, params, target_r)
        prow, trs, trs2 = [], [], []
        for mk in markets:
            df = RC.get(mk)
            sig = SIGFN[idea](df, **params)
            if len(sig) == 0:
                continue
            res = RC.evaluate(mk, sig, target_r=target_r, max_bars=10**7)
            res.update(config=cid, idea=idea, target_r=target_r, **{f"p_{k}": v for k, v in params.items()})
            days = (df.index[-1] - df.index[0]).days
            res["trades_per_day"] = round(res["n"] / days, 2)
            res["pass"] = RC.passes(res, min_n=60 if res["trades_per_day"] <= 1 else 100)
            rows.append(res); prow.append(res)
            t = RC.trades(mk, sig, target_r=target_r, max_bars=10**7)
            t["exit_time"] = df.index[np.minimum(df.index.searchsorted(t["time"]) + t["bars"].to_numpy(), len(df) - 1)]
            trs.append(t)
            trs2.append(RC.trades(mk, sig, target_r=target_r, max_bars=10**7, k_cost=2.0))
        tr = pd.concat(trs, ignore_index=True); tr2 = pd.concat(trs2, ignore_index=True)
        ps = portfolio_stats(tr, tr2, prow)
        ps.update(config=cid, idea=idea, target_r=target_r, **{f"p_{k}": v for k, v in params.items()})
        ps["pass"] = bool(ps["n"] >= 100 and ps["avgR_IS"] > 0 and ps["avgR_OOS"] > 0
                          and ps["stress2x_avgR"] > 0 and ps["edge_vs_random"] > 0.1)
        rows.append(ps)
        print(f"{cid:60s} n={ps['n']:4d} IS={ps['avgR_IS']:+.3f} OOS={ps['avgR_OOS']:+.3f} "
              f"2x={ps['stress2x_avgR']:+.3f} rnd={ps['random_avgR']:+.3f} dd={ps['maxDD_R']} "
              f"mtm={ps['maxDD_R_mtm']} risk%={ps['risk_pct_for_2pct_dd']} pass={ps['pass']}",
              flush=True)
    res = pd.DataFrame(rows)
    # neighbourhood stability: configs of the same idea that differ in exactly one parameter
    res = _neighbours(res)
    root = Path(__file__).resolve().parents[2]
    res.to_csv(root / out_csv, index=False)
    return res


NBR_KEYS = {"donchian": ["p_tf", "p_n", "p_stop_atr", "p_exit"],          # exit fixes target_r
            "ema_cross": ["p_tf", "pair", "p_stop_atr"],                  # (fast, slow) = one axis
            "volbreak": ["p_tf", "p_m", "p_stop_atr", "target_r"]}


def _neighbours(res: pd.DataFrame) -> pd.DataFrame:
    """nbr_pos_frac = share of configs (same idea, same market/portfolio) that differ in exactly
    one grid axis and have avgR > 0."""
    res = res.copy()
    res["pair"] = res["p_fast"].astype(str) + "/" + res["p_slow"].astype(str)
    res["nbr_pos_frac"] = np.nan
    for (idea, mk), g in res.groupby(["idea", "market"]):
        vals = g[NBR_KEYS[idea]].astype(str).to_numpy()
        for a, ia in enumerate(g.index):
            nb = g[(vals != vals[a]).sum(1) == 1]
            if len(nb):
                res.loc[ia, "nbr_pos_frac"] = round(float((nb["avgR"] > 0).mean()), 2)
    return res.drop(columns="pair")


FINALISTS: list[dict] = []  # filled in after the run (see brain/strategies/trend_multi.md)

if __name__ == "__main__":
    run()
