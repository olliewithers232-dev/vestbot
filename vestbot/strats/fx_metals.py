"""fx_metals family: EURUSD, GBPUSD, USDJPY, GOLD, SILVER, WTI (Dukascopy BID 1m proxies).

Note: Vest lists JPY-USD (the inverse of USDJPY). A USDJPY long == a JPY-USD short; R results
carry over (to first order) with the side flipped.

Ideas (grids fixed before any result was seen; see brain/strategies/fx_metals.md):
  1. asia_mr       fade 5m closes beyond the Tokyo (00-06 UTC) range during late Asia / early
                   London, target = range mid, wide stop (Osler 2000: S/R levels bounce slightly
                   more often than random levels).
  2. london_bo     breakout of the 00:00 UTC -> London-open range in the first London hours,
                   daily-ATR stop, fixed-R target (momentum alternative to idea 1).
  3. round_num     FX big-figure (00) / half-figure (50) levels: fade the first touch
                   (Osler 2000/2003: take-profits cluster AT round numbers -> reversals) or follow
                   the first close through (Osler 2005: stop-losses cluster just beyond -> cascades).
  4. intraday_mom  intraday time-series momentum: return since the 17:00 NY roll up to a NY-morning
                   decision time predicts the rest of the NY session (Gao, Han, Li & Zhou 2018;
                   Elaut, Froemmel & Lampaert 2018 for FX; Wen et al. 2021 for crude oil).
  5. tod_drift     FX time-of-day: currencies depreciate during their home trading hours
                   (Ranaldo 2009; Breedon & Ranaldo 2013). EUR/GBP short in the European morning,
                   long (USD weak) in US-only hours; USDJPY long in Tokyo hours, short in US hours.

All trades are intraday and flat before Friday 16:00 NY. Entries avoid the 21:00-22:00 UTC rollover.
Run:  python -m vestbot.strats.fx_metals   -> data/results_fx_metals.csv
"""
from __future__ import annotations

import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"
LDN = "Europe/London"
FX = ["EURUSD", "GBPUSD", "USDJPY"]
CMD = ["GOLD", "SILVER", "WTI"]
FLOOR_BP = {**{m: 15.0 for m in FX}, **{m: 30.0 for m in CMD}}
# round-number step (big figure) per FX pair
BIG_FIG = {"EURUSD": 0.01, "GBPUSD": 0.01, "USDJPY": 1.0}
# Ranaldo home-session sign for the pair (side to hold during the base currency's home hours)
TOD = {"EURUSD": ("eu", -1, +1), "GBPUSD": ("eu", -1, +1), "USDJPY": ("tokyo", +1, -1)}


# ----------------------------------------------------------------------------- helpers
def _ts(df):
    return df.index.values


def _entry_idx(df, t):
    """1m row whose OPEN is at/after decision time t (t = close time of the decision bar)."""
    return np.searchsorted(_ts(df), np.asarray(t, dtype="datetime64[ns]"))


