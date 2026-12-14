"""Sync Vest 1m history for ALL markets in vest.markets() into data/vest/<SYM>_1m.parquet.

Rate-limited to ~100 requests/min (the live paper bots share Vest's ~200/min budget).
Usage: python scripts/sync_all_vest.py [--start 2026-10-01] [--rpm 100]
Vest keeps ~4 weeks of 1m bars, so start dates further back just return what exists.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vestbot import vest  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--start", default="2026-10-01")
ap.add_argument("--rpm", type=float, default=100)
ap.add_argument("--only", nargs="*")
a = ap.parse_args()

_orig = vest._get
_gap = 60.0 / a.rpm
_t = [0.0]


def _slow_get(path, **params):
    w = _gap - (time.time() - _t[0])
    if w > 0:
        time.sleep(w)
    _t[0] = time.time()
    return _orig(path, **params)


vest._get = _slow_get
syms = a.only or list(vest.markets()["symbol"])
# crypto + main markets first
pri = ["BTC-PERP", "ETH-PERP", "NDX-USD-PERP", "SPX-USD-PERP", "GC-PERP"]
syms = [s for s in pri if s in syms] + [s for s in syms if s not in pri]
for s in syms:
    t0 = time.time()
    try:
        p = vest.sync(s, "1m", start=a.start)
        df = vest.load(s)
        print(f"{s} {len(df)} {df.index.min()} {df.index.max()} {time.time()-t0:.0f}s", flush=True)
    except Exception as e:  # keep going
        print(f"{s} ERROR {e!r}", flush=True)
print("DONE", flush=True)
