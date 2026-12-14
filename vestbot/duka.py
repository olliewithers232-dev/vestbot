"""Dukascopy 1m BID candles: long history for index / metal / energy / FX analogues of Vest perps.

Vest's own API keeps only ~2-4 weeks of 1m history, so strategy research uses these as a
proxy. Their quotes track the underlying index the way Vest's market maker does.
File: datafeed.dukascopy.com/datafeed/<INST>/<YYYY>/<MM 0-based>/<DD>/BID_candles_min_1.bi5
Record (24 bytes, big-endian): sec_offset, open, close, low, high (int32 scaled), volume (f32).
The feed is flaky from this container, so retries with backoff are built in.
"""
from __future__ import annotations

import lzma
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
DDIR = ROOT / "data" / "duka"
URL = "https://datafeed.dukascopy.com/datafeed/{i}/{y}/{m:02d}/{d:02d}/BID_candles_min_1.bi5"

# Dukascopy instrument -> (price scale, Vest API symbol it proxies)
INSTRUMENTS = {
    "USA500IDXUSD": (1e3, "SPX-USD-PERP"),
    "USATECHIDXUSD": (1e3, "NDX-USD-PERP"),
    "USA30IDXUSD": (1e3, "YM-USD-PERP"),
    "USSC2000IDXUSD": (1e3, "RTY-USD-PERP"),
    "XAUUSD": (1e3, "GC-PERP"),
    "XAGUSD": (1e3, "SI-PERP"),
    "LIGHTCMDUSD": (1e3, "CL-PERP"),
    "EURUSD": (1e5, "EUR-USD-PERP"),
    "GBPUSD": (1e5, "GBP-USD-PERP"),
    "USDJPY": (1e3, "JPY-USD-PERP"),  # inverse of Vest's JPY-USD
}
_S = requests.Session()


def _get(url: str) -> bytes | None:
    for i in range(12):
        try:
            r = _S.get(url, timeout=25)
            if r.status_code == 200:
                return r.content
            if r.status_code == 404:
                return None
        except requests.RequestException:
            pass
        time.sleep(min(1 + i, 8))
    return b"FAIL"


def _day(inst: str, day: pd.Timestamp, scale: float) -> pd.DataFrame | None:
    b = _get(URL.format(i=inst, y=day.year, m=day.month - 1, d=day.day))
    if b == b"FAIL":
        return "FAIL"
    if not b:
        return None
    raw = lzma.decompress(b)
    n = len(raw) // 24
    if n == 0:
        return None
    a = np.frombuffer(raw[: n * 24], dtype=np.dtype([("t", ">i4"), ("o", ">i4"), ("c", ">i4"),
                                                      ("l", ">i4"), ("h", ">i4"), ("v", ">f4")]))
    base = int(day.timestamp() * 1000)
    df = pd.DataFrame({"ts": base + a["t"].astype(np.int64) * 1000,
                       "o": a["o"] / scale, "h": a["h"] / scale, "l": a["l"] / scale,
                       "c": a["c"] / scale, "v": a["v"].astype(np.float64)})
    # drop closed-market filler (flat, zero-volume)
    return df[~((df.v == 0) & (df.o == df.c) & (df.h == df.l))]


def download(inst: str, start="2025-01-01", end=None, threads=8) -> Path:
    scale = INSTRUMENTS[inst][0]
    end = end or (pd.Timestamp.now('UTC').normalize() - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    days = [d for d in pd.date_range(start, end, freq="D", tz="UTC") if d.dayofweek != 5]  # skip Saturdays
    DDIR.mkdir(parents=True, exist_ok=True)
    path = DDIR / f"{inst}_1m.parquet"
    have = set()
    old = None
    if path.exists():
        old = pd.read_parquet(path)
        have = set(pd.to_datetime(old.ts, unit="ms", utc=True).dt.normalize().unique())
    todo = [d for d in days if d not in have]
    parts = []
    for attempt in range(4):  # failed days are retried in later passes
        with ThreadPoolExecutor(threads) as ex:
            res = list(ex.map(lambda d: _day(inst, d, scale), todo))
        parts += [p for p in res if isinstance(p, pd.DataFrame) and len(p)]
        todo = [d for d, p in zip(todo, res) if isinstance(p, str)]
        if not todo:
            break
        time.sleep(20)
    if todo:
        print(inst, "missing days:", len(todo), flush=True)
    if old is not None:
        parts.append(old)
    df = pd.concat(parts).sort_values("ts").drop_duplicates("ts").reset_index(drop=True)
    df.to_parquet(path, index=False)
    return path


def load(inst: str) -> pd.DataFrame:
    df = pd.read_parquet(DDIR / f"{inst}_1m.parquet")
    df.index = pd.to_datetime(df["ts"], unit="ms", utc=True)
    return df


if __name__ == "__main__":
    for inst in (sys.argv[1:] or list(INSTRUMENTS)):
        t = time.time()
        try:
            p = download(inst)
            d = load(inst)
            print(inst, len(d), d.index[0], d.index[-1], f"{time.time()-t:.0f}s", flush=True)
        except Exception as e:
            print(inst, "FAIL", e, flush=True)
