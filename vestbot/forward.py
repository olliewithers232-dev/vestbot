"""Forward record (research queue #4, brain F55): replay every live strategy's EXACT rules on Vest's own
1m data from the day each strategy was fixed, independent of whether the paper bots were up (the cloud
copy sleeps between scheduled runs). Persists to state/forward_trades.csv (merged; Vest keeps only
~4 weeks of 1m, so old rows are kept). Compare with the backtest expectations in EXPECT.
Not covered: wick_flush (needs the live trades-stream flow), selloff_idx / tom_idx (rare; their bots log).
Run: python -m vestbot.forward
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest as B
from . import vest

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "state" / "forward_trades.csv"
START = {"cascade": "2026-12-14", "cascade_trend": "2026-12-16 03:30", "orb_eth": "2026-12-14 22:38",
         "smc": "2026-12-15 22:01", "noiseE": "2026-12-15 20:40", "noiseB": "2026-12-15 20:40",
         "noiseN": "2026-12-16 03:11"}
# backtest expectation per trade (R) or per session (% of notional at 1x)
EXPECT = {"cascade": "+0.14R/trade (F22/F54)", "cascade_trend": "+0.18R/trade (F54)",
          "orb_eth": "+0.12R/trade (F37; Dec -0.56R)", "smc": "+0.09R/trade (F49)",
          "noiseE": "+0.05..+0.15%/day (F48/F51)", "noiseB": "~0 (fails dev, tracked)",
          "noiseN": "+0.01%/session (F48)"}


def _bars(sym, days=40):
    d = vest.klines_history(sym, "1m", start_ms=int((time.time() - days * 86400) * 1000))
    d.index = pd.to_datetime(d["ts"], unit="ms", utc=True)
    return d[~d.index.duplicated()].sort_index()[["o", "h", "l", "c", "v"]]


def _closed(df, tr, max_col=None):
    """Keep trades whose exit bar is inside the data (a trade still running is not counted yet)."""
    i0 = df.index.get_indexer(tr["time"])
    return tr[(i0 + tr["bars"].to_numpy()) < len(df) - 1]


def run() -> pd.DataFrame:
    from .research_pro import noise_area, pnl, sessions
    from .research_smc2 import noise_state
    from .strats import crypto as CR
    from .strats import orb as ORB
    k = B.CLASS_COSTS["crypto"]
    rows = []
    data = {s: _bars(s) for s in ("BTC-PERP", "ETH-PERP", "NDX-USD-PERP")}
    for sym in ("BTC-PERP", "ETH-PERP"):
        df = data[sym]
        c = df["c"].to_numpy()
        sig = CR.signals_shock(df, tf=30, k=2.0, mode="cont", vol_mult=5.0)
        sig = sig[sig.side > 0]
        if len(sig):
            tr = _closed(df, B.simulate(df, sig, target_r=1.5, max_bars=960, costs=k))
            if len(tr):
                idx = df.index.get_indexer(tr.time)
                st = noise_state(df, tr.time, c[np.maximum(idx - 1, 0)], "crypto")
                for t, r, s in zip(tr.time, tr.r, st):
                    rows.append(dict(strat="cascade", sym=sym, time=t, side=1, value=r, unit="R"))
                    if s == 1:
                        rows.append(dict(strat="cascade_trend", sym=sym, time=t, side=1, value=r, unit="R"))
        days, S = sessions(df, start="00:00", n_min=1440, tz="UTC")
        if len(days):
            r, _ = pnl(noise_area(days, S, check_every=60, first_check=60), S["c"], cost=k.half_spread + k.entry_slip + k.taker)
            for d, x in zip(days, r):
                if x != 0:
                    rows.append(dict(strat="noiseE" if sym == "ETH-PERP" else "noiseB", sym=sym,
                                     time=pd.Timestamp(d, tz="UTC") + pd.Timedelta(hours=23, minutes=59), side=0,
                                     value=100 * x, unit="%/day@1x"))
    # ORB on ETH
    df = data["ETH-PERP"]
    sg = ORB.signals(df, or_min=15, mode="breakout", stop="opp")
    if len(sg):
        tr = B.simulate(df, sg, target_r=10.0, max_bars=400, costs=k, keep_cols=("max_bars",)) if "keep_cols" in B.simulate.__code__.co_varnames else B.simulate(df, sg, target_r=10.0, max_bars=400, costs=k)
        tr = _closed(df, tr)
        rows += [dict(strat="orb_eth", sym="ETH-PERP", time=t, side=s, value=r, unit="R") for t, s, r in zip(tr.time, tr.side, tr.r)]
    # NDX noise (session)
    nd = data["NDX-USD-PERP"]
    days, S = sessions(nd)
    if len(days):
        ki = B.CLASS_COSTS["index"]
        r, _ = pnl(noise_area(days, S), S["c"], cost=ki.half_spread + ki.entry_slip + ki.taker)
        for d, x in zip(days, r):
            if x != 0:
                rows.append(dict(strat="noiseN", sym="NDX-USD-PERP", time=pd.Timestamp(d).tz_localize("America/New_York").tz_convert("UTC") + pd.Timedelta(hours=6, minutes=29),
                                 side=0, value=100 * x, unit="%/session@1x"))
    # SMC breaker: hourly detection exactly as the live bot AND its lifecycle (fixed 2026-12-23): one resting
    # order or open position per coin, no new scan while busy; fill only on trade-through; cancel if the target
    # trades first or after 12 h; stop (gap -> the bar open), 3R target, 48 h limit; maker entry, taker exit.
    # Vest keeps ~4 weeks of 1m bars, so the replay cannot restart from go-live each run. state/forward_smc.json
    # keeps a per-coin cursor: everything before it is settled (rows kept as they are) and the coin was flat there.
    # Each run resumes from the cursor (fixed 2026-12-25; before, a rolling start dropped open-trade state).
    from . import smcbot as SB
    import json
    cur_path = OUT.parent / "forward_smc.json"
    cursor = json.loads(cur_path.read_text()) if cur_path.exists() else {}
    smc_first = {}
    for sym in ("BTC-PERP", "ETH-PERP"):
        df = data[sym]
        warm_ok = df.index[0] + pd.Timedelta(days=SB.WARM_DAYS)
        t0 = pd.Timestamp(cursor[sym]) if sym in cursor else max(pd.Timestamp(START["smc"], tz="UTC"), warm_ok)
        if t0 < warm_ok:
            print(f"  WARNING smc {sym}: cursor {t0} is older than the bars allow; resuming at {warm_ok} (gap not replayed)")
            t0 = warm_ok
        smc_first[sym] = t0
        O, H, L, C = (df[x].to_numpy() for x in ("o", "h", "l", "c"))
        busy_until = t0
        settled, pending = t0, False
        for h in pd.date_range(t0.ceil("h"), df.index[-1].floor("h"), freq="1h"):
            if pending:
                break
            if h >= busy_until:
                settled = h          # flat at h, and all before h is final
            if h < busy_until:
                continue
            w = df[(df.index < h) & (df.index >= h - pd.Timedelta(days=SB.WARM_DAYS))]
            found = SB.detect(w, h)
            if not found:
                continue
            o = found[0]
            side, lim, stop, tgt = o["side"], o["limit"], o["stop"], o["target"]
            i0 = int(df.index.searchsorted(h))
            fill, end = None, None
            for j in range(i0, min(i0 + SB.EXPIRE_MIN, len(df))):
                if (side > 0 and L[j] <= lim * (1 - SB.THROUGH)) or (side < 0 and H[j] >= lim * (1 + SB.THROUGH)):
                    fill = j
                    break
                if (side > 0 and H[j] >= tgt) or (side < 0 and L[j] <= tgt):
                    end = j
                    break
            if fill is None:
                if end is None and i0 + SB.EXPIRE_MIN >= len(df):
                    busy_until = df.index[-1] + pd.Timedelta(minutes=1)   # still resting at the data end
                    pending = True
                else:
                    busy_until = df.index[min(end if end is not None else i0 + SB.EXPIRE_MIN, len(df) - 1)]
                continue
            risk = abs(lim - stop)
            res = None
            for j in range(fill, min(fill + SB.HOLD_MIN, len(df))):
                if (side > 0 and L[j] <= stop) or (side < 0 and H[j] >= stop):
                    base = stop if j == fill else (min(O[j], stop) if side > 0 else max(O[j], stop))
                    px = base * (1 - side * (SB.HALF_SPREAD + SB.STOP_SLIP))
                    res = (j, (side * (px - lim) - SB.TAKER * px) / risk)
                    break
                if j > fill and ((side > 0 and H[j] >= tgt * (1 + SB.THROUGH)) or (side < 0 and L[j] <= tgt * (1 - SB.THROUGH))):
                    res = (j, side * (tgt - lim) / risk)
                    break
            if res is None:
                if fill + SB.HOLD_MIN >= len(df):
                    busy_until = df.index[-1] + pd.Timedelta(minutes=1)   # still open at the data end
                    pending = True
                    continue
                j = fill + SB.HOLD_MIN
                px = C[j] * (1 - side * SB.HALF_SPREAD)
                res = (j, (side * (px - lim) - SB.TAKER * px) / risk)
            busy_until = df.index[res[0]]
            rows.append(dict(strat="smc", sym=sym, time=df.index[fill], side=side, value=res[1], unit="R"))
        if not pending and busy_until <= df.index[-1]:
            settled = max(settled, busy_until)
        cursor[sym] = str(settled)
    cur_path.write_text(json.dumps(cursor, indent=1))
    new = pd.DataFrame(rows)
    if len(new):
        new = new[[t >= pd.Timestamp(START[s], tz="UTC") for s, t in zip(new.strat, new.time)]]
    # Freeze (fixed 2026-12-27): rolling stats shift as the oldest bars drop out of Vest's ~4-week window, so old
    # signals can move by a bar and duplicate. Rows older than 2 days before the previous run's data end (longer
    # than any hold) stay exactly as first recorded; only newer rows are (re)computed. SMC has its own cursor.
    fz_path = OUT.parent / "forward_freeze.json"
    data_end = max(d.index[-1] for d in data.values())  # crypto is 24/7; the index stops on holidays and weekends (fixed 2027-01-02)
    freeze = pd.Timestamp(json.loads(fz_path.read_text())["data_end"]) - pd.Timedelta(days=2) if fz_path.exists() else None
    if freeze is not None and len(new):
        new = new[(new.strat == "smc") | (new.time >= freeze)]
    old = pd.read_csv(OUT, parse_dates=["time"]) if OUT.exists() else pd.DataFrame()
    if len(old):
        old["time"] = pd.to_datetime(old["time"], utc=True)
        if freeze is not None:
            # in the recomputed window an old row goes only if the new run has a row for the same strategy and
            # symbol within 5 min (same trade, possibly shifted a bar); otherwise it stays, so one bad fetch cannot
            # delete good rows (2026-12-31: a short NDX fetch dropped the Dec 30 session)
            def _replaced(r):
                if r.strat == "smc" or r.time < freeze or not len(new):
                    return False
                m = new[(new.strat == r.strat) & (new.sym == r.sym)]
                return bool(len(m)) and bool(((m.time - r.time).abs() <= pd.Timedelta(minutes=5)).any())
            old = old[[not _replaced(r) for r in old.itertuples()]]
        # SMC rows inside the window just replayed are replaced (the replay method changed on 2026-12-23)
        for sym, first in smc_first.items():
            old = old[~((old.strat == "smc") & (old.sym == sym) & (old.time >= first))]
    allr = pd.concat([old, new]) if len(old) else new
    if len(allr):
        allr["time"] = pd.to_datetime(allr["time"], utc=True)
        allr = allr.drop_duplicates(["strat", "sym", "time"], keep="last").sort_values("time")
        OUT.parent.mkdir(exist_ok=True)
        allr.to_csv(OUT, index=False)
    fz_path.write_text(json.dumps({"data_end": str(data_end)}))
    return allr


def summary(allr: pd.DataFrame) -> str:
    lines = [f"Forward record since go-live (Vest's own prices; {OUT.name}):"]
    for s in START:
        g = allr[allr.strat == s] if len(allr) else allr
        if not len(g):
            lines.append(f"  {s:14s} n=0    (since {START[s]}) | expected {EXPECT[s]}")
            continue
        lines.append(f"  {s:14s} n={len(g):<4d} mean {g.value.mean():+.3f} {g.unit.iloc[0]:13s} sum {g.value.sum():+.2f} "
                     f"| expected {EXPECT[s]}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summary(run()))
