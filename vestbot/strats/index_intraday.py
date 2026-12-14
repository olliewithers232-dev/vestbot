"""index_intraday family: session-timing effects on index perps (SPX, NDX, DJ30, RUS2000).

All ideas use RTH = 09:30-16:00 America/New_York, one trade per day max, wide ATR/structure stops
(costs <= ~0.1R), and are flat before 16:00 NY (except `overnight`, which holds Mon-Thu nights
only, so it is always flat before the Friday 16:00 weekend lock).

ATR = 14-day mean of the RTH true range (H/L of 09:30-16:00 vs the previous RTH close), known
before the day starts (shifted one day). Days with < 370 RTH 1m bars (half days, data holes)
are skipped.

Ideas (grids fixed BEFORE looking at any result; see GRIDS):
 1. last30   Gao, Han, Li & Zhou (2018, JFE) "Market intraday momentum": the first half-hour
             return (from the previous close, or from the open) and the 12th half-hour
             (15:00-15:30) predict the last half-hour. Enter 15:30, exit at the 16:00 close.
 2. fh_close First-hour direction held into the close (the "first hour -> rest of day" variant).
             Enter 10:30, exit at the close or a 2R target.
 3. orb      Opening-range breakout, one trade a day, WIDE structure stop (opposite side or
             midpoint of the 30/60-min range), first 1m close beyond the range before 12:00 NY,
             entry next bar, target 2R/3R or hold to the close.
 4. gap      Opening gap vs ATR: gap-and-go or gap-fill at the 09:31 open, ATR stop, exit at
             the close or at a target (2R for go, the previous close for fill).
 5. overnight Overnight drift (Cliff, Cooper & Gulen 2008; Kelly & Clark 2011; Lou, Polk &
             Skouras 2019): long at the 15:59 open, exit at the next RTH open (close of the
             09:29 bar), Mon-Thu only, ATR stop; optional filter on the day's RTH direction.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

NY = "America/New_York"
MIN_RTH_BARS = 370
HOLD = 100.0  # target_r used for "hold to the time exit" configs (target effectively never hit)


# ---------------------------------------------------------------- day table
def day_table(df: pd.DataFrame) -> pd.DataFrame:
    """One row per RTH day with bar positions and reference prices (all known at the stated time)."""
    ny = df.index.tz_convert(NY)
    mod = ny.hour * 60 + ny.minute
    rth = (mod >= 570) & (mod < 960)
    pos = np.arange(len(df))
    d = pd.DataFrame({"day": ny.normalize().tz_localize(None), "mod": mod, "pos": pos,
                      "o": df["o"].to_numpy(), "h": df["h"].to_numpy(), "l": df["l"].to_numpy(),
                      "c": df["c"].to_numpy()})[rth]
    g = d.groupby("day")
    t = pd.DataFrame({"n": g.size(), "o_open": g["o"].first(), "hi": g["h"].max(), "lo": g["l"].min(),
                      "c_close": g["c"].last(), "p_first": g["pos"].first(), "p_last": g["pos"].last(),
                      "mod_first": g["mod"].first(), "mod_last": g["mod"].last()})

    def first_at_or_after(m):  # position of the first RTH bar with mod >= m
        s = d[d["mod"] >= m].groupby("day")["pos"].first()
        return s.reindex(t.index)

    def close_before(m):  # close of the last RTH bar starting before minute m
        s = d[d["mod"] < m].groupby("day")["c"].last()
        return s.reindex(t.index)

    t["p_0931"] = first_at_or_after(571)
    t["p_1030"] = first_at_or_after(630)
    t["p_1530"] = first_at_or_after(930)
    t["p_1559"] = first_at_or_after(959)
    t["c_1000"] = close_before(600)
    t["c_1030"] = close_before(630)
    t["c_1500"] = close_before(900)
    t["c_1530"] = close_before(930)
    t["c_1559"] = close_before(959)  # close of the 15:58 bar (decision before the 15:59 entry)
    t["prev_close"] = t["c_close"].shift(1)
    t["full"] = (t["n"] >= MIN_RTH_BARS) & (t["mod_first"] == 570) & (t["mod_last"] == 959)
    tr = np.maximum(t["hi"], t["prev_close"]) - np.minimum(t["lo"], t["prev_close"])
    tr = tr.where(t["full"])
    t["atr"] = tr.rolling(14, min_periods=10).mean().shift(1)
    t["prev_full"] = t["full"].shift(1, fill_value=False)
    # bar before the next day's 09:30 (overnight exit) = p_first(next day) - 1
    t["p_next_open_m1"] = t["p_first"].shift(-1) - 1
    t["next_day"] = pd.Series(t.index, index=t.index).shift(-1)
    t["dow"] = t.index.dayofweek
    return t


def _ok(t):
    return t[t["full"] & t["prev_full"] & t["atr"].notna() & t["prev_close"].notna()]


def _sig(rows):
    cols = ["idx", "side", "stop", "max_bars", "tgt"]
    s = pd.DataFrame(rows, columns=cols)
    if s["tgt"].isna().all():
        s = s.drop(columns="tgt")
    s["idx"] = s["idx"].astype(np.int64)
    s["max_bars"] = s["max_bars"].astype(np.int64)
    s["side"] = s["side"].astype(np.int64)
    return s


# ---------------------------------------------------------------- 1. Gao et al. last half hour
def signals_last30(df, predictor="onfh30", k_stop=0.3, min_pred_atr=0.0, t=None):
    t = _ok(day_table(df) if t is None else t)
    o = df["o"].to_numpy()
    rows = []
    for day, r in t.iterrows():
        if predictor == "fh30":
            pred = r.c_1000 / r.o_open - 1
        elif predictor == "onfh30":
            pred = r.c_1000 / r.prev_close - 1
        elif predictor == "r12":
            pred = r.c_1530 / r.c_1500 - 1
        else:
            raise ValueError(predictor)
        atr_pct = r.atr / r.prev_close
        if not np.isfinite(pred) or pred == 0 or abs(pred) < min_pred_atr * atr_pct:
            continue
        side = 1 if pred > 0 else -1
        i = int(r.p_1530)
        rows.append((i, side, o[i] - side * k_stop * r.atr, int(r.p_last) - i, np.nan))
    return _sig(rows)


# ---------------------------------------------------------------- 2. first hour into the close
def signals_fh_close(df, predictor="fh60", k_stop=0.75, t=None):
    t = _ok(day_table(df) if t is None else t)
    o = df["o"].to_numpy()
    rows = []
    for day, r in t.iterrows():
        base = r.o_open if predictor == "fh60" else r.prev_close
        pred = r.c_1030 / base - 1
        if not np.isfinite(pred) or pred == 0:
            continue
        side = 1 if pred > 0 else -1
        i = int(r.p_1030)
        rows.append((i, side, o[i] - side * k_stop * r.atr, int(r.p_last) - i, np.nan))
    return _sig(rows)


# ---------------------------------------------------------------- 3. opening-range breakout
def signals_orb(df, or_min=30, stop="opp", cutoff_mod=720, t=None):
    """First 1m CLOSE outside the OR (09:30 + or_min) before cutoff -> enter next bar's open."""
    t = _ok(day_table(df) if t is None else t)
    o = df["o"].to_numpy(); h = df["h"].to_numpy(); l = df["l"].to_numpy(); c = df["c"].to_numpy()
    ny = df.index.tz_convert(NY)
    mod = np.asarray(ny.hour * 60 + ny.minute)
    rows = []
    for day, r in t.iterrows():
        p0, p_last = int(r.p_first), int(r.p_last)
        pe = p0 + int(np.searchsorted(mod[p0:p_last + 1], 570 + or_min))  # first bar after the OR
        if pe > p_last:
            continue
        orh, orl = h[p0:pe].max(), l[p0:pe].min()
        mid = 0.5 * (orh + orl)
        j = pe
        while j < p_last and mod[j] < cutoff_mod:
            if c[j] > orh or c[j] < orl:
                side = 1 if c[j] > orh else -1
                st = (orl if side == 1 else orh) if stop == "opp" else mid
                i = j + 1
                rows.append((i, side, st, p_last - i, np.nan))
                break
            j += 1
    return _sig(rows)


