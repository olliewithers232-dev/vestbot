"""OKX public 1m candles (history-candles, paged backwards 100 at a time, ~10 req/s limit).
Used for HYPE history (Vest lists HYPE-PERP; Binance has no HYPE history in our cache).
Saves data/<NAME>_1m.parquet in the same format as data.py (ts,o,h,l,c,v) so data.load() works.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
URL = "https://www.okx.com/api/v5/market/history-candles"


def download(inst="HYPE-USDT-SWAP", name="HYPEUSDT", start="2025-01-01", end=None):
    s = requests.Session()
    start_ms = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    after = int(pd.Timestamp(end, tz="UTC").timestamp() * 1000) if end else int(time.time() * 1000)
    rows, n = [], 0
    while True:
        for attempt in range(6):
            try:
                j = s.get(URL, params={"instId": inst, "bar": "1m", "after": after, "limit": 100}, timeout=20).json()
                if j.get("code") == "0":
                    break
            except requests.RequestException:
                pass
            time.sleep(1 + attempt)
        data = j.get("data", [])
        if not data:
            break
        rows += [(int(d[0]), float(d[1]), float(d[2]), float(d[3]), float(d[4]), float(d[6])) for d in data]
        after = int(data[-1][0])
        n += 1
        if n % 500 == 0:
            print(name, pd.to_datetime(after, unit="ms"), len(rows), flush=True)
        if after <= start_ms:
            break
        time.sleep(0.11)
    df = pd.DataFrame(rows, columns=["ts", "o", "h", "l", "c", "v"]).drop_duplicates("ts").sort_values("ts")
    df = df[df.ts >= start_ms].reset_index(drop=True)
    out = ROOT / "data" / f"{name}_1m.parquet"
    df.to_parquet(out, index=False)
    print("saved", out, len(df), pd.to_datetime(df.ts.min(), unit="ms"), "->", pd.to_datetime(df.ts.max(), unit="ms"), flush=True)


if __name__ == "__main__":
    download(*sys.argv[1:3]) if len(sys.argv) > 2 else download()
