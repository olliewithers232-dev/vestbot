"""Candidates from the market behaviour map (brain/market_study.md). Dev data only (<= 2026-06-30).

Hypotheses and grids were FIXED before any of them was scored (276 configs in total; report all):
  H1 spike_dip   : after a clock-aligned 15m DOWN move >= k x typical (same-UTC-hour trailing
                   median |r15|, 20 days), go LONG (liquidity-provision reversal; the map shows
                   down-spikes are followed by relative bounces in indices, gold, EURUSD, BTC/SOL).
                   k {3,4} x stop {1.0,1.5} x typical 60m range x hold {60,240} min; 3R target.
  H2 spike_up    : same trigger on UP moves, go LONG (continuation; generalises the crypto
                   up-cascade to all markets). Same 8 configs.
  H3 c4h_mom     : crypto 4h momentum (ac240 > 0 on ETH/SOL): at each 00/04/08.. UTC boundary,
                   if |r240| >= k x trailing median |r240|, trade its direction for 4h.
                   k {0,1,2} x side {both,long} x stop {1.0,1.5} x median 4h range; 3R target.
  H4 last30_rev  : index perps, 15:30 NY: fade the 09:30-15:30 move if |move| >= k x median
                   |move| (20 sessions); exit 16:00. k {0,1} x stop {0.5,1.0} x median |move|.
  H5 first30_mom : index perps, 10:00 NY: follow the 09:30-10:00 move if |move| >= k x median;
                   exit 15:55. k {0,1} x stop {0.5,1.0} x median |RTH day move|.
Non-crypto signals are skipped from Friday 11:30 NY to Sunday (flat before the weekend lock).
Every stop is at least MIN_STOP_BP[class] from the entry so costs stay <= ~0.1R.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from .. import research_common as RC

NY = "America/New_York"
MIN_STOP_BP = {"crypto": 40.0, "index": 15.0, "commodity": 20.0, "fx": 10.0}
CRYPTO = ("BTC", "ETH", "SOL")
INDICES = ("SPX", "NDX", "DJ30", "RUS2000")


def _bins(df, H):
    b = df[["o", "h", "l", "c"]].resample(f"{H}min", label="left", closed="left").agg(
        {"o": "first", "h": "max", "l": "min", "c": "last"})
    b["n"] = df["c"].resample(f"{H}min", label="left", closed="left").count()
    b = b[b["n"] >= int(0.8 * H)].copy()
    adj = b.index.to_series().diff() == pd.Timedelta(minutes=H)
    b["r"] = np.where(adj, 1e4 * np.log(b["c"] / b["c"].shift(1)), np.nan)
    b["rng"] = 1e4 * (b["h"] - b["l"]) / b["c"]
    return b


def _typ_hour(b, H, days=20, min_days=5):
    per = max(1, 60 // H)
    return b["r"].abs().groupby(b.index.hour).transform(
        lambda s: s.shift(1).rolling(days * per, min_periods=min_days * per).median())


def _weekend_ok(ts: pd.DatetimeIndex, market: str) -> np.ndarray:
    if market in CRYPTO:
        return np.ones(len(ts), bool)
    t = ts.tz_convert(NY)
    wd, m = t.dayofweek, t.hour * 60 + t.minute
    return ~((wd == 4) & (m >= 690)) & (wd < 5) | ((wd == 6) & (m >= 1080))


def _sig(df, market, t_dec, side, stop_bp, hold):
    """Build the signal frame: entry at the first 1m bar at/after the decision time."""
    cls = RC.MARKETS[market][1]
    idx = df.index.searchsorted(t_dec, side="left")
    ok = idx < len(df)
    idx, side, stop_bp = idx[ok], np.asarray(side)[ok], np.asarray(stop_bp, float)[ok]
    hold = np.broadcast_to(np.asarray(hold), ok.shape)[ok] if np.ndim(hold) else np.full(ok.sum(), hold)
    o = df["o"].to_numpy()[idx]
    sb = np.maximum(stop_bp, MIN_STOP_BP[cls])
    s = pd.DataFrame({"idx": idx, "side": side.astype(int), "stop": o * (1 - side * sb / 1e4),
                      "max_bars": hold.astype(int)})
    s = s[np.isfinite(s["stop"])]
    return s.drop_duplicates("idx")


def _rng60_typ(df):
    b60 = _bins(df, 60)
    return b60["rng"].shift(1).rolling(480, min_periods=100).median()


def signals_spike(df, market, k=3.0, stop_mult=1.0, hold=60, direction=-1):
    b = _bins(df, 15)
    b["typ"] = _typ_hour(b, 15)
    r60 = _rng60_typ(df).reindex(b.index, method="ffill")
    m = (b["r"] * direction >= k * b["typ"]) & b["typ"].gt(0) & r60.notna()
    t_dec = b.index[m] + pd.Timedelta(minutes=15)
    ok = _weekend_ok(t_dec, market)
    t_dec = t_dec[ok]
    stop_bp = (stop_mult * r60[m]).to_numpy()[ok]
    return _sig(df, market, t_dec, np.ones(len(t_dec)), stop_bp, hold)


def signals_c4h(df, market, k=1.0, long_only=False, stop_mult=1.0):
    b = _bins(df, 240)
    typ = b["r"].abs().shift(1).rolling(120, min_periods=30).median()
    rng = b["rng"].shift(1).rolling(120, min_periods=30).median()
    m = (b["r"].abs() >= k * typ) & typ.notna() & b["r"].ne(0)
    if long_only:
        m &= b["r"] > 0
    t_dec = b.index[m] + pd.Timedelta(minutes=240)
    side = np.sign(b["r"][m]).to_numpy()
    return _sig(df, market, t_dec, side, (stop_mult * rng[m]).to_numpy(), 240)


def _rth_points(df):
    t = df.index.tz_convert(NY)
    hm = t.hour * 100 + t.minute
    c = pd.Series(df["c"].to_numpy(), index=df.index)

    def at(x):
        s = c[hm == x]
        s.index = s.index.tz_convert(NY).normalize()
        return s[~s.index.duplicated()]
    return at


def signals_last30(df, market, k=0.0, stop_mult=0.5):
    at = _rth_points(df)
    d = pd.DataFrame({"o": at(929), "b": at(1529)}).dropna()
    d = d[d.index.dayofweek < 5]
    mv = 1e4 * np.log(d["b"] / d["o"])
    typ = mv.abs().shift(1).rolling(20, min_periods=10).median()
    m = (mv.abs() >= k * typ) & typ.notna() & mv.ne(0)
    t_dec = (d.index[m] + pd.Timedelta(hours=15, minutes=30)).tz_convert("UTC")
    side = -np.sign(mv[m]).to_numpy()  # exits 15:59 NY, so Fridays are fine too
    return _sig(df, market, t_dec, side, (stop_mult * typ[m]).to_numpy(), 29)


def signals_first30(df, market, k=0.0, stop_mult=0.5):
    at = _rth_points(df)
    d = pd.DataFrame({"o": at(929), "a": at(959), "e": at(1559)}).dropna()
    d = d[d.index.dayofweek < 5]
    mv = 1e4 * np.log(d["a"] / d["o"])
    day = (1e4 * np.log(d["e"] / d["o"])).abs()
    typ = mv.abs().shift(1).rolling(20, min_periods=10).median()
    typd = day.shift(1).rolling(20, min_periods=10).median()
    m = (mv.abs() >= k * typ) & typ.notna() & mv.ne(0)
    t_dec = (d.index[m] + pd.Timedelta(hours=10)).tz_convert("UTC")
    side = np.sign(mv[m]).to_numpy()
    return _sig(df, market, t_dec, side, (stop_mult * typd[m]).to_numpy(), 355)


def grid():
    out = []
    for direction, name in ((-1, "spike_dip"), (1, "spike_up")):
        for mk in RC.MARKETS:
            for k, s, h in itertools.product((3.0, 4.0), (1.0, 1.5), (60, 240)):
                out.append((name, mk, dict(k=k, stop_mult=s, hold=h, direction=direction),
                            lambda df, mk=mk, p=dict(k=k, stop_mult=s, hold=h, direction=direction): signals_spike(df, mk, **p)))
    for mk in CRYPTO:
        for k, lo, s in itertools.product((0.0, 1.0, 2.0), (False, True), (1.0, 1.5)):
            out.append(("c4h_mom", mk, dict(k=k, long_only=lo, stop_mult=s),
                        lambda df, mk=mk, p=dict(k=k, long_only=lo, stop_mult=s): signals_c4h(df, mk, **p)))
    for mk in INDICES:
        for k, s in itertools.product((0.0, 1.0), (0.5, 1.0)):
            out.append(("last30_rev", mk, dict(k=k, stop_mult=s),
                        lambda df, mk=mk, p=dict(k=k, stop_mult=s): signals_last30(df, mk, **p)))
            out.append(("first30_mom", mk, dict(k=k, stop_mult=s),
                        lambda df, mk=mk, p=dict(k=k, stop_mult=s): signals_first30(df, mk, **p)))
    return out


def run(out_csv="data/results_market_map.csv"):
    rows = []
    for name, mk, params, fn in grid():
        df = RC.get(mk)
        sig = fn(df)
        res = RC.evaluate(mk, sig, target_r=3.0, max_bars=240)
        res.update({"idea": name, **{f"p_{k}": v for k, v in params.items()}, "trades_per_day":
                    round(res["n"] / 545, 2) if res.get("n") else 0, "pass": RC.passes(res, 100)})
        rows.append(res)
        print(name, mk, params, res.get("n"), res.get("avgR_IS"), res.get("avgR_OOS"), res.get("random_avgR"), flush=True)
    r = pd.DataFrame(rows)
    lead = ["idea", "market"] + [c for c in r.columns if c.startswith("p_")]
    r = r[lead + [c for c in r.columns if c not in lead]]
    r.to_csv(out_csv, index=False)
    return r


FINALISTS: list = []  # filled in after scoring (see brain/market_study.md)

if __name__ == "__main__":
    run()