# ---------------------------------------------------------------- 4. opening gap
def signals_gap(df, g=0.3, mode="go", k_stop=0.4, exit="close", t=None):
    """gap = (09:30 open - prev RTH close) / ATR. Enter at the 09:31 open."""
    t = _ok(day_table(df) if t is None else t)
    o = df["o"].to_numpy()
    rows = []
    for day, r in t.iterrows():
        gap = (r.o_open - r.prev_close) / r.atr
        if abs(gap) < g:
            continue
        gs = 1 if gap > 0 else -1
        side = gs if mode == "go" else -gs
        i = int(r.p_0931)
        st = o[i] - side * k_stop * r.atr
        tgt = np.nan
        if exit == "tgt" and mode == "fill":
            tgt = r.prev_close
            if (tgt - o[i]) * side <= 0:  # already filled by 09:31
                continue
        rows.append((i, side, st, int(r.p_last) - i, tgt))
    return _sig(rows)


# ---------------------------------------------------------------- 5. overnight drift
def signals_overnight(df, k_stop=1.0, filt="all", t=None):
    """Long at the 15:59 open, exit at the close of the bar before the next 09:30 (Mon-Thu only,
    next RTH day must be the next calendar day so no weekend/holiday carry)."""
    t = _ok(day_table(df) if t is None else t)
    o = df["o"].to_numpy()
    rows = []
    for day, r in t.iterrows():
        if r.dow > 3 or pd.isna(r.next_day) or (r.next_day - day).days != 1:
            continue
        day_ret = r.c_1559 / r.o_open - 1
        if filt == "down" and not day_ret < 0:
            continue
        if filt == "up" and not day_ret > 0:
            continue
        i = int(r.p_1559)
        ex = int(r.p_next_open_m1)
        if ex <= i:
            continue
        rows.append((i, 1, o[i] - k_stop * r.atr, ex - i, np.nan))
    return _sig(rows)


