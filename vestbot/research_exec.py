"""Workshop B (brain F53): SMC as the EXECUTION layer on a signal that has direction.
Signal: cascade_fast BTC/ETH longs (30m candle body > 2 ATR, vol > 5x median; brain F22).
Base execution: market at the next open, stop below the candle (+0.25 ATR), target 1.5R.
Alternatives: a resting LIMIT (maker, fee 0) placed at the signal, at an SMC level of the signal candle:
  ce      the candle body's midpoint (consequent encroachment)
  fvg5    top of the latest bullish 5m FVG inside the candle (none -> no trade)
  r38/r62 38.2% / 61.8% retracement of the candle range
  expiry 30/60/120 min; target = the SAME price as the base trade, or 1.5R from the fill.
Metric: P&L per SIGNAL in units of the base risk (missed fills count 0), so a better entry must pay
for the winners it misses. Pre-registered grid (4 x 3 x 2 = 24), dev < 2026-07-01 chooses.
Run: python -m vestbot.research_exec
"""
import itertools

import numpy as np
import pandas as pd

from vestbot import backtest as B
from vestbot import flowdata
from vestbot.strats import crypto as CR

DEV_END = pd.Timestamp("2026-07-01", tz="UTC")


def main():
    k = B.CLASS_COSTS["crypto"]
    rows = []
    for sym in ("BTCUSDT", "ETHUSDT"):
        df = flowdata.load(sym)[["o", "h", "l", "c", "v"]]
        df = df[~df.index.duplicated()].sort_index()
        o, h, l, c = (df[x].to_numpy() for x in ("o", "h", "l", "c"))
        sig = CR.signals_shock(df, tf=30, k=2.0, mode="cont", vol_mult=5.0)
        sig = sig[(sig.side > 0) & (sig.idx >= 40) & (sig.idx < len(df))].reset_index(drop=True)
        base_e = o[sig.idx] * (1 + k.half_spread + k.entry_slip)
        base_risk = base_e - sig.stop.to_numpy()
        ok = base_risk > 0
        sig, base_e, base_risk = sig[ok].reset_index(drop=True), base_e[ok], base_risk[ok]
        base_tgt = base_e + 1.5 * base_risk
        # base: market entry
        bt = B.simulate(df, sig[["idx", "side", "stop"]], target_r=1.5, max_bars=960, costs=k, min_risk_bp=0, min_rr=0)
        bmap = dict(zip(bt.time, bt.r))
        t_sig = df.index[sig.idx.to_numpy()]
        base_r = np.array([bmap.get(t, np.nan) for t in t_sig])
        # SMC levels of the signal candle (the 30 bars before idx)
        lv = {e: np.full(len(sig), np.nan) for e in ("ce", "fvg5", "r38", "r62")}
        for j, i in enumerate(sig.idx.to_numpy()):
            co, cc = o[i - 30], c[i - 1]
            ch, cl = h[i - 30:i].max(), l[i - 30:i].min()
            lv["ce"][j] = (co + cc) / 2
            lv["r38"][j] = cc - 0.382 * (ch - cl)
            lv["r62"][j] = cc - 0.618 * (ch - cl)
            b5h = h[i - 40:i].reshape(-1, 5).max(1)   # 8 five-minute bars ending at the signal
            b5l = l[i - 40:i].reshape(-1, 5).min(1)
            for m in range(len(b5h) - 1, 1, -1):
                if b5l[m] > b5h[m - 2]:
                    lv["fvg5"][j] = b5l[m]
                    break
        for e, exp, tmode in itertools.product(lv, (30, 60, 120), ("same", "fill")):
            lim = lv[e]
            valid = np.isfinite(lim) & (lim < base_e) & (lim > sig.stop.to_numpy())
            s2 = pd.DataFrame({"idx": sig.idx.to_numpy(), "side": 1, "limit": lim, "stop": sig.stop.to_numpy()})
            s2["tgt"] = base_tgt if tmode == "same" else lim + 1.5 * (lim - s2.stop)
            s2 = s2[valid]
            tr = B.simulate_limit(df, s2, expire=exp, max_bars=960, costs=k, overlap=True)
            per = np.zeros(len(sig))  # P&L per signal in base-risk units (0 = no fill / no level)
            if len(tr):
                tr = tr[tr.filled]
                tmap = {t: (r, rb) for t, r, rb in zip(tr.time, tr.r, tr.risk_bp)}
                for j, t in enumerate(t_sig):
                    if t in tmap and valid[j]:
                        r, rbp = tmap[t]
                        risk_lim = lim[j] - sig.stop.iloc[j]
                        per[j] = r * risk_lim / base_risk[j]
            filled = np.array([t in set(tr.time) for t in t_sig]) if len(tr) else np.zeros(len(sig), bool)
            for j in range(len(sig)):
                rows.append(dict(sym=sym, time=t_sig[j], entry=e, expire=exp, tmode=tmode, per_signal=per[j],
                                 filled=bool(filled[j]), base=base_r[j]))
        print(sym, len(sig), "signals", flush=True)
    R = pd.DataFrame(rows)
    R["per"] = np.where(R.time < DEV_END, "dev", "hold")
    base = R.drop_duplicates(["sym", "time"]).groupby("per").base.agg(["mean", "count"])
    print("\nBASE market entry (R per signal):", base.round(3).to_dict())
    g = R.groupby(["entry", "expire", "tmode", "per"]).agg(per_signal=("per_signal", "mean"), fill=("filled", "mean"),
                                                         n=("per_signal", "size")).unstack("per")
    g.columns = [f"{a}_{b}" for a, b in g.columns]
    pd.set_option("display.width", 200)
    print("\nper-signal R in base-risk units (dev chooses; hold judges):\n" + g.round(3).sort_values("per_signal_dev", ascending=False).to_string())
    R.to_parquet("data/exec_trades.parquet")


if __name__ == "__main__":
    main()