def _bars5(df):
    b = df[["o", "h", "l", "c"]].resample("5min", label="left", closed="left").agg(
        {"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
    b["t_close"] = b.index + pd.Timedelta("5min")
    return b


def _fri_cap(ts_utc: pd.Series) -> pd.Series:
    """Latest exit time allowed for a trade entered at ts: Friday 15:50 NY on Fridays, else +inf."""
    ny = ts_utc.dt.tz_convert(NY)
    cap = ny.dt.normalize() + pd.Timedelta(hours=15, minutes=50)
    cap = cap.dt.tz_convert("UTC")
    far = pd.Series(pd.Timestamp("2100-01-01", tz="UTC"), index=ts_utc.index)
    return cap.where(ny.dt.dayofweek == 4, far)


def _finish(df, rows: pd.DataFrame) -> pd.DataFrame:
    """rows: t (decision close time, UTC), side, stop, [tgt], exit_t (UTC). -> signal frame."""
    if len(rows) == 0:
        return pd.DataFrame(columns=["idx", "side", "stop", "max_bars"])
    rows = rows.copy()
    rows["t"] = pd.to_datetime(rows["t"], utc=True)
    rows["exit_t"] = pd.to_datetime(rows["exit_t"], utc=True)
    rows["exit_t"] = np.minimum(rows["exit_t"].values, _fri_cap(rows["t"]).values)
    rows["exit_t"] = pd.to_datetime(rows["exit_t"], utc=True)
    idx = _entry_idx(df, rows["t"].values)
    last = _entry_idx(df, rows["exit_t"].values) - 1
    rows["idx"] = idx
    rows["max_bars"] = last - idx
    # entry bar must exist, be close to the decision time (no gap) and leave room to trade
    ok = (idx < len(df)) & (rows["max_bars"].values >= 5)
    ok &= np.r_[(_ts(df)[np.minimum(idx, len(df) - 1)] - rows["t"].values) <= np.timedelta64(10, "m")]
    rows = rows[ok]
    cols = ["idx", "side", "stop", "max_bars"] + (["tgt"] if "tgt" in rows else [])
    return rows[cols].sort_values("idx").reset_index(drop=True).astype(
        {"idx": np.int64, "side": np.int64, "max_bars": np.int64})


def daily_atr_frac(df, n=14) -> pd.Series:
    """ATR of FX days (17:00 NY roll) as a fraction of price, known at the start of each day
    (uses the previous n completed days only). Indexed by FX-day date."""
    fxday = (df.index.tz_convert(NY) + pd.Timedelta(hours=7)).date
    g = df.groupby(fxday)
    rng = (g["h"].max() - g["l"].min()) / g["c"].last()
    rng = rng[g.size() > 600]  # drop holiday stubs
    return rng.rolling(n).mean().shift(1)


def _fxday(ts_utc):
    return (pd.DatetimeIndex(ts_utc).tz_convert(NY) + pd.Timedelta(hours=7)).date


def _at_local(dates, tz, hh, mm=0):
    """UTC timestamps of local wall-clock time hh:mm on each date (DST-aware)."""
    d = pd.to_datetime(pd.Series(dates).astype(str))
    return (d + pd.Timedelta(hours=hh, minutes=mm)).dt.tz_localize(tz).dt.tz_convert("UTC")


# ----------------------------------------------------------------------------- idea 1
def signals_asia_mr(df, ext=0.25, stop_w=1.0, win_end=8, floor_bp=15.0):
    """Tokyo range = 00:00-06:00 UTC. From 06:00 to win_end UTC fade the first 5m close beyond
    range +/- ext*width. Target = range mid; stop = max(stop_w*width, floor_bp) from the close.
    Time exit 12:00 UTC."""
    h = df.index.hour
    a = df[(h < 6)]
    g = a.groupby(a.index.normalize())
    rng = pd.DataFrame({"H": g["h"].max(), "L": g["l"].min(), "n": g.size()})
    rng = rng[(rng.n >= 300) & (rng.H > rng.L)]
    b = _bars5(df)
    b = b[(b.index.hour >= 6) & (b.t_close <= b.index.normalize() + pd.Timedelta(hours=win_end))]
    b = b.assign(day=b.index.normalize()).join(rng, on="day", how="inner")
    w = b.H - b.L
    sh = b.c > b.H + ext * w
    lo = b.c < b.L - ext * w
    b = b[sh | lo].copy()
    b["side"] = np.where(b.c > b.H, -1, 1)
    b = b.groupby("day").head(1)
    w = b.H - b.L
    dist = np.maximum(stop_w * w, b.c * floor_bp / 1e4)
    rows = pd.DataFrame({"t": b.t_close.values, "side": b.side.values,
                         "stop": (b.c - b.side * dist).values, "tgt": ((b.H + b.L) / 2).values,
                         "exit_t": (b.day + pd.Timedelta(hours=12)).values})
    return _finish(df, rows)


# ----------------------------------------------------------------------------- idea 2
def signals_london_bo(df, hours=1, stop_k=0.35, floor_bp=15.0):
    """Range = 00:00 UTC -> 08:00 London. In [London open, +hours) follow the first 5m close
    beyond the range. Stop = max(stop_k * daily ATR, floor_bp). Exit 16:30 London (or target)."""
    atr = daily_atr_frac(df)
    days = pd.Series(df.index.normalize().unique())
    days = days[days.dt.dayofweek < 5]
    lo_open = _at_local(days.dt.date, LDN, 8)
    lo_close = _at_local(days.dt.date, LDN, 16, 30)
    ts = _ts(df)
    b = _bars5(df)
    bt = b.t_close.values
    hi, lw, cl = df["h"].to_numpy(), df["l"].to_numpy(), b["c"].to_numpy()
    out = []
    for d, t0, t1 in zip(days, lo_open, lo_close):
        i0 = np.searchsorted(ts, d.to_datetime64()); i1 = np.searchsorted(ts, t0.to_datetime64())
        if i1 - i0 < 300:
            continue
        H, L = hi[i0:i1].max(), lw[i0:i1].min()
        fd = _fxday([t0])[0]
        a = atr.get(fd, np.nan)
        if not np.isfinite(a):
            continue
        j0 = np.searchsorted(bt, t0.to_datetime64() + np.timedelta64(5, "m"))
        j1 = np.searchsorted(bt, (t0 + pd.Timedelta(hours=hours)).to_datetime64(), side="right")
        for j in range(j0, j1):
            if cl[j] > H or cl[j] < L:
                s = 1 if cl[j] > H else -1
                dist = cl[j] * max(stop_k * a, floor_bp / 1e4)
                out.append((bt[j], s, cl[j] - s * dist, t1))
                break
    rows = pd.DataFrame(out, columns=["t", "side", "stop", "exit_t"])
    return _finish(df, rows)


# ----------------------------------------------------------------------------- idea 3
def signals_round_num(df, step=0.01, halves=False, mode="fade", stop_bp=15.0, fresh=240):
    """Levels = multiples of step (and step/2 if halves). Event = first 1m bar touching a level
    not touched in the previous `fresh` minutes, approached from the prior close's side.
    fade: enter against the approach, stop = level +/- stop_bp beyond the level.
    break: event = first 1m CLOSE beyond a fresh level; enter with it, stop = close -/+ stop_bp.
    Window 00:00-20:00 UTC, Mon-Fri; time exit after 240 min, by 20:50 UTC (pre-rollover) and
    the Friday cutoff."""
    st = step / 2 if halves else step
    h, l, c = df["h"].to_numpy(), df["l"].to_numpy(), df["c"].to_numpy()
    pc = np.r_[np.nan, c[:-1]]
    hmax = pd.Series(h).shift(1).rolling(fresh, min_periods=fresh // 2).max().to_numpy()
    lmin = pd.Series(l).shift(1).rolling(fresh, min_periods=fresh // 2).min().to_numpy()
    eps = st * 1e-6
    if mode == "fade":
        up_lvl = np.ceil((pc + eps) / st) * st   # first level above prior close
        dn_lvl = np.floor((pc - eps) / st) * st
        up = (h >= up_lvl) & (hmax < up_lvl)
        dn = (l <= dn_lvl) & (lmin > dn_lvl)
        side = np.where(up, -1, np.where(dn, 1, 0))
        lvl = np.where(up, up_lvl, dn_lvl)
        stop = lvl - side * lvl * stop_bp / 1e4
    else:
        up_lvl = np.floor((c - eps) / st) * st   # highest level below the close
        dn_lvl = np.ceil((c + eps) / st) * st
        up = (pc < up_lvl) & (c > up_lvl) & (hmax < up_lvl)
        dn = (pc > dn_lvl) & (c < dn_lvl) & (lmin > dn_lvl)
        side = np.where(up, 1, np.where(dn, -1, 0))
        stop = c - side * c * stop_bp / 1e4
    both = up & dn
    m = (side != 0) & ~both
    t = df.index[m] + pd.Timedelta("1min")  # decision at the close of the event bar
    hr = t.hour
    keep = (hr < 20) & (t.dayofweek < 5)
    rows = pd.DataFrame({"t": t[keep], "side": side[m][keep], "stop": stop[m][keep]})
    rows["exit_t"] = np.minimum(rows["t"] + pd.Timedelta(minutes=240),
                                rows["t"].dt.normalize() + pd.Timedelta(hours=20, minutes=50))
    return _finish(df, rows)


# ----------------------------------------------------------------------------- idea 4
def signals_intraday_mom(df, dec="09:30", exit_="16:00", stop_k=0.3, min_k=0.0, floor_bp=15.0):
    """Predictor = return from the 17:00 NY roll to the decision time (NY). Trade its sign from the
    decision time to exit_ (NY), only if |ret| >= min_k * daily ATR. Stop = max(stop_k*ATR, floor)."""
    atr = daily_atr_frac(df)
    days = pd.Series(df.index.tz_convert(NY).normalize().unique()).dt.tz_localize(None)
    days = days[days.dt.dayofweek < 5]
    dh, dm = map(int, dec.split(":")); eh, em = map(int, exit_.split(":"))
    t_dec = _at_local(days.dt.date, NY, dh, dm)
    t_ex = _at_local(days.dt.date, NY, eh, em)
    t_roll = _at_local((days - pd.Timedelta(days=1)).dt.date, NY, 17)
    ts = _ts(df); o = df["o"].to_numpy(); c = df["c"].to_numpy()
    out = []
    for td, tx, tr in zip(t_dec, t_ex, t_roll):
        i_r = np.searchsorted(ts, tr.to_datetime64())
        i_d = np.searchsorted(ts, td.to_datetime64())  # bar whose open is the decision time
        if i_d >= len(ts) or i_d - i_r < 300 or ts[i_d] - td.to_datetime64() > np.timedelta64(5, "m"):
            continue
        p0, p1 = o[i_r], c[i_d - 1]
        a = atr.get(_fxday([td])[0], np.nan)
        if not np.isfinite(a):
            continue
        r = p1 / p0 - 1
        if r == 0 or abs(r) < min_k * a:
            continue
        s = 1 if r > 0 else -1
        dist = p1 * max(stop_k * a, floor_bp / 1e4)
        out.append((td, s, p1 - s * dist, tx))
    return _finish(df, pd.DataFrame(out, columns=["t", "side", "stop", "exit_t"]))


# ----------------------------------------------------------------------------- idea 5
def signals_tod_drift(df, session="home", stop_bp=25.0, delay_h=0, pair="EURUSD"):
    """Ranaldo (2009) / Breedon & Ranaldo (2013): a currency depreciates during its home hours.
    session home: EUR/GBP pairs short 08:00-13:00 London; USDJPY long 09:00-15:00 Tokyo
                  (00:00-06:00 UTC).  session us: 12:00-16:00 NY (US-only hours), EUR/GBP long,
                  USDJPY short.  delay_h shifts the entry later (same exit). Stop = stop_bp."""
    home, s_home, s_us = TOD[pair]
    days = pd.Series(df.index.normalize().unique()).dt.tz_localize(None)
    days = days[days.dt.dayofweek < 5]
    if session == "home":
        side = s_home
        if home == "eu":
            t0, t1 = _at_local(days.dt.date, LDN, 8 + delay_h), _at_local(days.dt.date, LDN, 13)
        else:
            t0 = _at_local(days.dt.date, "UTC", 0 + delay_h); t1 = _at_local(days.dt.date, "UTC", 6)
    else:
        side = s_us
        t0, t1 = _at_local(days.dt.date, NY, 12 + delay_h), _at_local(days.dt.date, NY, 16)
    ts = _ts(df); o = df["o"].to_numpy()
    i = np.searchsorted(ts, t0.values.astype("datetime64[ns]"))
    ok = i < len(ts)
    i, t0, t1 = i[ok], t0[ok], t1[ok]
    near = (ts[i] - t0.values.astype("datetime64[ns]")) <= np.timedelta64(5, "m")
    i, t0, t1 = i[near], t0[near].values, t1[near].values
    ref = o[i]
    rows = pd.DataFrame({"t": t0, "side": side, "stop": ref - side * ref * stop_bp / 1e4, "exit_t": t1})
    return _finish(df, rows)


# ----------------------------------------------------------------------------- grids (fixed a priori)
GRIDS = {
    "asia_mr": dict(markets=FX + CMD, target_r=10.0,  # tgt column overrides target_r
                    grid=dict(ext=[0.0, 0.25, 0.5], stop_w=[0.5, 1.0, 1.5], win_end=[8, 10])),
    "london_bo": dict(markets=FX + CMD, grid=dict(hours=[1, 3], stop_k=[0.2, 0.35, 0.5],
                                                 target_r=[1.0, 2.0, 3.0])),
    "round_num": dict(markets=FX, grid=dict(halves=[False, True], mode=["fade", "break"],
                                            stop_bp=[15.0, 25.0], target_r=[1.0, 2.0])),
    "intraday_mom": dict(markets=FX + CMD, target_r=10.0,
                         grid=dict(dec=["09:30", "10:30"], exit_=["13:30", "16:00"],
                                   stop_k=[0.3, 0.5], min_k=[0.0, 0.3])),
    "tod_drift": dict(markets=FX, target_r=10.0,
                      grid=dict(session=["home", "us"], stop_bp=[15.0, 25.0, 40.0], delay_h=[0, 1])),
}
FUNCS = {"asia_mr": signals_asia_mr, "london_bo": signals_london_bo, "round_num": signals_round_num,
         "intraday_mom": signals_intraday_mom, "tod_drift": signals_tod_drift}

FINALISTS: list = []  # filled in after the run (see brain/strategies/fx_metals.md)


def _market_kw(idea, market):
    kw = {}
    if idea in ("asia_mr", "london_bo", "intraday_mom"):
        kw["floor_bp"] = FLOOR_BP[market]
    if idea == "round_num":
        kw["step"] = BIG_FIG[market]
    if idea == "tod_drift":
        kw["pair"] = market
    return kw


def configs(idea):
    g = GRIDS[idea]["grid"]
    keys = list(g)
    for vals in itertools.product(*[g[k] for k in keys]):
        yield dict(zip(keys, vals))


def neighbours(idea, p):
    g = GRIDS[idea]["grid"]
    for k, vals in g.items():
        if len(vals) < 2:
            continue
        j = vals.index(p[k])
        for jj in (j - 1, j + 1):
            if 0 <= jj < len(vals):
                q = dict(p); q[k] = vals[jj]
                yield q


def run(ideas=None, markets=None, out=None):
    from vestbot import research_common as RC
    rows = []
    for idea in ideas or list(GRIDS):
        spec = GRIDS[idea]
        for m in spec["markets"]:
            if markets and m not in markets:
                continue
            try:
                df = RC.get(m)
            except FileNotFoundError:
                print("missing data", m, flush=True)
                continue
            df = df[["o", "h", "l", "c", "v"]]
            for p in configs(idea):
                sp = {k: v for k, v in p.items() if k != "target_r"}
                tr = p.get("target_r", spec.get("target_r", 2.0))
                sig = FUNCS[idea](df, **sp, **_market_kw(idea, m))
                res = RC.evaluate(m, sig, target_r=tr, max_bars=600)
                res.update(idea=idea, params=json.dumps(p, sort_keys=True), target_r=tr)
                rows.append(res)
                print(idea, m, p, res["n"], res["avgR_IS"], res["avgR_OOS"], res["edge_vs_random"],
                      flush=True)
    R = pd.DataFrame(rows)
    if len(R) == 0:
        return R
    R["pass_single"] = [RC.passes(r, min_n=60 if r["n"] < 100 else 100) for r in R.to_dict("records")]
    R["flag_low_n"] = R["n"] < 100
    # neighbourhood stability: share of one-step neighbours (same idea, market) with net avgR > 0
    look = {(r.idea, r.market, r.params): r.avgR for r in R.itertuples()}
    fr = []
    for r in R.itertuples():
        p = json.loads(r.params)
        nb = [look.get((r.idea, r.market, json.dumps(q, sort_keys=True))) for q in neighbours(r.idea, p)]
        nb = [x for x in nb if x is not None and np.isfinite(x)]
        fr.append(round(np.mean([x > 0 for x in nb]), 2) if nb else np.nan)
    R["nbr_pos_frac"] = fr
    R["PASS"] = R["pass_single"] & (R["nbr_pos_frac"] >= 0.7)
    if out:
        R.to_csv(out, index=False)
    return R


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[2]
    ideas = sys.argv[1].split(",") if len(sys.argv) > 1 and sys.argv[1] != "all" else None
    mk = sys.argv[2].split(",") if len(sys.argv) > 2 else None
    out = sys.argv[3] if len(sys.argv) > 3 else str(root / "data" / "results_fx_metals.csv")
    R = run(ideas, mk, out)
    pd.set_option("display.width", 250)
    print(R[["idea", "market", "params", "n", "avgR_IS", "avgR_OOS", "stress2x_avgR",
             "gross_avgR", "random_avgR", "edge_vs_random", "nbr_pos_frac", "PASS"]].to_string())
