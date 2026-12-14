"""LIVE 8x-flush monitor on Vest (paper / signal mode only: prints tickets, never trades).
Run:  python -m vestbot.flushwatch [--minutes N] [--move-k 8]

Same rules as vestbot/strats/flowflip.py (F34):
  zones   = lowest low / highest high of the prior 12h (>= 60 min old, untouched since) and the
            previous UTC day's top-3 volume nodes (HVNs), each +-0.15%
  flush   = price came from beyond the zone (15 bars ago) into it, the 15-min move into it is
            >= move_k x the typical 15-min move (median of the prior day) and the 15-min net
            aggressor flow points the same way (>= 2x its live median once enough live data exists)
  flip    = within 20 bars a bar with >= 60% aggressive buying (selling for shorts) that closes
            beyond the previous bar's high (low) -> SIGNAL: enter next open, stop beyond the flush
            extreme (>= 0.35%), exit on heavy opposite pressure
Aggressor flow comes from Vest's public trades stream (side = aggressor), so it only exists from
the moment the monitor starts; price history (zones, typical move) is warmed up from Vest REST.
"""
from __future__ import annotations

import argparse
import asyncio
import time

import numpy as np
import pandas as pd

from . import vest

SYMS = ["BTC-PERP", "ETH-PERP"]
ZW = 0.0015


