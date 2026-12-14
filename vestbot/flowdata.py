"""Binance USD-M 1m klines WITH aggressor split (taker buy volume) -> per-minute order flow.
buy_v = taker (aggressive) buy volume, sell_v = v - buy_v, delta = buy_v - sell_v.
Monthly files 2025-01..2026-11 + daily files for December 2026. Saved data/<SYM>_flow1m.parquet.
"""
from __future__ import annotations

import io
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://data.binance.vision/data/futures/um"
_S = requests.Session()


def _get(url):
    for _ in range(4):
        try:
            r = _S.get(url, timeout=60)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            with zipfile.ZipFile(io.BytesIO(r.content)) as z:
                raw = z.read(z.namelist()[0]).decode()
            df = pd.read_csv(io.StringIO(raw), header=0 if not raw[:1].isdigit() else None)
            df = df.iloc[:, [0, 1, 2, 3, 4, 5, 9]]
            df.columns = ["ts", "o", "h", "l", "c", "v", "buy_v"]
            return df.astype(float).astype({"ts": "int64"})
        except Exception:
            continue
    return None


def download(sym: str, start="2025-01", end="2026-11", daily_from="2026-12-01", daily_to="2026-12-14"):
    urls = [f"{BASE}/monthly/klines/{sym}/1m/{sym}-1m-{p}.zip" for p in pd.period_range(start, end, freq="M")]
    urls += [f"{BASE}/daily/klines/{sym}/1m/{sym}-1m-{d:%Y-%m-%d}.zip" for d in pd.date_range(daily_from, daily_to)]
    with ThreadPoolExecutor(8) as ex:
        parts = [p for p in ex.map(_get, urls) if p is not None]
    df = pd.concat(parts).drop_duplicates("ts").sort_values("ts").reset_index(drop=True)
    df.to_parquet(ROOT / "data" / f"{sym}_flow1m.parquet", index=False)
    return len(df)


def load(sym: str) -> pd.DataFrame:
    df = pd.read_parquet(ROOT / "data" / f"{sym}_flow1m.parquet")
    df.index = pd.to_datetime(df["ts"], unit="ms", utc=True)
    df["sell_v"] = df["v"] - df["buy_v"]
    df["delta"] = df["buy_v"] - df["sell_v"]
    return df


if __name__ == "__main__":
    for s in ["BTCUSDT", "ETHUSDT"]:
        print(s, download(s), flush=True)
