"""Outage catch-up: replay the 1m bars missed while the supervisor was down through each bot's own
strategy code (the same classes the live paper engine uses) and report any signal that would have
fired. Used by scripts/supervisor.py at start-up (alerts "MISSED <bot>: ..."); also runnable by hand:

    python -m vestbot.catchup --since "2026-12-15 09:30"        (UTC; until = now)

The wick_flush bot cannot be replayed: it needs the per-minute taker flow that only the live bot
records. Vest keeps ~4 weeks of 1m bars, so gaps are capped at 3 days.
"""
from __future__ import annotations

import argparse
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
MAX_GAP_S = 3 * 86400


def make_strategy(name: str):
    from . import paper as P
    if name == "cascade_fast":
        return P.CascadeStrategy(k=2.0, tf=30, vol_mult=5.0, long_only=True), 10
    if name == "cascade_aggr":
        return P.CascadeStrategy(k=2.0, tf=30, vol_mult=3.0, long_only=True), 10
    if name == "cascade_trend":
        return P.CascadeStrategy(k=2.0, tf=30, vol_mult=5.0, long_only=True, trend_filter=True), 16
    if name == "cascade":
        return P.CascadeStrategy(k=2.5, tf=60, vol_mult=5.0, long_only=True), 10
    if name == "selloff":
        return P.SelloffStrategy(), 16
    if name == "tom":
        return P.TomStrategy(), 16
    if name == "orb15":
        return P.OrbStrategy(or_min=15), 2
    return None, 0


def _bars(sym: str, start_ms: int, end_ms: int) -> pd.DataFrame:
    from . import vest
    df = vest.klines_history(sym, "1m", start_ms=start_ms, end_ms=end_ms)
    df.index = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df = df[~df.index.duplicated()].sort_index()
    return df[["o", "h", "l", "c", "v"]]


def replay(bots: list[dict], since_s: float, until_s: float | None = None,
           default_syms=("BTC-PERP", "ETH-PERP")) -> list[str]:
    """Returns one line per signal the bots would have taken in (since_s, until_s]."""
    until_s = until_s or time.time()
    since_s = max(since_s, until_s - MAX_GAP_S)
    t0 = pd.Timestamp(int(since_s), unit="s", tz="UTC").floor("min").as_unit("ns")
    out: list[str] = []
    cache: dict[tuple[str, int], pd.DataFrame] = {}
    for bot in bots:
        if bot.get("module") == "vestbot.smcbot":
            from .smcbot import SYMS as SS, WARM_DAYS, detect
            # one position per coin, as the bot (fixed 2026-12-30): no alert while an earlier trade on the coin is open,
            # and only the first setup of an hour (the one the bot would use)
            import sqlite3
            busy = {}
            try:
                con = sqlite3.connect(str(ROOT / "data" / "paper_smc.db"), timeout=10)
                for sym_, op in con.execute("SELECT symbol, MIN(opened_ms) FROM trades WHERE status='open' GROUP BY symbol"):
                    busy[sym_] = pd.Timestamp(op, unit="ms", tz="UTC")
                con.close()
            except Exception:
                pass
            for sym in SS:
                df = _bars(sym, int((since_s - WARM_DAYS * 86400) * 1000), int(until_s * 1000))
                for h in pd.date_range(pd.Timestamp(since_s, unit="s", tz="UTC").ceil("h"),
                                       pd.Timestamp(until_s, unit="s", tz="UTC").floor("h"), freq="1h"):
                    if sym in busy and busy[sym] < h:
                        continue
                    w = df[(df.index < h) & (df.index >= h - pd.Timedelta(days=WARM_DAYS))]
                    for o in detect(w, h)[:1]:
                        out.append(f"{bot['name']} {sym} LIMIT {'BUY' if o['side'] > 0 else 'SELL'} @ {o['limit']:,.2f} "
                                   f"at {h:%m-%d %H:%M} UTC stop {o['stop']:,.2f} tp {o['target']:,.2f} | {o['reason']}")
            continue
        if bot.get("module") == "vestbot.noisebot":
            out += _noise(bot, since_s, until_s)
            continue
        if bot.get("module"):
            continue  # wick_flush: needs live flow
        args = bot.get("args", [])
        name = args[args.index("--strategy") + 1] if "--strategy" in args else ""
        for sym in bot.get("syms", default_syms):
            strat, days = make_strategy(name)
            if strat is None:
                continue
            key = (sym, days)
            if key not in cache:
                cache[key] = _bars(sym, int((since_s - days * 86400) * 1000), int(until_s * 1000))
                time.sleep(1)  # stay far below Vest's ~200 requests/min
            df = cache[key]
            first = int(df.index.searchsorted(t0, side="right"))
            for i in range(max(first, 1), len(df)):
                for s in strat.on_bar(sym, df.iloc[: i + 1]):
                    if s.side < 0 and name.startswith("cascade"):
                        continue
                    t = df.index[i]
                    out.append(f"{bot['name']} {sym} {'BUY' if s.side > 0 else 'SELL'} at bar {t:%m-%d %H:%M} UTC "
                               f"~{float(df['c'].iloc[i]):,.2f} stop {float(s.stop):,.2f} | {s.reason}")
    return out