class Market:
    def __init__(self, sym: str, move_k: float):
        self.sym, self.move_k = sym, move_k
        h = vest.klines_history(sym, "1m", start_ms=int((time.time() - 2.2 * 86400) * 1000))
        h.index = pd.to_datetime(h["ts"], unit="ms", utc=True)
        self.bars = h[["o", "h", "l", "c", "v"]].copy()
        self.bars["buy_v"] = np.nan          # unknown before the monitor started
        self.pend: dict[int, list[float]] = {}  # minute -> [buy qty, sell qty]
        self.last_closed = int(h["ts"].iloc[-1])
        self.armed = None   # dict(side, i, zone, ext, until)
        self.flow15_hist: list[float] = []

    # ---- live inputs
    def on_trades(self, items):
        for t in items:
            m = int(t.get("time", 0)) // 60000 * 60000
            q = float(t.get("qty") or 0)
            b = self.pend.setdefault(m, [0.0, 0.0])
            b[0 if str(t.get("side", "")).lower().startswith("b") else 1] += q

    def on_kline(self, d) -> str | None:
        prev = d.get("previous")
        if not prev or int(prev[0]) <= self.last_closed:
            return None
        t = int(prev[0])
        self.last_closed = t
        bv, sv = self.pend.pop(t, [np.nan, np.nan])
        row = pd.DataFrame({"o": [float(prev[1])], "h": [float(prev[2])], "l": [float(prev[3])],
                            "c": [float(prev[4])], "v": [float(prev[5])], "buy_v": [bv]},
                           index=[pd.to_datetime(t, unit="ms", utc=True)])
        self.bars = pd.concat([self.bars, row]).iloc[-4000:]
        if np.isfinite(bv):
            self.bars.loc[row.index, "sv"] = sv
        return self.evaluate()

    # ---- the rules
    def zones(self):
        b = self.bars
        old = b.iloc[-720:-60]
        rec = b.iloc[-60:-1]
        out = []
        if len(old) > 300:
            lo, hi = old["l"].min(), old["h"].max()
            if rec["l"].min() > lo:
                out.append((1, lo, "12h low"))
            if rec["h"].max() < hi:
                out.append((-1, hi, "12h high"))
        y = b[b.index.floor("D") == b.index[-1].floor("D") - pd.Timedelta(days=1)]
        if len(y) > 300:
            w = y["c"].median() * 0.001
            tp = (y["h"] + y["l"] + y["c"]) / 3
            prof = y["v"].groupby(np.floor(tp / w)).sum().sort_values(ascending=False)
            last = b["c"].iloc[-1]
            for k in prof.index[:3]:
                lvl = (k + 0.5) * w
                out.append((1 if lvl < last * (1 + ZW) else -1, lvl, "HVN"))
        return out

    def evaluate(self) -> str:
        b = self.bars
        C, H, L = b["c"].to_numpy(), b["h"].to_numpy(), b["l"].to_numpy()
        typ15 = np.nanmedian(np.abs(np.diff(C[-1455::1])[-1440:])) if len(C) > 100 else np.nan
        typ15 = pd.Series(C[-1455:]).diff(15).abs().median()
        bv = b["buy_v"].to_numpy()
        sv = (b["v"] - b["buy_v"]).to_numpy() if "sv" not in b else b["sv"].to_numpy()
        live = np.isfinite(bv[-15:])
        delta = bv - sv
        flow15 = float(np.nansum(delta[-15:])) if live.any() else np.nan
        if np.isfinite(flow15) and live.all():
            self.flow15_hist.append(abs(flow15))
        med15 = np.median(self.flow15_hist) if len(self.flow15_hist) >= 60 else np.nan
        last_share = bv[-1] / (bv[-1] + sv[-1]) if np.isfinite(bv[-1]) and (bv[-1] + sv[-1]) > 0 else np.nan
        px = C[-1]
        msg = ""
        zs = self.zones()
        # flip check for an armed flush
        if self.armed:
            a = self.armed
            a["ext"] = min(a["ext"], L[-1]) if a["side"] == 1 else max(a["ext"], H[-1])
            flip = np.isfinite(last_share) and (
                (a["side"] == 1 and last_share >= 0.6 and C[-1] > H[-2]) or
                (a["side"] == -1 and last_share <= 0.4 and C[-1] < L[-2]))
            if flip:
                stop = a["ext"] * (1 - a["side"] * 0.0015)
                if (px - stop) * a["side"] < 0.0035 * px:
                    stop = px * (1 - a["side"] * 0.0035)
                msg = (f"*** SIGNAL {'BUY' if a['side'] > 0 else 'SELL'} {self.sym} ~{px:,.2f} | stop {stop:,.2f} "
                       f"({abs(px - stop) / px * 100:.2f}%) | zone {a['zone']:,.2f} | exit on heavy opposite pressure ***")
                self.armed = None
            elif len(b) - 1 - a["i"] > 20:
                msg = "flush expired without a flip"
                self.armed = None
        # new flush?
        if not self.armed and len(C) > 20 and np.isfinite(typ15) and typ15 > 0:
            for side, lvl, kind in zs:
                top = lvl * (1 + ZW) if side == 1 else lvl * (1 - ZW)
                came = (C[-16] > top) if side == 1 else (C[-16] < top)
                inz = (L[-1] <= top) if side == 1 else (H[-1] >= top)
                move = ((C[-16] - L[-1]) if side == 1 else (H[-1] - C[-16])) / typ15
                flow_ok = (np.isfinite(flow15) and flow15 * side < 0 and
                           (not np.isfinite(med15) or abs(flow15) >= 2 * med15)) or not np.isfinite(flow15)
                if came and inz and move >= self.move_k and flow_ok:
                    self.armed = dict(side=side, i=len(b) - 1, zone=lvl, ext=L[-1] if side == 1 else H[-1])
                    msg = f"FLUSH ARMED into {kind} {lvl:,.2f} (move {move:.1f}x typical) - waiting for the flip"
                    break
        # status line
        sup = [z for z in zs if z[1] <= px]
        res = [z for z in zs if z[1] > px]
        ns = max(sup, key=lambda z: z[1]) if sup else None
        nr = min(res, key=lambda z: z[1]) if res else None
        mv = (C[-16] - C[-1]) / typ15 if len(C) > 16 and typ15 else np.nan
        state = "ARMED" if self.armed else "watching"
        return (f"{b.index[-1]:%H:%M} {self.sym:8} {px:>11,.2f} | support {('%s %.2f (%.2f%% away)' % (ns[2], ns[1], (px - ns[1]) / px * 100)) if ns else '-':32} "
                f"| resist {('%s %.2f (%.2f%%)' % (nr[2], nr[1], (nr[1] - px) / px * 100)) if nr else '-':28} "
                f"| 15m move {mv:+.1f}x typ | flow15 {flow15:+.2f} | buy share {last_share if np.isfinite(last_share) else float('nan'):.0%} "
                f"| {state}" + (f"\n      -> {msg}" if msg else ""))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=None)
    ap.add_argument("--move-k", type=float, default=8.0)
    a = ap.parse_args()
    mk = {s: Market(s, a.move_k) for s in SYMS}
    print(f"8x-flush monitor on {SYMS} (move >= {a.move_k}x typical). Paper/signal mode only.", flush=True)

    def on(ch, d, ts):
        sym, kind = ch.split("@", 1)
        m = mk.get(sym)
        if not m:
            return
        if kind.startswith("trades"):
            m.on_trades(d if isinstance(d, list) else d.get("trades", [d]))
        elif kind.startswith("kline"):
            out = m.on_kline(d)
            if out:
                print(out, flush=True)

    chans = [f"{s}@trades_batch" for s in SYMS] + [f"{s}@kline_1m" for s in SYMS]
    asyncio.run(vest.stream(chans, on, stop_after=a.minutes * 60 if a.minutes else None))


if __name__ == "__main__":
    main()
