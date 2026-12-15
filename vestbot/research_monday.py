"""Research queue #7: Monday fade of the crypto weekend move on NQ/ES (F38).

Rule: BTC return from Fri 16:00 NY to Mon 09:29 NY = w. At the Monday 09:30 NY open, trade the
index (Dukascopy NDX/SPX 1m, the Vest-validated proxy) AGAINST w: short if w > thr, long if w < -thr.
Stop = s x ATR (mean 09:30-16:00 range of the prior 14 sessions), optional target T x stop, flat
at 15:59 NY. Index costs from CLASS_COSTS. Same bar hits stop and target -> the stop counts.

Controls:
  * same rule on Tue-Fri (BTC move from the prior 16:00 to 09:29 = the overnight move);
  * fade the index's OWN gap (prior 16:00 close -> 09:30 open), to see if BTC adds anything;
  * random direction on Mondays (mean of 200 seeds).
Run: python -m vestbot.research_monday
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from vestbot.backtest import CLASS_COSTS

NY = "America/New_York"
C = CLASS_COSTS["index"]


def load_1m(path: str) -> pd.DataFrame:
    d = pd.read_parquet(path, columns=["ts", "o", "h", "l", "c"])
    d.index = pd.DatetimeIndex(pd.to_datetime(d.pop("ts"), unit="ms", utc=True)).tz_convert(NY)
    return d[~d.index.duplicated()].sort_index()


def sessions(idx: pd.DataFrame, btc: pd.Series) -> pd.DataFrame:
    """One row per US cash session: open, ATR, BTC overnight/weekend move, own gap, 1m path."""
    rows = []
    days = sorted(set(idx.index.normalize()))
    prev_close = None
    prev_day = None
    ranges: list[float] = []
    for day in days:
        s = idx.loc[day + pd.Timedelta(hours=9, minutes=30): day + pd.Timedelta(hours=15, minutes=59)]
        if len(s) < 300:
            continue
        atr = np.mean(ranges[-14:]) if len(ranges) >= 7 else np.nan
        bw = np.nan
        if prev_day is not None:
            t0 = prev_day + pd.Timedelta(hours=16)
            t1 = day + pd.Timedelta(hours=9, minutes=29)
            b0 = btc.asof(t0)
            b1 = btc.asof(t1)
            if pd.notna(b0) and pd.notna(b1) and (t1 - btc.index[btc.index.searchsorted(t1) - 1]) < pd.Timedelta(minutes=5):
                bw = b1 / b0 - 1
        gap = (s.o.iloc[0] / prev_close - 1) if prev_close else np.nan
        rows.append(dict(day=day, dow=day.dayofweek, o=s.o.iloc[0], atr=atr, btc=bw, gap=gap,
                         h=s.h.values, l=s.l.values, c=s.c.values))
        ranges.append((s.h.max() - s.l.min()) / s.o.iloc[0])
        prev_close = s.c.iloc[-1]
        prev_day = day
    return pd.DataFrame(rows)


def trade(r, side: int, stop_atr: float, tgt: float | None) -> tuple[float, float]:
    """Returns (R, net return) for one session trade."""
    e = r.o * (1 + side * (C.half_spread + C.entry_slip))
    dist = stop_atr * r.atr * r.o
    stop = e - side * dist
    tp = e + side * tgt * dist if tgt else None
    exitp = None
    for h, l in zip(r.h, r.l):
        if (side > 0 and l <= stop) or (side < 0 and h >= stop):
            exitp = stop * (1 - side * (C.half_spread + C.stop_slip))
            break
        if tp is not None and ((side > 0 and h >= tp * (1 + C.tgt_through)) or
                               (side < 0 and l <= tp * (1 - C.tgt_through))):
            exitp = tp
            break
    if exitp is None:
        exitp = r.c[-1] * (1 - side * C.half_spread)
    ret = side * (exitp / e - 1) - 2 * C.taker
    return ret * e / dist, ret


def run(df: pd.DataFrame, sig: str, stop_atr: float, tgt, thr: float, sides=None) -> pd.DataFrame:
    out = []
    for i, r in df.iterrows():
        x = r[sig]
        if pd.isna(x) or pd.isna(r.atr) or abs(x) < thr:
            continue
        side = -int(np.sign(x)) if sides is None else int(sides[i])
        if side == 0:
            continue
        R, ret = trade(r, side, stop_atr, tgt)
        out.append(dict(day=r.day, side=side, R=R, bp=ret * 1e4))
    return pd.DataFrame(out)


def summary(t: pd.DataFrame) -> str:
    if t.empty:
        return "n=0"
    per = t.groupby(t.day.dt.year.astype(str) + np.where(t.day.dt.month <= 6, "H1", "H2"))
    parts = " ".join(f"{k}:{g.R.mean():+.2f}({len(g)})" for k, g in per)
    return (f"n={len(t):3d} avgR={t.R.mean():+.3f} bp={t.bp.mean():+6.1f} win={(t.R > 0).mean():.0%} "
            f"long={t[t.side > 0].R.mean():+.2f} short={t[t.side < 0].R.mean():+.2f} | {parts}")


def main() -> None:
    btc = load_1m("data/BTCUSDT_flow1m.parquet").c
    for name, path in [("NDX", "data/duka/USATECHIDXUSD_1m.parquet"),
                       ("SPX", "data/duka/USA500IDXUSD_1m.parquet")]:
        df = sessions(load_1m(path), btc)
        mon = df[df.dow == 0].reset_index(drop=True)
        oth = df[df.dow.between(1, 4)].reset_index(drop=True)
        print(f"\n===== {name}: {len(mon)} Mondays, {len(oth)} Tue-Fri sessions "
              f"{df.day.min():%Y-%m-%d}..{df.day.max():%Y-%m-%d}")
        for thr in (0.0, 0.01):
            for s in (0.5, 1.0):
                for tg in (1.0, 2.0, None):
                    tag = f"thr={thr:.0%} stop={s}ATR tgt={tg or 'close'}"
                    print(f"{tag:32s} MON fade-BTC  {summary(run(mon, 'btc', s, tg, thr))}")
                    if thr == 0.0:
                        print(f"{'':32s} TUE-FRI fade  {summary(run(oth, 'btc', s, tg, thr))}")
                        print(f"{'':32s} MON fade-gap  {summary(run(mon, 'gap', s, tg, thr))}")
        rng = np.random.default_rng(0)
        rs = [run(mon, "btc", 1.0, None, 0.0, sides=rng.choice([-1, 1], len(mon))).R.mean()
              for _ in range(200)]
        print(f"random-direction Mondays (stop 1ATR, close): mean R {np.mean(rs):+.3f}, "
              f"95% band {np.percentile(rs, 2.5):+.3f}..{np.percentile(rs, 97.5):+.3f}")
        both = mon.dropna(subset=["btc", "gap"])
        print(f"corr(btc weekend, own gap) = {both.btc.corr(both.gap):+.2f}; "
              f"same sign {(np.sign(both.btc) == np.sign(both.gap)).mean():.0%}")


if __name__ == "__main__":
    main()
