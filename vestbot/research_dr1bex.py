"""dr1bex plan step 3: the pre-registered 12-config 1m proxy on NDX dev data (research_common, to 2026-06-30).
Grid (fixed before running): min_levels {1, 2} x vol_mult {0 (any), 2, 3} x buf_bp {2, 4}.
Writes data/results_dr1bex.csv. Run: python -m vestbot.research_dr1bex"""
import itertools

import pandas as pd

from vestbot import research_common as RC
from vestbot.strats import dr1bex as DX


def main():
    df = RC.get("NDX")
    levels = DX.all_levels(df, "rth", 1.0)
    rows = []
    for ml, vm, bb in itertools.product((1, 2), (0.0, 2.0, 3.0), (2.0, 4.0)):
        sig = DX.signals_level_reject(df, ml, vm, bb, levels=levels)
        if len(sig) == 0:
            r = {"market": "NDX", "n": 0}
        else:
            sig = sig.astype({"idx": "int64", "side": "int64", "max_bars": "int64"})
            r = RC.evaluate("NDX", sig[["idx", "side", "stop", "tgt", "max_bars"]], target_r=1.5, max_bars=390)
        r.update(min_levels=ml, vol_mult=vm, buf_bp=bb, signals=len(sig), passes=RC.passes(r))
        rows.append(r)
        print({k: r[k] for k in ("min_levels", "vol_mult", "buf_bp", "signals", "n", "avgR_IS", "avgR_OOS",
                                 "gross_avgR", "stress2x_avgR", "edge_vs_random", "risk_bp_med", "passes") if k in r}, flush=True)
    R = pd.DataFrame(rows)
    R.to_csv("data/results_dr1bex.csv", index=False)
    pos = (R.get("avgR", pd.Series(dtype=float)) > 0).mean()
    print(f"\nconfigs passing the gate: {int(R.passes.sum())} of {len(R)}; share of configs with avgR > 0: {pos:.0%}")


if __name__ == "__main__":
    main()
