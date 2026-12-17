"""dr1bex plan step 2: rebuild his session levels from Dukascopy NDX 1m and compare with brain/dr1bex_levels.csv.
Prices compared in futures terms: ours + the per-day NQ-NDX basis from scripts/dr1bex_check.py.
Run from the repo root: python scripts/dr1bex_levels_check.py"""
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from vestbot import duka  # noqa: E402
from vestbot.strats import dr1bex as DX  # noqa: E402

spec = importlib.util.spec_from_file_location("chk", ROOT / "scripts" / "dr1bex_check.py")
chk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chk)
TYPES = {"Asia high": "asia_high", "Asia low": "asia_low", "London high": "london_high", "London low": "london_low",
         "previous day low": "pd_low", "previous day high": "pd_high", "previous VAH": "pd_vah", "previous POC": "pd_poc",
         "previous VAL": "pd_val"}


def main():
    df = duka.load("USATECHIDXUSD")
    df = df[(df.index >= "2026-11-20") & (df.index < "2026-12-18")]
    L = pd.read_csv(ROOT / "brain" / "dr1bex_levels.csv")
    L = L[L.level.isin(TYPES)].copy()
    rows = []
    for mode in ("rth", "full"):
        lv = DX.all_levels(df, mode, tick=1.0)
        lv.index = [d.strftime("%Y-%m-%d") for d in lv.index]
        for r in L.itertuples():
            ours = lv.loc[r.date, TYPES[r.level]] if r.date in lv.index else np.nan
            b = chk.BASIS.get(r.date, np.nan)
            rows.append(dict(mode=mode, date=r.date, level=r.level, posted=r.price, ours_fut=round(ours + b, 2),
                             err=round(ours + b - r.price, 2)))
    R = pd.DataFrame(rows)
    pd.set_option("display.width", 200)
    print(R.pivot_table(index=["date", "level", "posted"], columns="mode", values="err").to_string())
    print("\nmean |error| (points) by level type and session choice:")
    R["abs"] = R.err.abs()
    print(R.pivot_table(index="level", columns="mode", values="abs", aggfunc="mean").round(1).to_string())
    print("\noverall mean |error|:", R.groupby("mode")["abs"].mean().round(1).to_dict(),
          "| within 10 pts:", R.assign(ok=R["abs"] <= 10).groupby("mode").ok.mean().round(2).to_dict())
    R.to_csv(ROOT / "data" / "dr1bex_levels_check.csv", index=False)


if __name__ == "__main__":
    main()
