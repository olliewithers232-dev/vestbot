"""Historical 1m candle data: download + load.

Source: data.binance.vision bulk monthly zips for Binance USD-M perpetuals.
(api.binance.com is geo-blocked from this container; the bulk host is not.)
Stored as one parquet file per symbol under data/<SYMBOL>_1m.parquet.
"""
from __future__ import annotations

import io
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
BULK = "https://data.binance.vision/data/futures/um/monthly/klines/{s}/1m/{s}-1m-{ym}.zip"
COLS = ["ts", "o", "h", "l", "c", "v"]


def _months(start: str, end: str) -> list[str]:
    return [p.strftime("%Y-%m") for p in pd.period_range(start, end, freq="M")]


def _fetch_month(symbol: str, ym: str) -> pd.DataFrame | None:
    url = BULK.format(s=symbol, ym=ym)
    for _ in range(4):
        try:
            r = requests.get(url, timeout=60)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            break
        except requests.RequestException:
            continue
    else:
        return None
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        raw = z.read(z.namelist()[0]).decode()
    first = raw.split("\n", 1)[0]
    has_header = not first[:1].isdigit()
    df = pd.read_csv(io.StringIO(raw), header=0 if has_header else None)
    df = df.iloc[:, :6]
    df.columns = COLS
    return df.astype({"ts": "int64", "o": "float64", "h": "float64", "l": "float64",
                      "c": "float64", "v": "float64"})


def download(symbol: str, start: str = "2025-01", end: str = "2026-11") -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    months = _months(start, end)
    with ThreadPoolExecutor(6) as ex:
        parts = list(ex.map(lambda m: _fetch_month(symbol, m), months))
    parts = [p for p in parts if p is not None and len(p)]
    if not parts:
        raise RuntimeError(f"no data for {symbol}")
    df = pd.concat(parts).drop_duplicates("ts").sort_values("ts").reset_index(drop=True)
    out = DATA_DIR / f"{symbol}_1m.parquet"
    df.to_parquet(out, index=False)
    return out


def load(symbol: str) -> pd.DataFrame:
    df = pd.read_parquet(DATA_DIR / f"{symbol}_1m.parquet")
    df.index = pd.to_datetime(df["ts"], unit="ms", utc=True)
    return df


def available() -> list[str]:
    return sorted(p.name.split("_1m")[0] for p in DATA_DIR.glob("*_1m.parquet"))
