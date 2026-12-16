"""Trade forensics (brain F58): replay a trader's shown trades on real 1-minute data and find what is
distinctive about his entries.

Input CSV (e.g. brain/dr1bex_trades.csv) columns, flexible names:
  instrument, trade_date, entry_time, time_zone, direction, entry_price, stop_price, target_price,
  exit_price, exit_time, result_claimed, story
For each trade:
  1 locate   map the instrument to our data (NQ/MNQ/US100 -> NDX, ES/MES/US500 -> SPX, BTC, ETH), take
             the minute at entry_time (time zone converted). Futures vs cash-index basis is handled by
             working in % from the entry: stop% / target% are applied to our series.
  2 check    how far the claimed entry is from our price at that minute (crypto: should be close; NQ vs
             NDX: a basis offset is normal), and whether price actually traded there within +-5 min
  3 replay   which of stop / target was hit first with our fill model, R achieved vs claimed
  4 context  ~25 features at the entry minute: session/killzone, prior move z-scores, the day's noise
             state, distance to previous-day high/low, Asia/London range high/low (in ATR), whether a
             level was swept in the prior 60 min, VWAP distance, volume surge, volatility state
  5 compare  each feature's percentile vs random minutes at the same time of day (base rate), so the
             output says e.g. "his longs come 1.8 sigma below VWAP right after a sweep of the Asia low"
Run: python -m vestbot.trade_forensics path/to/trades.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from vestbot import backtest as B
from vestbot import duka, flowdata

ROOT = Path(__file__).resolve().parent.parent
MAP = {"NQ": ("index", "USATECHIDXUSD"), "MNQ": ("index", "USATECHIDXUSD"), "US100": ("index", "USATECHIDXUSD"),
       "NAS100": ("index", "USATECHIDXUSD"), "NDX": ("index", "USATECHIDXUSD"),
       "ES": ("index", "USA500IDXUSD"), "MES": ("index", "USA500IDXUSD"), "US500": ("index", "USA500IDXUSD"),
       "SPX": ("index", "USA500IDXUSD"), "SP500": ("index", "USA500IDXUSD"),
       "BTC": ("crypto", "BTCUSDT"), "BTCUSD": ("crypto", "BTCUSDT"), "BTCUSDT": ("crypto", "BTCUSDT"),
       "ETH": ("crypto", "ETHUSDT"), "ETHUSD": ("crypto", "ETHUSDT"), "ETHUSDT": ("crypto", "ETHUSDT")}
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


def context(df: pd.DataFrame, t: pd.Timestamp, side: int) -> dict:
    """Features at the entry minute t (data <= t only). Distances in 1h-sigma units unless noted."""
    i = int(df.index.searchsorted(t, side="right")) - 1
    w = df.iloc[max(0, i - 15 * 1440): i + 1]
    c = w["c"]
    lr = np.log(c).diff()
    sd = lr.iloc[-1440:].std()
    s1h = c.iloc[-1] * sd * np.sqrt(60)
    px = c.iloc[-1]
    ny = t.tz_convert("America/New_York")
    hm = ny.hour * 60 + ny.minute
    out = {"ny_time": f"{ny:%H:%M}", "killzone": ("asia" if hm >= 1200 or hm < 120 else "london" if hm < 300 else
                                                   "pre-ny" if hm < 510 else "ny_am" if hm < 660 else
                                                   "lunch" if hm < 810 else "ny_pm" if hm < 960 else "after")}
    for k in (5, 15, 60, 240):
        out[f"move{k}_z"] = np.log(px / c.iloc[-1 - k]) / (sd * np.sqrt(k))
    day0 = t.floor("D")
    today = w[w.index >= day0]
    prev = w[(w.index >= day0 - pd.Timedelta(days=1)) & (w.index < day0)]
    asia = today[(today.index.hour < 6)]
    london = today[(today.index.hour >= 7) & (today.index.hour < 12)]
    tp = (today["h"] + today["l"] + today["c"]) / 3
    vw = (tp * today["v"].clip(lower=1e-9)).sum() / today["v"].clip(lower=1e-9).sum() if len(today) else np.nan
    out["vwap_dist"] = (px - vw) / s1h
    last60 = w.iloc[-61:-1]
    for name, lvl_hi, lvl_lo in (("pd", prev["h"].max() if len(prev) else np.nan, prev["l"].min() if len(prev) else np.nan),
                                 ("asia", asia["h"].max() if len(asia) else np.nan, asia["l"].min() if len(asia) else np.nan),
                                 ("london", london["h"].max() if len(london) and t.hour >= 12 else np.nan,
                                  london["l"].min() if len(london) and t.hour >= 12 else np.nan)):
        out[f"to_{name}_low"] = (px - lvl_lo) / s1h
        out[f"to_{name}_high"] = (lvl_hi - px) / s1h
        out[f"swept_{name}_low_60m"] = bool(np.isfinite(lvl_lo) and last60["l"].min() < lvl_lo <= px)
        out[f"swept_{name}_high_60m"] = bool(np.isfinite(lvl_hi) and last60["h"].max() > lvl_hi >= px)
    out["volsurge"] = w["v"].iloc[-60:].sum() / (w["v"].rolling(60).sum().iloc[-7 * 1440:].median() or np.nan)
    out["vol_state"] = lr.iloc[-60:].std() / sd
    rng = w.iloc[-1440:]
    out["rng24_pos"] = (px - rng["l"].min()) / (rng["h"].max() - rng["l"].min())
    out["side"] = side
    return out


def replay(df, t, side, entry_pct_stop, entry_pct_tgt, cls, hold_min=1440):
    k = B.CLASS_COSTS[cls]
    i = int(df.index.searchsorted(t, side="right")) - 1
    e = df["c"].iloc[i]
    stop = e * (1 - side * entry_pct_stop) if np.isfinite(entry_pct_stop) else np.nan
    tgt = e * (1 + side * entry_pct_tgt) if np.isfinite(entry_pct_tgt) else np.nan
    h, l, c = df["h"].to_numpy(), df["l"].to_numpy(), df["c"].to_numpy()
    for j in range(i + 1, min(i + hold_min, len(df))):
        if np.isfinite(stop) and ((side > 0 and l[j] <= stop) or (side < 0 and h[j] >= stop)):
            px = stop * (1 - side * (k.half_spread + k.stop_slip))
            return "stop", df.index[j], (side * (px - e) - 2 * k.taker * e) / abs(e - stop)
        if np.isfinite(tgt) and ((side > 0 and h[j] >= tgt) or (side < 0 and l[j] <= tgt)):
            return "target", df.index[j], (side * (tgt - e) - k.taker * e) / abs(e - stop) if np.isfinite(stop) else np.nan
    j = min(i + hold_min, len(df) - 1)
    return "time", df.index[j], (side * (c[j] - e)) / abs(e - stop) if np.isfinite(stop) else np.nan


def base_rates(df, cls, ny_minutes, n=1500, seed=0):
    """Random minutes at the same NY times of day: the reference distribution for each feature."""
    rng = np.random.default_rng(seed)
    ny = df.index.tz_convert("America/New_York")
    hm = ny.hour * 60 + ny.minute
    ok = np.isin(hm, list(ny_minutes)) & (np.arange(len(df)) > 16 * 1440)
    cand = np.where(ok)[0]
    pick = rng.choice(cand, size=min(n, len(cand)), replace=False)
    rows = []
    for i in pick:
        for side in (1, -1):
            rows.append(context(df, df.index[i], side))
    return pd.DataFrame(rows)


def run(csv: str):
    T = pd.read_csv(csv)
    T.columns = [c.strip().lower() for c in T.columns]
    res = []
    for r in T.itertuples():
        key = inst_key(getattr(r, "instrument", ""))
        if key is None:
            res.append(dict(row=r.Index, status=f"unknown instrument {getattr(r, 'instrument', '')}"))
            continue
        cls, sym = MAP[key]
        tz = str(getattr(r, "time_zone", "UTC") or "UTC")
        tz = {"london": "Europe/London", "uk": "Europe/London", "ny": "America/New_York", "est": "America/New_York",
              "et": "America/New_York", "utc": "UTC", "gmt": "UTC", "unknown": "UTC"}.get(tz.lower(), tz)
        t = pd.Timestamp(f"{r.trade_date} {r.entry_time}").tz_localize(tz).tz_convert("UTC")
        df = data(sym, cls)
        if t < df.index[0] + pd.Timedelta(days=16) or t > df.index[-1]:
            res.append(dict(row=r.Index, status=f"outside data ({df.index[0]:%Y-%m-%d}..{df.index[-1]:%Y-%m-%d})"))
            continue
        side = 1 if str(r.direction).lower().startswith(("l", "b")) else -1
        ep = float(r.entry_price)
        sp = float(getattr(r, "stop_price", np.nan)) if pd.notna(getattr(r, "stop_price", np.nan)) else np.nan
        tp = float(getattr(r, "target_price", np.nan)) if pd.notna(getattr(r, "target_price", np.nan)) else np.nan
        i = int(df.index.searchsorted(t, side="right")) - 1
        ours = df["c"].iloc[i]
        near = df.iloc[max(0, i - 5): i + 6]
        traded = bool(near["l"].min() <= ep <= near["h"].max())
        out, t_out, r_ours = replay(df, t, side, abs(ep - sp) / ep if np.isfinite(sp) else np.nan,
                                    abs(tp - ep) / ep if np.isfinite(tp) else np.nan, cls)
        ctx = context(df, t, side)
        ctx.pop("side", None)
        res.append(dict(row=r.Index, instrument=key, time_utc=f"{t:%Y-%m-%d %H:%M}", side=side, claimed_entry=ep,
                        our_price=round(ours, 2), basis_pct=round(100 * (ep / ours - 1), 3), traded_within_5m=traded,
                        replay=out, replay_time=f"{t_out:%m-%d %H:%M}", replay_R=round(r_ours, 2) if np.isfinite(r_ours) else None,
                        claimed=getattr(r, "result_claimed", None), **ctx, status="ok"))
    R = pd.DataFrame(res)
    pd.set_option("display.width", 220)
    print(R.T.to_string())
    ok = R[R.status == "ok"]
    if len(ok):
        mins = set()
        for s in ok.ny_time:
            hh, mm = map(int, s.split(":"))
            for d in range(-30, 31):
                mins.add((hh * 60 + mm + d) % 1440)
        first = ok.iloc[0]
        cls, sym = MAP[first.instrument]
        base = base_rates(data(sym, cls), cls, mins)
        print(f"\nDISTINCTIVENESS vs {len(base)} random entries at the same NY times (percentile of his value):")
        num = [c for c in base.columns if base[c].dtype.kind == "f" and c != "side"]
        flags = [c for c in base.columns if base[c].dtype.kind == "b"]
        for _, tr in ok.iterrows():
            b = base[base.side == tr.side]
            pct = {c: round(100 * (b[c] < tr[c]).mean()) for c in num if pd.notna(tr[c])}
            extreme = {c: v for c, v in pct.items() if v <= 10 or v >= 90}
            on = {c: f"his=True, random={100 * b[c].mean():.0f}%" for c in flags if bool(tr[c])}
            print(f"  trade {tr.row} {tr.time_utc} {'LONG' if tr.side > 0 else 'SHORT'}: extreme features {extreme} | flags {on}")
    return R


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "brain" / "dr1bex_trades.csv"))