# ---------------------------------------------------------------- grids (fixed before results)
GRIDS = {
    "last30": dict(fn=signals_last30, params=dict(predictor=["fh30", "onfh30", "r12"],
                                                  k_stop=[0.3, 0.5], min_pred_atr=[0.0, 0.25]),
                   target=lambda p: HOLD),
    "fh_close": dict(fn=signals_fh_close, params=dict(predictor=["fh60", "onfh60"],
                                                      k_stop=[0.5, 0.75, 1.0], target_r=[2.0, HOLD]),
                     target=lambda p: p["target_r"]),
    "orb": dict(fn=signals_orb, params=dict(or_min=[30, 60], stop=["opp", "mid"],
                                            target_r=[2.0, 3.0, HOLD]),
                target=lambda p: p["target_r"]),
    "gap": dict(fn=signals_gap, params=dict(g=[0.15, 0.3, 0.5], mode=["go", "fill"],
                                            k_stop=[0.4, 0.7], exit=["close", "tgt"]),
                target=lambda p: (2.0 if p["exit"] == "tgt" else HOLD)),
    "overnight": dict(fn=signals_overnight, params=dict(k_stop=[0.5, 1.0, 1.5],
                                                        filt=["all", "down", "up"]),
                      target=lambda p: HOLD),
}
# params that define a different hypothesis (mirror trades), so a config differing only in one of
# them is NOT a neighbour (gap-and-go is the exact mirror of gap-fill)
NBR_GROUP = {"gap": ["mode"]}
SIG_ONLY = {"target_r"}  # params consumed by the simulator, not the signal function
MIN_RISK_BP = 20.0       # fixed floor for every idea: skip trades with stop < 20bp (cost <= ~0.15R)


def configs(idea):
    p = GRIDS[idea]["params"]
    keys = list(p)
    for vals in itertools.product(*[p[k] for k in keys]):
        yield dict(zip(keys, vals))


