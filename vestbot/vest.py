"""Vest Markets PUBLIC market-data client (no auth, read-only).

REST: https://api-gateway.hz.vestmarkets.com   (~200 requests/min)
WS:   wss://ws.hz.vestmarkets.com/ws?version=1.0&xwebsocketserver=restserver0
API symbols differ from app display names for indices/commodities (SP500 -> SPX-USD-PERP,
GOLD -> GC-PERP). Trading endpoints are deliberately NOT implemented: Vest Capital accounts
have no API trading, and own-capital API access is undocumented.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import requests

REST = "https://api-gateway.hz.vestmarkets.com"
WS = "wss://ws.hz.vestmarkets.com/ws?version=1.0&xwebsocketserver=restserver0"
ROOT = Path(__file__).resolve().parent.parent
VDATA = ROOT / "data" / "vest"
_S = requests.Session()
_last = [0.0]


def _get(path: str, **params):
    # stay under ~200 req/min
    wait = 0.32 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    for attempt in range(5):
        _last[0] = time.time()
        try:
            r = _S.get(REST + path, params=params, timeout=30)
            if r.status_code == 429:
                time.sleep(5 * (attempt + 1)); continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            if attempt == 4:
                raise
            time.sleep(2 * (attempt + 1))


def markets() -> pd.DataFrame:
    d = _get("/v3/exchangeInfo")
    rows = []
    for s in d["symbols"]:
        rows.append({"symbol": s["symbol"], "display": s.get("displaySymbol"), "asset": s.get("asset"),
                     "taker": float(s["takerFee"]), "maker": float(s["makerFee"]),
                     "tick": float(s["minTickSize"]), "size_dec": s.get("sizeDecimals"),
                     "funded_lev": round(1 / float(s["fundedInitMarginRatio"]), 1) if s.get("fundedInitMarginRatio") else None,
                     "status": s.get("tradingStatus"), "funded_status": s.get("capitalTradingStatus"),
                     "mid": float(s["lastMid"]["price"]) if s.get("lastMid") else None})
    return pd.DataFrame(rows)


def _kl_frame(rows) -> pd.DataFrame:
    df = pd.DataFrame([r[:6] for r in rows], columns=["ts", "o", "h", "l", "c", "v"]).astype(
        {"ts": "int64", "o": "float64", "h": "float64", "l": "float64", "c": "float64", "v": "float64"})
    return df.sort_values("ts").drop_duplicates("ts")


def klines(symbol: str, interval: str = "1m") -> pd.DataFrame:
    """Newest ~500 bars."""
    return _kl_frame(_get("/v2/klines", symbol=symbol, interval=interval)["data"])


def klines_history(symbol: str, interval: str = "1m", start_ms: int | None = None,
                   end_ms: int | None = None, max_pages: int = 100000, verbose=False) -> pd.DataFrame:
    """Page backwards from end_ms (default now) until start_ms or no more data."""
    end = end_ms or int(time.time() * 1000)
    parts = []
    for p in range(max_pages):
        rows = _get("/v2/klines/history", symbol=symbol, interval=interval, endTime=end)["data"]
        if not rows:
            break
        df = _kl_frame(rows)
        parts.append(df)
        oldest = int(df["ts"].min())
        if verbose and p % 50 == 0:
            print(symbol, p, pd.to_datetime(oldest, unit="ms"), flush=True)
        if (start_ms and oldest <= start_ms) or oldest >= end:
            break
        end = oldest - 1
    if not parts:
        return pd.DataFrame(columns=["ts", "o", "h", "l", "c", "v"])
    out = pd.concat(parts).sort_values("ts").drop_duplicates("ts")
    if start_ms:
        out = out[out["ts"] >= start_ms]
    return out.reset_index(drop=True)


def sync(symbol: str, interval: str = "1m", start: str = "2025-01-01", verbose=False) -> Path:
    """Download/extend local parquet cache data/vest/<symbol>_<interval>.parquet."""
    VDATA.mkdir(parents=True, exist_ok=True)
    path = VDATA / f"{symbol}_{interval}.parquet"
    start_ms = int(pd.Timestamp(start, tz="UTC").timestamp() * 1000)
    old = pd.read_parquet(path) if path.exists() else None
    if old is not None and len(old):
        new = klines_history(symbol, interval, start_ms=int(old["ts"].max()), verbose=verbose)
        df = pd.concat([old, new])
    else:
        df = klines_history(symbol, interval, start_ms=start_ms, verbose=verbose)
    df = df.sort_values("ts").drop_duplicates("ts", keep="last")
    df.to_parquet(path, index=False)
    return path


def load(symbol: str, interval: str = "1m") -> pd.DataFrame:
    df = pd.read_parquet(VDATA / f"{symbol}_{interval}.parquet")
    df.index = pd.to_datetime(df["ts"], unit="ms", utc=True)
    return df


def tickers() -> pd.DataFrame:
    return pd.DataFrame(_get("/v3/ticker/latest")["tickers"])


async def stream(channels: list[str], on_msg, stop_after: float | None = None):
    """Subscribe to public WS channels (e.g. 'BTC-PERP@depth', 'BTC-PERP@kline_1m') and call
    on_msg(channel, data, ts_ms) for each message. Sends PING every 15 s."""
    import asyncio
    import websockets
    t0 = time.time()
    async with websockets.connect(WS, ping_interval=None, max_size=2**23) as ws:
        await ws.send(json.dumps({"method": "SUBSCRIBE", "params": channels, "id": 1}))
        last_ping = time.time()
        while stop_after is None or time.time() - t0 < stop_after:
            if time.time() - last_ping > 15:
                await ws.send(json.dumps({"method": "PING", "params": [], "id": 2}))
                last_ping = time.time()
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=5)
            except asyncio.TimeoutError:
                continue
            m = json.loads(raw)
            if "channel" in m:
                on_msg(m["channel"], m["data"], m.get("tsMs"))
