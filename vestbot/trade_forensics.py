"""Trade forensics: replay a trader's posted trades on our 1-minute data and describe the context of his
entries against random same-time entries. Used for the dr1bex log (brain/dr1bex_plan.md, step 1).

Input CSV columns (case-insensitive): instrument, trade_date, entry_time, time_zone, direction, entry_price,
stop_price, target_price, exit_price; optional: basis (points, per trade), result_claimed, story.

How a trade is handled (fixed 2026-12-17, plan step 1; it now agrees with scripts/dr1bex_check.py):
  basis    Futures (NQ/ES) vs our cash-index CFD (Dukascopy NDX/SPX) differ by a basis that changes with the
           contract (about 20-36 points on DEC-contract days, about 280-290 on MAR-contract days).
           Per trade: the 'basis' column, else basis_by_date[trade_date], else 0. All of his prices are
           converted to our series as price - basis. Crypto: basis 0.
  entered  his entry price must lie inside the entry minute's bar (+- pad points, default 5): the CFD's
           1-minute extremes differ from CME by a few points.
  replay   starts at the stated entry PRICE (not the minute's close) and checks from the NEXT minute:
           the stop counts when price goes stop_tol points beyond it, the target when price comes within
           target_tol (1 point) of it; the stop wins a tie; up to max_min minutes, else 'none'.
           R is computed with our Vest index costs (taker both ways, stop slippage on stops).
  context  features use bars that CLOSED before the entry minute (the entry bar itself is excluded:
           several of his trades moved 20-80 points within that minute).
  sessions index: the ET trading day (a time at/after 18:00 ET belongs to the next day); Asia =
           18:00-03:00 ET, London = 03:00-09:30 ET, previous day = the previous session's RTH
           09:30-16:00 ET, VWAP from 09:30 ET (from 18:00 ET before the open). crypto: UTC day,
           Asia 00:00-06:00, London 07:00-12:00 UTC, previous UTC day.
The 'distinctive' output is DESCRIPTION ONLY (plan: nothing may be tuned or scored on these trades).
Run: python -m vestbot.trade_forensics brain/dr1bex_trades.csv [--dr1bex-basis] [--stop-tol 5] [--no-base]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from vestbot import backtest as B
from vestbot import duka, flowdata

ROOT = Path(__file__).resolve().parent.parent
ET = "America/New_York"
MAP = {"NQ": ("index", "USATECHIDXUSD"), "MNQ": ("index", "USATECHIDXUSD"), "US100": ("index", "USATECHIDXUSD"),
       "NAS100": ("index", "USATECHIDXUSD"), "NDX": ("index", "USATECHIDXUSD"),
       "ES": ("index", "USA500IDXUSD"), "MES": ("index", "USA500IDXUSD"), "US500": ("index", "USA500IDXUSD"),
       "SPX": ("index", "USA500IDXUSD"), "SP500": ("index", "USA500IDXUSD"),
       "BTC": ("crypto", "BTCUSDT"), "BTCUSD": ("crypto", "BTCUSDT"), "BTCUSDT": ("crypto", "BTCUSDT"),
       "ETH": ("crypto", "ETHUSDT"), "ETHUSD": ("crypto", "ETHUSDT"), "ETHUSDT": ("crypto", "ETHUSDT")}
TZ = {"london": "Europe/London", "uk": "Europe/London", "ny": ET, "est": ET, "et": ET, "edt": ET,
      "utc": "UTC", "gmt": "UTC", "unknown": "UTC", "": "UTC"}
_cache: dict[str, pd.DataFrame] = {}


def data(sym: str, cls: str) -> pd.DataFrame:
    if sym not in _cache:
        d = flowdata.load(sym)[["o", "h", "l", "c", "v"]] if cls == "crypto" else duka.load(sym)[["o", "h", "l", "c", "v"]]
        _cache[sym] = d[~d.index.duplicated()].sort_index()
    return _cache[sym]


def inst_key(s: str) -> str | None:
    s = str(s).upper().replace("-", "").replace("/", "").replace(" ", "")
    for k in sorted(MAP, key=len, reverse=True):
        if k in s:
            return k
    return None


# ---------------------------------------------------------------- sessions
def et_day(t: pd.Timestamp) -> pd.Timestamp:
    """ET trading day of time t (18:00 ET or later belongs to the next day), as a tz-aware ET midnight."""
    loc = t.tz_convert(ET)
    d = loc.normalize()
    return d + pd.Timedelta(days=1) if loc.hour >= 18 else d


def _at(day: pd.Timestamp, hhmm: str, days: int = 0) -> pd.Timestamp:
    h, m = map(int, hhmm.split(":"))
    return (day + pd.Timedelta(days=days)).replace(hour=h, minute=m).tz_convert("UTC")


def session_windows(w: pd.DataFrame, t: pd.Timestamp, mode: str) -> dict:
    """Windows (start, end) in UTC for the session levels that apply at time t."""
    if mode == "et":
        D = et_day(t)
        asia = (_at(D, "18:00", -1), _at(D, "03:00"))
        london = (_at(D, "03:00"), _at(D, "09:30"))
        rth_open = _at(D, "09:30")
        vwap_from = rth_open if t >= rth_open else asia[0]
        # previous session's RTH: the last earlier ET day that has RTH bars
        prev = (None, None)
        for k in range(1, 6):
            Dk = D - pd.Timedelta(days=k)
            a, b = _at(Dk, "09:30"), _at(Dk, "16:00")
            if ((w.index >= a) & (w.index < b)).sum() > 300:
                prev = (a, b)
                break
        return {"asia": asia, "london": london, "pd": prev, "vwap_from": vwap_from}
    d0 = t.floor("D")
    return {"asia": (d0, d0 + pd.Timedelta(hours=6)), "london": (d0 + pd.Timedelta(hours=7), d0 + pd.Timedelta(hours=12)),
            "pd": (d0 - pd.Timedelta(days=1), d0), "vwap_from": d0}


def context(df: pd.DataFrame, t: pd.Timestamp, side: int, mode: str = "et") -> dict:
    """Features known BEFORE the entry minute t (t = the floored entry minute, UTC). Only bars whose start is
    earlier than t are used, so the entry bar itself (up to 60 s after his entry) is excluded."""
    i = int(df.index.searchsorted(t, side="left")) - 1
    w = df.iloc[max(0, i - 15 * 1440): i + 1]
    c = w["c"]
    lr = np.log(c).diff()
    sd = lr.iloc[-1440:].std()
    px = float(c.iloc[-1])
    s1h = px * sd * np.sqrt(60)
    loc = t.tz_convert(ET)
    hm = loc.hour * 60 + loc.minute
    out = {"et_time": f"{loc:%H:%M}",
           "killzone": ("asia" if hm >= 1080 or hm < 180 else "london" if hm < 510 else "ny_am" if hm < 660 else
                        "lunch" if hm < 810 else "ny_pm" if hm < 960 else "after")}
    for k in (5, 15, 60, 240):
        out[f"move{k}_z"] = np.log(px / c.iloc[-1 - k]) / (sd * np.sqrt(k))
    win = session_windows(w, t, mode)
    tp = (w["h"] + w["l"] + w["c"]) / 3
    seg = w.index >= win["vwap_from"]
    vv = w["v"].clip(lower=1e-9)[seg]
    vw = float((tp[seg] * vv).sum() / vv.sum()) if seg.any() else np.nan
    out["vwap_dist"] = (px - vw) / s1h
    last60 = w.iloc[-60:]
    for name in ("pd", "asia", "london"):
        a, b = win[name]
        part = w[(w.index >= a) & (w.index < b)] if a is not None else w.iloc[:0]
        hi = float(part["h"].max()) if len(part) else np.nan
        lo = float(part["l"].min()) if len(part) else np.nan
        done = a is not None and b <= t   # complete before the entry (else the level was still forming)
        out[f"{name}_complete"] = bool(done)
        out[f"to_{name}_low"] = (px - lo) / s1h
        out[f"to_{name}_high"] = (hi - px) / s1h
        out[f"swept_{name}_low_60m"] = bool(np.isfinite(lo) and done and last60["l"].min() < lo <= px)
        out[f"swept_{name}_high_60m"] = bool(np.isfinite(hi) and done and last60["h"].max() > hi >= px)
    base = w["v"].rolling(60).sum().iloc[-7 * 1440:].median()
    out["volsurge"] = float(w["v"].iloc[-60:].sum() / base) if base and base > 0 else np.nan
    out["vol_state"] = float(lr.iloc[-60:].std() / sd)
    rng = w.iloc[-1440:]
    out["rng24_pos"] = (px - rng["l"].min()) / (rng["h"].max() - rng["l"].min())
    return out


# ---------------------------------------------------------------- replay
def replay(df: pd.DataFrame, t: pd.Timestamp, side: int, entry: float, stop: float, target: float, cls: str,
           stop_tol: float = 0.0, target_tol: float = 1.0, max_min: int = 180):
    """All prices already in OUR series (basis removed). Entry at the stated price inside minute t; checks
    start at the NEXT minute. Returns (outcome, exit_time, R after Vest costs or nan)."""
    k = B.CLASS_COSTS[cls]
    seg = df.loc[t + pd.Timedelta(minutes=1): t + pd.Timedelta(minutes=max_min)]
    risk = abs(entry - stop) if np.isfinite(stop) else np.nan
    for ts, x in zip(seg.index, seg.itertuples()):
        if np.isfinite(stop) and ((x.l <= stop - stop_tol) if side > 0 else (x.h >= stop + stop_tol)):
            px = stop * (1 - side * (k.half_spread + k.stop_slip))
            return "stop", ts, (side * (px - entry) - k.taker * (entry + px)) / risk
        if np.isfinite(target) and ((x.h >= target - target_tol) if side > 0 else (x.l <= target + target_tol)):
            return "target", ts, (side * (target - entry) - k.taker * entry) / risk if risk else np.nan
    return "none", seg.index[-1] if len(seg) else t, np.nan


def base_rates(df: pd.DataFrame, minutes_et: set, mode: str, n: int = 1500, seed: int = 0) -> pd.DataFrame:
    """Random minutes at the same ET times of day: the reference distribution for each feature."""
    rng = np.random.default_rng(seed)
    loc = df.index.tz_convert(ET)
    hm = loc.hour * 60 + loc.minute
    ok = np.isin(hm, list(minutes_et)) & (np.arange(len(df)) > 16 * 1440)
    cand = np.where(ok)[0]
    pick = rng.choice(cand, size=min(n, len(cand)), replace=False)
    rows = []
    for i in pick:
        for side in (1, -1):
            rows.append(context(df, df.index[i], side, mode) | {"side": side})
    return pd.DataFrame(rows)


def _f(v):
    return float(v) if pd.notna(v) and str(v).strip() != "" else np.nan


def run(csv, basis_by_date: dict | None = None, stop_tol: float = 0.0, pad: float = 5.0, max_min: int = 180,
        with_base: bool = True, verbose: bool = True) -> pd.DataFrame:
    T = pd.read_csv(csv)
    T.columns = [c.strip().lower() for c in T.columns]
    basis_by_date = basis_by_date or {}
    res = []
    for r in T.itertuples():
        key = inst_key(getattr(r, "instrument", ""))
        if key is None:
            res.append(dict(row=r.Index, status=f"unknown instrument {getattr(r, 'instrument', '')}"))
            continue
        cls, sym = MAP[key]
        tz = TZ.get(str(getattr(r, "time_zone", "") or "").strip().lower(), str(getattr(r, "time_zone", "UTC")))
        t = pd.to_datetime(f"{r.trade_date} {r.entry_time}", format="mixed").tz_localize(tz).tz_convert("UTC").floor("min")
        df = data(sym, cls)
        if t < df.index[0] + pd.Timedelta(days=16) or t > df.index[-1]:
            res.append(dict(row=r.Index, status=f"outside data ({df.index[0]:%Y-%m-%d}..{df.index[-1]:%Y-%m-%d})"))
            continue
        basis = _f(getattr(r, "basis", np.nan))
        if not np.isfinite(basis):
            basis = float(basis_by_date.get(str(r.trade_date), 0.0)) if cls == "index" else 0.0
        side = 1 if str(r.direction).lower().startswith(("l", "b")) else -1
        ep, sp, tp, xp = (_f(getattr(r, c, np.nan)) for c in ("entry_price", "stop_price", "target_price", "exit_price"))
        claimed = "target" if np.isfinite(xp) and xp == tp else "stop" if np.isfinite(xp) and xp == sp else "manual"
        if t not in df.index:
            res.append(dict(row=r.Index, status="no bar at the entry minute"))
            continue
        bar = df.loc[t]
        entered = bool(bar["l"] + basis - pad <= ep <= bar["h"] + basis + pad)
        out, t_out, R = replay(df, t, side, ep - basis, sp - basis, tp - basis, cls, stop_tol, 1.0, max_min)
        mode = "et" if cls == "index" else "utc"
        res.append(dict(row=r.Index, instrument=key, trade_date=str(r.trade_date), time_utc=f"{t:%Y-%m-%d %H:%M}",
                        side=side, entry=ep, basis=basis, entered=entered, claimed=claimed, replay=out,
                        replay_time=f"{t_out:%m-%d %H:%M}", replay_R=R, mode=mode, status="ok",
                        **context(df, t, side, mode)))
    R = pd.DataFrame(res)
    ok = R[R.status == "ok"]
    if verbose:
        pd.set_option("display.width", 220)
        print(f"trades {len(R)}, replayed {len(ok)}; entry price inside the entry minute (+-{pad} pts): {int(ok.entered.sum())} of {len(ok)}")
        tg, st = ok.claimed == "target", ok.claimed == "stop"
        print(f"stop tolerance {stop_tol} pts: claimed targets confirmed {int((ok.replay[tg] == 'target').sum())} of {int(tg.sum())}, "
              f"claimed stops confirmed {int((ok.replay[st] == 'stop').sum())} of {int(st.sum())}; "
              f"replay outcomes {ok.replay.value_counts().to_dict()}")
        if len(ok) and ok.replay_R.notna().any():
            print(f"replayed R after Vest costs (description only): mean {ok.replay_R.mean():+.2f}, n={ok.replay_R.notna().sum()}")
        if (R.status != "ok").any():
            print("not replayed:", R[R.status != "ok"][["row", "status"]].to_dict("records"))
    if with_base and len(ok):
        mins = set()
        for s in ok.et_time:
            hh, mm = map(int, s.split(":"))
            mins.update((hh * 60 + mm + d) % 1440 for d in range(-30, 31))
        cls, sym = MAP[ok.instrument.iloc[0]]
        base = base_rates(data(sym, cls), mins, ok["mode"].iloc[0])
        num = [c for c in base.columns if base[c].dtype.kind == "f"]
        flags = [c for c in base.columns if base[c].dtype.kind == "b" and not c.endswith("_complete")]
        rows = []
        for side, g in ok.groupby("side"):
            b = base[base.side == side]
            for c in num:
                pct = np.array([(b[c] < v).mean() * 100 for v in g[c] if pd.notna(v)])
                if len(pct):
                    rows.append(dict(side="long" if side > 0 else "short", feature=c, his_median_pct=np.median(pct),
                                     share_below_10=(pct <= 10).mean(), share_above_90=(pct >= 90).mean(), n=len(pct)))
            for c in flags:
                rows.append(dict(side="long" if side > 0 else "short", feature=c + " (flag)",
                                 his_median_pct=100 * g[c].mean(), share_below_10=np.nan,
                                 share_above_90=100 * b[c].mean(), n=len(g)))
        D = pd.DataFrame(rows)
        if verbose:
            print(f"\nDESCRIPTION ONLY (not evidence): his entries vs {len(base)} random same-ET-time entries.\n"
                  "numeric rows: median percentile of his value; flags: % of his trades vs % of random (in the last column)")
            print(D.round(2).to_string(index=False))
        R.attrs["distinctive"] = D
    return R


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?", default=str(ROOT / "brain" / "dr1bex_trades.csv"))
    ap.add_argument("--dr1bex-basis", action="store_true", help="use the per-day NQ-NDX basis from scripts/dr1bex_check.py")
    ap.add_argument("--stop-tol", type=float, default=0.0)
    ap.add_argument("--no-base", action="store_true", help="skip the random same-time comparison")
    a = ap.parse_args()
    basis = None
    if a.dr1bex_basis:
        import importlib.util
        spec = importlib.util.spec_from_file_location("dr1bex_check", ROOT / "scripts" / "dr1bex_check.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        basis = m.BASIS
    run(a.csv, basis, a.stop_tol, with_base=not a.no_base)


if __name__ == "__main__":
    main()
