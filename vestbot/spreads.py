"""Record Vest order-book spreads and depth from the public websocket.

Writes one row per book update (throttled to 1/s per symbol) to data/vest/spreads.csv:
time, symbol, bid, ask, spread_bp, and the cost (bp from mid) of a market order of
$10k / $50k notional walking the book on each side.
"""
from __future__ import annotations

import asyncio
import csv
import sys
import time
from pathlib import Path

from . import vest

PRIORITY = ["SPX-USD-PERP", "NDX-USD-PERP", "YM-USD-PERP", "RTY-USD-PERP", "GC-PERP", "SI-PERP",
            "CL-PERP", "EUR-USD-PERP", "GBP-USD-PERP", "JPY-USD-PERP", "BTC-PERP", "ETH-PERP",
            "SOL-PERP", "HYPE-PERP", "NVDA-USD-PERP", "TSLA-USD-PERP"]
OUT = vest.VDATA / "spreads.csv"


def _walk(levels, notional):
    """Average fill price for `notional` USD walking the given levels [[px, qty], ...]."""
    left, cost, qty = notional, 0.0, 0.0
    for px, q in levels:
        px, q = float(px), float(q)
        take = min(left, px * q)
        cost += take
        qty += take / px
        left -= take
        if left <= 1e-9:
            return cost / qty
    return None  # not enough depth


def record(seconds: float, symbols=PRIORITY):
    vest.VDATA.mkdir(parents=True, exist_ok=True)
    new = not OUT.exists()
    f = open(OUT, "a", newline="")
    w = csv.writer(f)
    if new:
        w.writerow(["time", "symbol", "bid", "ask", "spread_bp", "buy10k_bp", "sell10k_bp",
                    "buy50k_bp", "sell50k_bp"])
    last = {}

    def on(ch, d, ts):
        sym = ch.split("@")[0]
        if not d.get("bids") or not d.get("asks"):
            return
        now = time.time()
        if now - last.get(sym, 0) < 1:
            return
        last[sym] = now
        bid, ask = float(d["bids"][0][0]), float(d["asks"][0][0])
        mid = (bid + ask) / 2
        row = [int(ts or now * 1000), sym, bid, ask, round(1e4 * (ask - bid) / mid, 3)]
        for n in (10_000, 50_000):
            b = _walk(d["asks"], n); s = _walk(d["bids"], n)
            row += [round(1e4 * (b - mid) / mid, 3) if b else "", round(1e4 * (mid - s) / mid, 3) if s else ""]
        w.writerow(row)
        f.flush()

    asyncio.run(vest.stream([f"{s}@depth" for s in symbols], on, stop_after=seconds))
    f.close()


if __name__ == "__main__":
    record(float(sys.argv[1]) if len(sys.argv) > 1 else 600)
