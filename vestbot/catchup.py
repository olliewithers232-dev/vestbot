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

import pandas as pd

MAX_GAP_S = 3 * 86400


def make_strategy(name: str):
    from . import paper as P
    if name == "cascade_fast":
        return P.CascadeStrategy(k=2.0, tf=30, vol_mult=5.0, long_only=True), 10
    if name == "cascade_aggr":
        return P.CascadeStrategy(k=2.0, tf=30, vol_mult=3.0, long_only=True), 10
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