def _noise(bot, since_s, until_s) -> list[str]:
    """Replay the noise-area decisions (same code as the backtest, verified identical to the live bot)
    and report every position change at a check time inside the gap."""
    import numpy as np
    from .noisebot import PROFILES, LOOKBACK
    from .research_pro import noise_area, sessions
    args = bot.get("args", [])
    prof = PROFILES[args[args.index("--profile") + 1] if "--profile" in args else "crypto"]
    SYMS, CHECK, FIRST = prof["syms"], prof["check"], prof["first"]
    start = f"{prof['start'] // 60:02d}:{prof['start'] % 60:02d}"
    out = []
    if prof["n"] != 1440:  # session profile (NDX): replay complete sessions only
        for sym in SYMS:
            df = _bars(sym, int((since_s - prof["warm_days"] * 86400) * 1000), int(until_s * 1000))
            days, S = sessions(df, start=start, n_min=prof["n"], tz=prof["tz"])
            if not len(days):
                continue
            pos = noise_area(days, S, check_every=CHECK, first_check=FIRST)
            for di, day in enumerate(days):
                prev = 0
                for t in range(FIRST, prof["n"] - 1, CHECK):
                    p = int(pos[di, t])
                    ts = (pd.Timestamp(day).tz_localize(prof["tz"]) + pd.Timedelta(minutes=prof["start"] + t + 1)).tz_convert("UTC")
                    if p != prev and since_s < ts.timestamp() <= until_s:
                        what = {1: "LONG", -1: "SHORT", 0: "FLAT"}[p]
                        out.append(f"{bot['name']} {sym} -> {what} at {ts:%m-%d %H:%M} UTC ~{S['c'][di, t]:,.2f} (noise-area check)")
                    prev = p
        return out
    for sym in SYMS:
        df = _bars(sym, int((since_s - (LOOKBACK + 2) * 86400) * 1000), int(until_s * 1000))
        days, S = sessions(df, start="00:00", n_min=1440, tz="UTC")
        if not len(days):
            continue
        pos = noise_area(days, S, check_every=CHECK, first_check=FIRST)
        prev = 0
        for di, day in enumerate(days):
            for t in range(FIRST, 1440, CHECK):
                p = int(pos[di, t])
                ts = pd.Timestamp(day, tz="UTC") + pd.Timedelta(minutes=t + 1)  # decided at that bar's close
                if p != prev and since_s < ts.timestamp() <= until_s:
                    what = {1: "LONG", -1: "SHORT", 0: "FLAT"}[p]
                    out.append(f"{bot['name']} {sym} -> {what} at {ts:%m-%d %H:%M} UTC ~{S['c'][di, t]:,.2f} (noise-area check)")
                prev = p
            prev = 0  # flat at the day end
        # today's day is incomplete -> sessions() drops it; replay it separately
        today = df[df.index >= df.index[-1].floor("D")]
        if len(today) and len(today) < 1440 * 0.9:
            full = pd.concat([df[df.index < today.index[0]], today.reindex(pd.date_range(today.index[0], periods=1440, freq="1min"))])
            full = full.ffill()
            d2, S2 = sessions(full, start="00:00", n_min=1440, tz="UTC")
            if len(d2) and d2[-1] == today.index[0].tz_localize(None):
                p2 = noise_area(d2, S2, check_every=CHECK, first_check=FIRST)
                last_t = int((today.index[-1] - today.index[0]).total_seconds() // 60)
                prev = 0
                for t in range(FIRST, min(last_t, 1439), CHECK):
                    p = int(p2[-1, t])
                    ts = today.index[0] + pd.Timedelta(minutes=t + 1)
                    if p != prev and since_s < ts.timestamp() <= until_s:
                        what = {1: "LONG", -1: "SHORT", 0: "FLAT"}[p]
                        out.append(f"{bot['name']} {sym} -> {what} at {ts:%m-%d %H:%M} UTC ~{S2['c'][-1, t]:,.2f} (noise-area check)")
                    prev = p
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True, help="UTC time, e.g. '2026-12-15 09:30'")
    ap.add_argument("--until", default=None)
    a = ap.parse_args()
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("sup", Path(__file__).resolve().parent.parent / "scripts" / "supervisor.py")
    sup = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sup)
    since = pd.Timestamp(a.since, tz="UTC").timestamp()
    until = pd.Timestamp(a.until, tz="UTC").timestamp() if a.until else None
    lines = replay(sup.BOTS, since, until, sup.SYMS)
    print("\n".join(lines) if lines else "no missed signals")


if __name__ == "__main__":
    main()
