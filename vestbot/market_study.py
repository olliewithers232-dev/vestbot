"""Market behaviour map: how each Vest market moves, and whether any structure survives costs.

Run:  python -m vestbot.market_study            (Vest 1m data for all markets + long proxy data)
Outputs: data/market_profile.csv (one row per market x source), data/market_hourly.csv
(15m range by UTC hour), data/market_bigmove.csv (behaviour after large moves),
data/market_corr.csv (15m return correlations on Vest), data/market_sessions.csv,
data/market_open_dynamics.csv. The write-up is brain/market_study.md.

Conventions
- returns are log returns in bp, close-to-close between ADJACENT bins only (gaps -> NaN)
- sessions use New York time: asia 18:00-03:00, london 03:00-09:30, us 09:30-16:00, late 16:00-18:00
- "typical" move for a bin = trailing median |return| of bins in the same UTC hour over the prior
  20 days (min 5 days); no lookahead
- cost_rt_bp = measured Vest round trip for $10k notional walking the book from mid (both sides,
  includes the spread) + 2 x taker fee; falls back to the backtest class cost when unmeasured
Proxy data (research_common.get) stop at 2026-06-30 (dev period); the holdout is never loaded.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest as B

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
HORIZONS = [1, 5, 15, 60, 240]
NY = "America/New_York"

# proxy market -> Vest symbol (research_common names)
PROXY = {"BTC": "BTC-PERP", "ETH": "ETH-PERP", "SOL": "SOL-PERP", "SPX": "SPX-USD-PERP",
         "NDX": "NDX-USD-PERP", "DJ30": "YM-USD-PERP", "RUS2000": "RTY-USD-PERP", "GOLD": "GC-PERP",
         "SILVER": "SI-PERP", "WTI": "CL-PERP", "EURUSD": "EUR-USD-PERP", "GBPUSD": "GBP-USD-PERP",
         "USDJPY": "JPY-USD-PERP"}
INDEX = {"SPX-USD-PERP", "NDX-USD-PERP", "YM-USD-PERP", "RTY-USD-PERP"}
COMMOD = {"GC-PERP", "SI-PERP", "CL-PERP", "BZ-PERP", "HG-PERP", "NG-PERP", "PL-PERP"}


def vest_class(sym: str, asset: str | None = None) -> str:
    if sym in INDEX:
        return "index"
    if sym in COMMOD:
        return "commodity"
    if asset == "crypto" or sym in ("BTC-PERP", "ETH-PERP", "SOL-PERP", "HYPE-PERP"):
        return "crypto"
    if asset == "forex" or sym.endswith("-USD-PERP") and sym[:3] in ("EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "NZD"):
        return "fx"
    return "stock"


TAKER = {"crypto": 1.0, "stock": 1.0, "index": 0.25, "commodity": 0.25, "fx": 0.15}


def measured_costs() -> pd.DataFrame:
    """Median spread and $10k round-trip cost per symbol from data/vest/spreads.csv."""
    p = DATA / "vest" / "spreads.csv"
    if not p.exists():
        return pd.DataFrame(columns=["spread_bp", "rt10k_bp"])
    s = pd.read_csv(p)
    s["rt"] = s["buy10k_bp"] + s["sell10k_bp"]
    g = s.groupby("symbol").agg(spread_bp=("spread_bp", "median"), rt10k_bp=("rt", "median"),
                                n_quotes=("spread_bp", "size"))
    return g


def cost_rt(sym: str, mc: pd.DataFrame) -> tuple[float, str]:
    cls = vest_class(sym)
    if sym in mc.index and mc.loc[sym, "n_quotes"] >= 50 and np.isfinite(mc.loc[sym, "rt10k_bp"]):
        return float(mc.loc[sym, "rt10k_bp"]) + 2 * TAKER[cls], "measured"
    c = B.CLASS_COSTS[cls]
    return 1e4 * (2 * c.half_spread + 2 * c.taker + 2 * c.entry_slip), "class"


# ------------------------------------------------------------------ helpers
def session_of(idx: pd.DatetimeIndex) -> np.ndarray:
    t = idx.tz_convert(NY)
    m = t.hour * 60 + t.minute
    out = np.full(len(idx), "asia", dtype=object)
    out[(m >= 180) & (m < 570)] = "london"
    out[(m >= 570) & (m < 960)] = "us"
    out[(m >= 960) & (m < 1080)] = "late"
    return out


def bins(df: pd.DataFrame, H: int) -> pd.DataFrame:
    """Non-overlapping H-minute bars with close-to-close log returns (bp) between adjacent bins."""
    if H == 1:
        b = df[["o", "h", "l", "c"]].copy()
        b["n"] = 1
    else:
        b = df[["o", "h", "l", "c"]].resample(f"{H}min", label="left", closed="left").agg(
            {"o": "first", "h": "max", "l": "min", "c": "last"})
        b["n"] = df["c"].resample(f"{H}min", label="left", closed="left").count()
        b = b[b["n"] >= max(1, int(0.8 * H))]
    adj = b.index.to_series().diff() == pd.Timedelta(minutes=H)
    b["r"] = np.where(adj, 1e4 * np.log(b["c"] / b["c"].shift(1)), np.nan)
    b["rng"] = 1e4 * (b["h"] - b["l"]) / b["c"]
    b["sess"] = session_of(b.index)
    return b


def typical(b: pd.DataFrame, H: int, days: int = 20, min_days: int = 5) -> pd.Series:
    """Trailing median |r| for the same UTC hour over the prior `days` days (no lookahead)."""
    per = max(1, 60 // H) if H <= 60 else 1
    a = b["r"].abs()
    key = b.index.hour if H <= 60 else np.zeros(len(b), int)
    out = a.groupby(key).transform(lambda s: s.shift(1).rolling(days * per if H <= 60 else days * 1440 // H,
                                                                min_periods=min_days * per if H <= 60 else min_days * 1440 // H).median())
    return out


def ac1(r: pd.Series, clip: float | None = 6.0) -> tuple[float, int]:
    x = r.to_numpy()
    if clip:
        mad = np.nanmedian(np.abs(x))
        x = np.clip(x, -clip * mad, clip * mad)
    a, b_ = x[1:], x[:-1]
    ok = np.isfinite(a) & np.isfinite(b_)
    if ok.sum() < 20:
        return np.nan, int(ok.sum())
    return float(np.corrcoef(a[ok], b_[ok])[0, 1]), int(ok.sum())


def follow_gross(r: pd.Series) -> tuple[float, float]:
    """Mean of sign(r_{t-1}) * r_t in bp (gross P&L of 'trade in the direction of the last bin'
    for one bin) and its t-stat. Negative = reversal."""
    x = r.to_numpy()
    p = np.sign(x[:-1]) * x[1:]
    p = p[np.isfinite(p)]
    if len(p) < 20:
        return np.nan, np.nan
    return float(p.mean()), float(p.mean() / (p.std() / np.sqrt(len(p))))


def vr(b1: pd.DataFrame, bH: pd.DataFrame, H: int, base: int) -> float:
    v1 = np.nanvar(b1["r"].clip(-1e4, 1e4))
    vH = np.nanvar(bH["r"])
    return float(vH / ((H / base) * v1)) if v1 > 0 else np.nan


def fwd_returns(df: pd.DataFrame, times: pd.DatetimeIndex, mins: list[int]) -> pd.DataFrame:
    """log return (bp) from the close of the bar ending at `times` to the close at +m minutes
    (first 1m bar at or after the target, max 30 min late; else NaN)."""
    ts = df.index.as_unit("ns").asi8
    c = df["c"].to_numpy()
    t0 = times.as_unit("ns").asi8
    i0 = np.searchsorted(ts, t0, side="right") - 1  # last 1m bar with start <= t0
    out = {}
    for m in mins:
        tgt = t0 + m * 60_000_000_000
        j = np.searchsorted(ts, tgt, side="left")
        ok = (j < len(ts)) & (i0 >= 0)
        jj = np.minimum(j, len(ts) - 1)
        late = (ts[jj] - tgt) > 30 * 60_000_000_000
        r = 1e4 * np.log(c[jj] / c[np.maximum(i0, 0)])
        r[~ok | late] = np.nan
        out[m] = r
    return pd.DataFrame(out, index=times)


# ------------------------------------------------------------------ per-market profile
def profile(df: pd.DataFrame, name: str, source: str, sym: str, mc: pd.DataFrame,
            crypto: bool) -> tuple[dict, list[dict], list[dict], list[dict]]:
    cr, csrc = cost_rt(sym, mc)
    row = {"market": name, "source": source, "vest_symbol": sym, "class": vest_class(sym),
           "start": df.index.min().strftime("%Y-%m-%d"), "end": df.index.max().strftime("%Y-%m-%d"),
           "days": round((df.index.max() - df.index.min()).days, 0), "cost_rt_bp": round(cr, 2), "cost_src": csrc}
    bb = {H: bins(df, H) for H in HORIZONS}
    for H in HORIZONS:
        b = bb[H]
        row[f"rng{H}_bp"] = round(float(b["rng"].median()), 2)
        row[f"absr{H}_bp"] = round(float(b["r"].abs().median()), 2)
        row[f"cost/rng{H}"] = round(cr / row[f"rng{H}_bp"], 3) if row[f"rng{H}_bp"] > 0 else np.nan
        a, n = ac1(b["r"])
        row[f"ac{H}"] = round(a, 3) if np.isfinite(a) else np.nan
        row[f"n{H}"] = n
        fg, ft = follow_gross(b["r"])
        row[f"follow{H}_bp"] = round(fg, 2) if np.isfinite(fg) else np.nan
        row[f"follow{H}_t"] = round(ft, 1) if np.isfinite(ft) else np.nan
        if H > 1:
            row[f"vr{H}"] = round(vr(bb[1] if H == 5 else bb[5], b, H, 1 if H == 5 else 5), 3)
    # tradable horizon: smallest H with cost <= 10% of the median H-bar range
    tr = [H for H in HORIZONS if row[f"cost/rng{H}"] <= 0.10]
    row["min_H_cost10pct"] = tr[0] if tr else None
    # sessions (15m bins)
    b15 = bb[15]
    sess_rows = []
    for s, g in b15.groupby("sess"):
        a, n = ac1(g["r"].where(g["sess"].shift(1) == s))
        fg, ft = follow_gross(g["r"])
        sess_rows.append({"market": name, "source": source, "session": s, "rng15_bp": round(float(g["rng"].median()), 2),
                          "ac15": round(a, 3) if np.isfinite(a) else np.nan, "n": n,
                          "mean_r15_bp": round(float(g["r"].mean()), 3),
                          "follow15_bp": round(fg, 2) if np.isfinite(fg) else np.nan,
                          "follow15_t": round(ft, 1) if np.isfinite(ft) else np.nan})
        row[f"rng15_{s}"] = round(float(g["rng"].median()), 2)
        row[f"ac15_{s}"] = round(a, 3) if np.isfinite(a) else np.nan
    if crypto:
        wk = b15.index.dayofweek >= 5
        row["weekend_rng_ratio"] = round(float(b15.loc[wk, "rng"].median() / b15.loc[~wk, "rng"].median()), 2)
        a, _ = ac1(b15["r"].where(wk)); row["ac15_weekend"] = round(a, 3)
        a, _ = ac1(b15["r"].where(~wk)); row["ac15_weekday"] = round(a, 3)
    # hourly range
    hourly = [{"market": name, "source": source, "hour_utc": h, "rng15_bp": round(float(g["rng"].median()), 2)}
              for h, g in b15.groupby(b15.index.hour)]
    hr = pd.DataFrame(hourly).set_index("hour_utc")["rng15_bp"]
    row["peak_hour_utc"] = int(hr.idxmax())
    row["peak/median_hour_rng"] = round(float(hr.max() / max(hr.median(), 1e-9)), 1)
    # behaviour after large moves
    big = []
    for H in (5, 15, 60):
        b = bb[H].copy()
        b["typ"] = typical(b, H)
        b["z"] = b["r"] / b["typ"]
        tend = b.index + pd.Timedelta(minutes=H)
        f = fwd_returns(df, tend, [15, 60, 240, 1440])
        f = f - f.mean()  # remove the sample drift: effects are relative to an average bin
        day = tend.normalize()
        for thr in (2.0, 3.0):
            for d in (1, -1):
                m = (b["z"] * d > thr).to_numpy() & np.isfinite(b["typ"].to_numpy())
                if m.sum() < 5:
                    continue
                ff = f[m]
                rec = {"market": name, "source": source, "H": H, "thr": thr, "dir": "up" if d > 0 else "down",
                       "n": int(m.sum()), "typ_bp": round(float(b.loc[m, "typ"].median()), 2),
                       "move_bp": round(float(b.loc[m, "r"].abs().median()), 1), "cost_rt_bp": round(cr, 2)}
                for k in (15, 60, 240, 1440):
                    x = d * ff[k]
                    ok = x.notna().to_numpy()
                    x = x[ok]
                    rec[f"cont{k}_bp"] = round(float(x.mean()), 2) if len(x) else np.nan
                    # t-stat clustered by calendar day (events and forward windows overlap)
                    dm = x.groupby(day[m][ok]).sum()
                    nd = len(dm)
                    rec[f"cont{k}_t"] = (round(float(dm.mean() / (dm.std() / np.sqrt(nd)) * 1.0), 1)
                                         if nd > 2 and dm.std() > 0 else np.nan)
                    rec[f"cont{k}_typ"] = round(float(x.mean() / b.loc[m, "typ"].median()), 2) if len(x) else np.nan
                big.append(rec)
    # summary of big-move behaviour (15m bins, >2x typical, 60m forward)
    for H in (15, 60):
        for d in ("up", "down"):
            r_ = [x for x in big if x["H"] == H and x["thr"] == 2.0 and x["dir"] == d]
            if r_:
                row[f"big{H}_{d}_n"] = r_[0]["n"]
                row[f"big{H}_{d}_cont60_bp"] = r_[0]["cont60_bp"]
                row[f"big{H}_{d}_cont60_t"] = r_[0]["cont60_t"]
                row[f"big{H}_{d}_cont240_bp"] = r_[0]["cont240_bp"]
                row[f"big{H}_{d}_cont240_t"] = r_[0]["cont240_t"]
    return row, sess_rows, hourly, big


def open_dynamics(df: pd.DataFrame, name: str, source: str) -> dict | None:
    """US cash-session structure: overnight gap vs first 30m, first 30m vs rest of day,
    rest-of-day vs last 30m (correlations and the sign-follow gross in bp)."""
    t = df.index.tz_convert(NY)
    c = pd.Series(df["c"].to_numpy(), index=t)
    day = t.normalize()
    hm = t.hour * 100 + t.minute

    def at(hhmm):
        s = c[hm == hhmm]
        s.index = s.index.normalize()
        return s[~s.index.duplicated()]
    c0929, c0959, c1529, c1559 = at(929), at(959), at(1529), at(1559)
    prev = c1559.shift(1)
    d = pd.DataFrame({"pc": prev, "o": c0929, "a": c0959, "b": c1529, "e": c1559}).dropna()
    d = d[d.index.dayofweek < 5]
    if len(d) < 15:
        return None
    on = 1e4 * np.log(d["o"] / d["pc"]); f30 = 1e4 * np.log(d["a"] / d["o"])
    mid = 1e4 * np.log(d["b"] / d["a"]); l30 = 1e4 * np.log(d["e"] / d["b"])
    full = 1e4 * np.log(d["b"] / d["o"])

    def pair(x, y):
        g = np.sign(x) * y
        return round(float(np.corrcoef(x, y)[0, 1]), 3), round(float(g.mean()), 2), round(float(g.mean() / (g.std() / np.sqrt(len(g)))), 1)
    out = {"market": name, "source": source, "days": len(d)}
    for k, (x, y) in {"gap->first30": (on, f30), "first30->rest": (f30, mid), "day->last30": (full, l30),
                      "gap->day": (on, 1e4 * np.log(d["e"] / d["o"]))}.items():
        cc, g, tt = pair(x, y)
        out[f"{k}_corr"], out[f"{k}_follow_bp"], out[f"{k}_t"] = cc, g, tt
    out["med_abs_gap_bp"] = round(float(on.abs().median()), 1)
    out["med_abs_first30_bp"] = round(float(f30.abs().median()), 1)
    return out


def correlations(closes: dict[str, pd.Series]) -> pd.DataFrame:
    """15m log-return correlation matrix during US cash hours (all Vest markets trade then)."""
    r = {}
    for k, c in closes.items():
        s = c.resample("15min", label="left").last()
        x = 1e4 * np.log(s / s.shift(1))
        x = x[(s.index.to_series().diff() == pd.Timedelta("15min"))]
        r[k] = x
    R = pd.DataFrame(r)
    us = session_of(R.index) == "us"
    R = R[us & (R.index.dayofweek < 5)]
    return R.corr(min_periods=100)


def lead_lag(closes: dict[str, pd.Series], leader: str, followers: list[str], lags=(1, 2, 5)) -> list[dict]:
    out = []
    L = closes[leader]
    rl = 1e4 * np.log(L / L.shift(1))
    for f in followers:
        if f not in closes:
            continue
        F = closes[f]
        rf = 1e4 * np.log(F / F.shift(1))
        j = pd.concat([rl.rename("l"), rf.rename("f")], axis=1).dropna()
        j = j[session_of(j.index) == "us"]
        rec = {"leader": leader, "follower": f, "n": len(j), "corr0": round(float(j["l"].corr(j["f"])), 3)}
        for k in lags:
            rec[f"corr_lead{k}"] = round(float(j["l"].corr(j["f"].shift(-k))), 3)
            rec[f"corr_lag{k}"] = round(float(j["f"].corr(j["l"].shift(-k))), 3)
        out.append(rec)
    return out


def session_vr(markets=None, out=DATA / "market_session_vr_proxy.csv") -> pd.DataFrame:
    """Variance ratio of whole NY sessions (sum of 5m returns in the session) vs 5m variance, per
    proxy market and half-year: > 1 = moves persist through the session, < 1 = they revert."""
    from . import research_common as RC
    rows = []
    for mk in markets or PROXY:
        d = RC.get(mk)
        for lab, dd in (("2025", d[d.index < RC.IS_END]), ("2026H1", d[d.index >= RC.IS_END])):
            b = bins(dd, 5)
            rec = {"market": mk, "period": lab}
            for sess in ("asia", "london", "us"):
                x = b[b.sess == sess]
                t = x.index.tz_convert(NY)
                day = (t + pd.Timedelta("6h")).normalize() if sess == "asia" else t.normalize()
                g = x["r"].groupby(day)
                tot, cnt = g.sum(), g.count()
                full = cnt >= cnt.median() * 0.9
                rec[sess] = round(float(tot[full].var() / (x["r"].var() * cnt[full].mean())), 2)
            rec["days"] = int(full.sum())
            rows.append(rec)
    df = pd.DataFrame(rows)
    df.to_csv(out, index=False)
    return df


def score(row: dict) -> tuple[float, str]:
    """Best |gross edge| / cost among: sign-follow at each horizon (|t|>=2) and big-move
    continuation/reversal (15m/60m bins, 60/240m forward, |t|>=2). >1 means the raw effect is
    bigger than one round trip; it says nothing yet about stability."""
    best, what = 0.0, ""
    c = row["cost_rt_bp"]
    for H in HORIZONS:
        g, t = row.get(f"follow{H}_bp"), row.get(f"follow{H}_t")
        if g is not None and np.isfinite(g) and abs(t) >= 2 and abs(g) / c > best:
            best, what = abs(g) / c, f"{'trend' if g > 0 else 'revert'} {H}m ({g:+.1f}bp, t={t:+.1f})"
    for H in (15, 60):
        for d in ("up", "down"):
            for k in (60, 240):
                g, t = row.get(f"big{H}_{d}_cont{k}_bp"), row.get(f"big{H}_{d}_cont{k}_t")
                if g is not None and np.isfinite(g) and np.isfinite(t) and abs(t) >= 2 and abs(g) / c > best:
                    best, what = abs(g) / c, f"after big {H}m {d}: {'cont' if g > 0 else 'revert'} {k}m ({g:+.1f}bp, t={t:+.1f})"
    return round(best, 2), what


def run(vest_only=False, proxy_only=False):
    from . import vest
    from . import research_common as RC
    mc = measured_costs()
    mk = pd.read_csv(DATA / "vest_markets.csv") if (DATA / "vest_markets.csv").exists() else vest.markets()
    rows, sess, hourly, big, opens, closes = [], [], [], [], [], {}
    if not proxy_only:
        for sym in mk["symbol"]:
            p = vest.VDATA / f"{sym}_1m.parquet"
            if not p.exists():
                print("missing", sym); continue
            df = vest.load(sym)
            df = df[~df.index.duplicated()]
            closes[sym] = df["c"]
            r, s, h, bg = profile(df, sym, "vest", sym, mc, vest_class(sym) == "crypto")
            rows.append(r); sess += s; hourly += h; big += bg
            if vest_class(sym) != "crypto" and vest_class(sym) != "fx":
                o = open_dynamics(df, sym, "vest")
                if o: opens.append(o)
            print("vest", sym, flush=True)
    if not vest_only:
        for name, sym in PROXY.items():
            df = RC.get(name)
            for part, d in (("proxy_dev", df), ("proxy_2025", df[df.index < RC.IS_END]),
                            ("proxy_2026H1", df[df.index >= RC.IS_END])):
                r, s, h, bg = profile(d, name, part, sym, mc, vest_class(sym) == "crypto")
                rows.append(r); sess += s; big += bg
                if part == "proxy_dev":
                    hourly += h
                if vest_class(sym) in ("index",) or name in ("GOLD",):
                    o = open_dynamics(d, name, part)
                    if o: opens.append(o)
            print("proxy", name, flush=True)
    prof = pd.DataFrame(rows)
    sc = prof.apply(lambda r: score(r.to_dict()), axis=1)
    prof["edge/cost"] = [x[0] for x in sc]
    prof["best_effect"] = [x[1] for x in sc]
    lead = ["market", "source", "class", "cost_rt_bp", "edge/cost", "best_effect", "min_H_cost10pct"]
    prof = prof[lead + [c for c in prof.columns if c not in lead]]
    tag = "_vest" if vest_only else "_proxy" if proxy_only else ""
    prof.to_csv(DATA / f"market_profile{tag}.csv", index=False)
    if not vest_only:
        session_vr()
    pd.DataFrame(sess).to_csv(DATA / f"market_sessions{tag}.csv", index=False)
    pd.DataFrame(hourly).pivot_table(index="hour_utc", columns="market", values="rng15_bp").round(1).to_csv(
        DATA / f"market_hourly{tag}.csv")
    pd.DataFrame(big).to_csv(DATA / f"market_bigmove{tag}.csv", index=False)
    pd.DataFrame(opens).to_csv(DATA / f"market_open_dynamics{tag}.csv", index=False)
    if closes:
        C = correlations(closes)
        C.round(3).to_csv(DATA / "market_corr.csv")
        ll = []
        for leader, fol in (("BTC-PERP", ["COIN-USD-PERP", "MSTR-USD-PERP", "HOOD-USD-PERP", "IREN-USD-PERP", "ETH-PERP", "NDX-USD-PERP"]),
                            ("NDX-USD-PERP", ["NVDA-USD-PERP", "AAPL-USD-PERP", "MSFT-USD-PERP", "META-USD-PERP", "AMZN-USD-PERP",
                                              "GOOGL-USD-PERP", "TSLA-USD-PERP", "QQQ-USD-PERP", "SMH-USD-PERP", "BTC-PERP"]),
                            ("SPX-USD-PERP", ["SPY-USD-PERP", "YM-USD-PERP", "RTY-USD-PERP", "IWM-USD-PERP"])):
            ll += lead_lag(closes, leader, fol)
        pd.DataFrame(ll).to_csv(DATA / "market_leadlag.csv", index=False)
    return prof


if __name__ == "__main__":
    a = sys.argv[1:]
    run(vest_only="--vest" in a, proxy_only="--proxy" in a)
