"""Record Vest ORDER FLOW (public): every trade (price, qty, aggressor side) and a top-of-book
snapshot each second, for order-flow / absorption research on Vest's own book.

Output (one file per symbol per UTC day, appended):
  data/flow/<SYM>_<YYYY-MM-DD>_trades.csv : ts_ms, price, qty, side(buy/sell = aggressor)
  data/flow/<SYM>_<YYYY-MM-DD>_book.csv   : ts_ms, bid1, bidq1..bid5,bidq5, ask1, askq1..ask5,askq5
Run:  python -m vestbot.flow NDX-USD-PERP SPX-USD-PERP   (runs until killed; reconnects)
"""
from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

from . import vest

OUT = vest.ROOT / "data" / "flow"


def _file(sym, kind):
    day = time.strftime("%Y-%m-%d", time.gmtime())
    p = OUT / f"{sym}_{day}_{kind}.csv"
    new = not p.exists()
    f = open(p, "a")
    if new:
        if kind == "trades":
            f.write("ts_ms,price,qty,side\n")
        else:
            cols = ["ts_ms"] + [f"{s}{k}{i}" for i in range(1, 6) for s in ("bid", "ask") for k in ("", "q")]
            f.write(",".join(cols) + "\n")
    return f


def run(symbols):
    OUT.mkdir(parents=True, exist_ok=True)
    last_book = {}
    seen = {}

    def on(ch, d, ts):
        sym, kind = ch.split("@", 1)
        if kind.startswith("trades"):
            items = d if isinstance(d, list) else d.get("trades", [d])
            with _file(sym, "trades") as f:
                for t in items:
                    tid = t.get("id")
                    if tid is not None:
                        if tid in seen.setdefault(sym, set()):
                            continue
                        seen[sym].add(tid)
                        if len(seen[sym]) > 50000:
                            seen[sym].clear()
                    f.write(f'{t.get("time", ts)},{t.get("price")},{t.get("qty")},{t.get("side")}\n')
        elif kind == "depth":
            now = time.time()
            if now - last_book.get(sym, 0) < 1 or not d.get("bids") or not d.get("asks"):
                return
            last_book[sym] = now
            row = [str(ts or int(now * 1000))]
            for i in range(5):
                b = d["bids"][i] if i < len(d["bids"]) else ["", ""]
                a = d["asks"][i] if i < len(d["asks"]) else ["", ""]
                row += [str(b[0]), str(b[1]), str(a[0]), str(a[1])]
            with _file(sym, "book") as f:
                f.write(",".join(row) + "\n")

    chans = [f"{s}@trades_batch" for s in symbols] + [f"{s}@depth" for s in symbols]
    backoff = 2
    while True:
        try:
            asyncio.run(vest.stream(chans, on))
        except Exception as e:  # reconnect forever
            print(time.strftime("%H:%M:%S"), "ws error, reconnecting:", repr(e)[:120], flush=True)
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)


if __name__ == "__main__":
    run(sys.argv[1:] or ["NDX-USD-PERP", "SPX-USD-PERP"])
