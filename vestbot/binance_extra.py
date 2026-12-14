"""Binance USD-M futures extras from data.binance.vision (reachable from the container):
- metrics (5-min): open interest, top-trader and global long/short ratios, taker buy/sell volume ratio
- funding rate (8-hourly)
Saved as data/<SYM>_metrics.parquet and data/<SYM>_funding.parquet (UTC time index on load).
"""
from __future__ import annotations

import io
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data"
BASE = "https://data.binance.vision/data/futures/um"
_S = requests.Session()


def _zip_csv(url: str) -> pd.DataFrame | None:
    for _ in range(4):
        try:
            r = _S.get(url, timeout=60)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                return pd.read_csv(z.open(z.namelist()[0]))
        except (requests.RequestException, zipfile.BadZipFile):
            continue
    return None


def download(sym: str, start="2025-01-01", end="2026-11-30"):
    days = pd.date_range(start, end, freq="D")
    with ThreadPoolExecutor(8) as ex:
        parts = list(ex.map(lambda d: _zip_csv(
            f"{BASE}/daily/metrics/{sym}/{sym}-metrics-{d:%Y-%m-%d}.zip"), days))
    m = pd.concat([p for p in parts if p is not None and len(p)])
    m["time"] = pd.to_datetime(m["create_time"], utc=True)
    m = m.drop(columns=["create_time", "symbol"]).drop_duplicates("time").sort_values("time")
    m.to_parquet(D / f"{sym}_metrics.parquet", index=False)
    months = pd.period_range(start, end, freq="M")
    with ThreadPoolExecutor(6) as ex:
        fparts = list(ex.map(lambda p: _zip_csv(
            f"{BASE}/monthly/fundingRate/{sym}/{sym}-fundingRate-{p}.zip"), months))
    f = pd.concat([p for p in fparts if p is not None and len(p)])
    f["time"] = pd.to_datetime(f["calc_time"], unit="ms", utc=True)
    f = f[["time", "last_funding_rate"]].drop_duplicates("time").sort_values("time")
    f.to_parquet(D / f"{sym}_funding.parquet", index=False)
    return len(m), len(f)


def load_metrics(sym: str) -> pd.DataFrame:
    return pd.read_parquet(D / f"{sym}_metrics.parquet").set_index("time")


def load_funding(sym: str) -> pd.DataFrame:
    return pd.read_parquet(D / f"{sym}_funding.parquet").set_index("time")


if __name__ == "__main__":
    for s in sys.argv[1:] or ["BTCUSDT", "ETHUSDT"]:
        print(s, download(s), flush=True)