# FINALISTS: chosen after the gate + neighbourhood check on SPX/NDX, BEFORE DJ30/RUS2000 were scored
# (see brain/strategies/index_intraday.md). Gap-fill: fade an opening gap >= 0.5 ATR14 at the 09:31
# open, SL 0.7 ATR, no TP, flatten at the 15:59 close. 1 trade/day max, ~5 trades/month/market.
FINALISTS: list = [
    {"idea": "gap", "fn": "signals_gap", "markets": ["SPX", "NDX"],
     "params": {"g": 0.5, "mode": "fill", "k_stop": 0.7, "exit": "close"},
     "target_r": HOLD, "max_bars": None,  # per-signal max_bars = bars to the 15:59 close
     "note": "n<100 (1-trade/day flag); SPX/NDX share ~80% of days; alt exit TP=prev close also passes"},
]


def run_all(markets=("SPX", "NDX", "DJ30", "RUS2000"), out="data/results_index_intraday.csv"):
    from pathlib import Path

    from vestbot import research_common as RC
    rows = []
    for m in markets:
        try:
            df = RC.get(m)
        except Exception as e:  # file not downloaded yet
            print(f"skip {m}: {e}")
            continue
        t = day_table(df)
        for idea, spec in GRIDS.items():
            for p in configs(idea):
                sp = {k: v for k, v in p.items() if k not in SIG_ONLY}
                sig = spec["fn"](df, t=t, **sp)
                tr = spec["target"](p)
                res = RC.evaluate(m, sig, target_r=tr, max_bars=600, min_risk_bp=MIN_RISK_BP)
                res.update(idea=idea, params=str(p), target_r=tr, passes=RC.passes(res, min_n=60))
                rows.append(res)
                print(idea, m, p, {k: res[k] for k in ("n", "avgR_IS", "avgR_OOS", "stress2x_avgR",
                                                      "random_avgR", "edge_vs_random")}, flush=True)
    res = pd.DataFrame(rows)
    res = add_neighbourhood(res)
    cols = ["idea", "market", "params", "target_r", "n", "n_IS", "n_OOS", "avgR", "avgR_IS", "avgR_OOS",
            "gross_avgR", "stress2x_avgR", "random_avgR", "edge_vs_random", "win%", "maxDD_R",
            "lose_streak", "per_mo", "risk_bp_med", "passes", "nbr_pos_frac", "nbr_pos_frac_strict", "passes_nbr"]
    res = res[cols]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    res.to_csv(out, index=False)
    return res


def add_neighbourhood(res):
    """Neighbours = configs of the same idea, market (and NBR_GROUP keys) that differ in exactly one
    parameter (adjacent value for numeric grids, any other value for categorical ones).
    nbr_pos_frac: share of neighbours with net avgR > 0 (protocol wording);
    nbr_pos_frac_strict: share with avgR > 0 in IS AND OOS."""
    import ast
    fr, frs = [], []
    for _, r in res.iterrows():
        p = ast.literal_eval(r["params"])
        grid = GRIDS[r["idea"]]["params"]
        grp = NBR_GROUP.get(r["idea"], [])
        same = res[(res.idea == r.idea) & (res.market == r.market)]
        pos = spos = tot = 0
        for _, q in same.iterrows():
            pq = ast.literal_eval(q["params"])
            if any(p[g] != pq[g] for g in grp):
                continue
            diff = [k for k in p if p[k] != pq[k]]
            if len(diff) != 1:
                continue
            k = diff[0]
            vals = grid[k]
            if all(isinstance(v, (int, float)) for v in vals):
                if abs(vals.index(p[k]) - vals.index(pq[k])) != 1:
                    continue
            tot += 1
            pos += q["avgR"] > 0
            spos += (q["avgR_IS"] > 0) and (q["avgR_OOS"] > 0)
        fr.append(pos / tot if tot else np.nan)
        frs.append(spos / tot if tot else np.nan)
    res = res.copy()
    res["nbr_pos_frac"] = np.round(fr, 2)
    res["nbr_pos_frac_strict"] = np.round(frs, 2)
    res["passes_nbr"] = res["passes"] & (res["nbr_pos_frac"] >= 0.7)
    return res


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    r = run_all()
    print(r.sort_values("edge_vs_random", ascending=False).head(30).to_string())
