"""Check dr1bex's 63 logged NQ trades against 1-minute NDX data (Dukascopy), with the futures basis removed.

Why not trade_forensics as it stands: it enters at the CLOSE of the entry minute and ignores the NQ-NDX
basis, which breaks trades with 5-50 point stops (it reports 37 stops / 26 targets on this file).
Basis per day = the NQ price he posted before the open minus the NDX close at that minute.

Needs data/duka/USATECHIDXUSD_1m.parquet covering 2026-12-04..16:
  python -c "from vestbot import duka; duka.download('USATECHIDXUSD', start='2026-11-12', end='2026-12-16')"
  (if the parquet already exists, download() only fills in missing days)
Run from the repo root: python -m scripts.dr1bex_check   (or python scripts/dr1bex_check.py)
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from vestbot import duka  # noqa: E402

NY = "America/New_York"
# shortcut: Dec 4 and 10 have no posted price (neighbouring days used); Dec 14 comes from his Asia low / London high,
# because the posted 08:35 price was out of line. Replace with real NQ futures data when available.
BASIS = {"2026-12-04": 36, "2026-12-07": 35.6, "2026-12-08": 27.5, "2026-12-09": 24.9, "2026-12-10": 21,
         "2026-12-11": 17.2, "2026-12-14": 18, "2026-12-15": 290.9, "2026-12-16": 277.8}
PAD = 5  # points: the CFD is a proxy, its 1m extremes differ from CME by a few points


def first_hit(d, t, side, stop, target, basis, stop_tol, max_min=180):
    """Which level trades first from the minute AFTER entry; the stop wins a tie."""
    for _, x in d.loc[t + pd.Timedelta(minutes=1): t + pd.Timedelta(minutes=max_min)].iterrows():
        h, l = x.h + basis, x.l + basis
        if (l <= stop - stop_tol) if side > 0 else (h >= stop + stop_tol):
            return "stop"
        if (h >= target - 1) if side > 0 else (l <= target + 1):
            return "target"
    return "none"


def main():
    d = duka.load("USATECHIDXUSD")
    d.index = d.index.tz_convert(NY)
    T = pd.read_csv(ROOT / "brain" / "dr1bex_trades.csv")
    T["t"] = pd.to_datetime(T.trade_date + " " + T.entry_time, format="mixed").dt.tz_localize(NY).dt.floor("min")
    T["side"] = np.where(T.direction == "long", 1, -1)
    T["claimed"] = np.where(T.exit_price == T.target_price, "target",
                            np.where(T.exit_price == T.stop_price, "stop", "manual"))
    T["basis"] = T.trade_date.map(BASIS)
    bar = d.loc[T.t]
    ok = ((bar.l.values + T.basis - PAD <= T.entry_price) & (T.entry_price <= bar.h.values + T.basis + PAD))
    print(f"entry price traded in the stated minute: {ok.sum()} of {len(T)}")
    for tol in (0, 2, 5, 8):
        res = [first_hit(d, r.t, r.side, r.stop_price, r.target_price, r.basis, tol) for r in T.itertuples()]
        T[f"replay_{tol}"] = res
        tg, st = T.claimed == "target", T.claimed == "stop"
        print(f"stop tolerance {tol} pts: targets confirmed {(T[f'replay_{tol}'][tg] == 'target').sum()} of {tg.sum()}, "
              f"stops confirmed {(T[f'replay_{tol}'][st] == 'stop').sum()} of {st.sum()}")
    bad = T[(T.claimed == "target") & (T.replay_5 != "target")]
    print("targets NOT confirmed at 5 pts:\n", bad[["trade_date", "n", "direction", "entry_time", "replay_5"]].to_string(index=False))
    got = (ok.sum(), (T.replay_0[T.claimed == "target"] == "target").sum(), (T.replay_5[T.claimed == "target"] == "target").sum(),
           (T.replay_0[T.claimed == "stop"] == "stop").sum())
    assert got == (63, 44, 50, 8), f"differs from the 17 Dec 2026 run: {got}"


if __name__ == "__main__":
    main()
