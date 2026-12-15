"""Pro day-trader strategies, round 2 (brain F50; rules in brain/research_pro_strategies.md).
Intraday only (flat at the session end). Sessions: NDX/SPX 09:30-16:00 NY; BTC/ETH: the NY session
(for session concepts like IB/80% rule/pinball) and the UTC day (for daily-bar setups).
Stop entries fill at the trigger level or the bar open if it gapped through, plus half spread +
stop slippage; stops likewise; targets are resting limits (maker, must trade through); taker fee on
market fills. Dev < 2026-07-01, holdout after. R = P&L / initial risk.
Run: python -m vestbot.research_pro2
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from vestbot import backtest as B
from vestbot import duka, flowdata
from vestbot.research_pro import noise_area, pnl, sessions

DEV_END = pd.Timestamp("2026-07-01")


class Sim:
    def __init__(self, S, costs):
        self.o, self.h, self.l, self.c = S["o"], S["h"], S["l"], S["c"]
        self.k = costs
        self.T = self.c.shape[1]

    def stop_fill(self, d, t, side, lvl):
        """Price of a stop order at lvl triggered in bar t (side = trade direction)."""
        base = max(lvl, self.o[d, t]) if side > 0 else min(lvl, self.o[d, t])
        return base * (1 + side * (self.k.half_spread + self.k.stop_slip))

    def run(self, d, t0, side, e, stop, tgt=None, t_end=None):
        """Trade entered at price e during bar t0. Returns R (None if risk <= 0)."""
        k = self.k
        risk = (e - stop) * side
        if risk <= 0:
            return None
        t_end = self.T - 1 if t_end is None else t_end
        px, fee_out = None, k.taker
        for t in range(t0, t_end + 1):
            hit_stop = self.l[d, t] <= stop if side > 0 else self.h[d, t] >= stop
            if hit_stop:
                base = min(stop, self.o[d, t]) if (side > 0 and t > t0) else (max(stop, self.o[d, t]) if t > t0 else stop)
                px = base * (1 - side * (k.half_spread + k.stop_slip))
                break
            if tgt is not None and t > t0 and ((side > 0 and self.h[d, t] >= tgt * (1 + k.tgt_through)) or
                                              (side < 0 and self.l[d, t] <= tgt * (1 - k.tgt_through))):
                px, fee_out = tgt, 0.0
                break
        if px is None:
            px = self.c[d, t_end] * (1 - side * k.half_spread)
        return (side * (px - e) - k.taker * e - fee_out * px) / risk


def daily(S):
    o, h, l, c = S["o"][:, 0], S["h"].max(1), S["l"].min(1), S["c"][:, -1]
    rng = h - l
    tr = np.maximum(rng, np.maximum(abs(h - np.r_[np.nan, c[:-1]]), abs(l - np.r_[np.nan, c[:-1]])))
    atr = pd.Series(tr).rolling(14).mean().to_numpy()
    return o, h, l, c, rng, atr


def first_cross(arr_h, arr_l, d, t_from, t_to, up_lvl=None, dn_lvl=None):
    """First bar in [t_from, t_to] whose high >= up_lvl or low <= dn_lvl. Returns (t, side) or (None, 0).
    If both in the same bar -> ambiguous, treated as the side whose level is nearer the bar open."""
    for t in range(t_from, t_to + 1):
        up = up_lvl is not None and arr_h[d, t] >= up_lvl
        dn = dn_lvl is not None and arr_l[d, t] <= dn_lvl
        if up and dn:
            return t, 0
        if up:
            return t, 1
        if dn:
            return t, -1
    return None, 0


# ------------------------------------------------------------------ strategies (return list of (d, R))
def id_nr4(S, sim, hv_filter=False, sar=True):
    o, h, l, c, rng, atr = daily(S)
    ret = pd.Series(np.log(c)).diff()
    hv = (ret.rolling(6).std() / ret.rolling(100).std()).to_numpy()
    out = []
    for d in range(5, len(c)):
        s = d - 1
        inside = h[s] < h[s - 1] and l[s] > l[s - 1]
        nr4 = rng[s] <= rng[s - 3:s + 1].min()
        ok = (hv[s] < 0.5 and (inside or nr4)) if hv_filter else (inside and nr4)
        if not ok:
            continue
        t, side = first_cross(sim.h, sim.l, d, 0, sim.T - 1, h[s], l[s])
        if t is None or side == 0:
            continue
        e = sim.stop_fill(d, t, side, h[s] if side > 0 else l[s])
        stop = l[s] if side > 0 else h[s]
        r = sim.run(d, t, side, e, stop)
        if r is None:
            continue
        out.append((d, r))
        if sar and r < 0:  # stop-and-reverse once (entry day only)
            # find the bar where the stop hit, enter the other way at the stop level
            for t2 in range(t, sim.T):
                if (side > 0 and sim.l[d, t2] <= stop) or (side < 0 and sim.h[d, t2] >= stop):
                    e2 = sim.stop_fill(d, t2, -side, stop)
                    r2 = sim.run(d, t2, -side, e2, h[s] if side > 0 else l[s])
                    if r2 is not None:
                        out.append((d, r2))
                    break
    return out


def ib(S, sim, mode, ib_min=60):
    out = []
    for d in range(len(sim.c)):
        ih, il = sim.h[d, :ib_min].max(), sim.l[d, :ib_min].min()
        rng = ih - il
        if rng <= 0:
            continue
        mid = (ih + il) / 2
        if mode == "break":
            for t in range(ib_min, sim.T - 1):
                cc = sim.c[d, t]
                if cc > ih or cc < il:
                    side = 1 if cc > ih else -1
                    e = sim.o[d, t + 1] * (1 + side * (sim.k.half_spread + sim.k.entry_slip))
                    tgt = (ih + rng) if side > 0 else (il - rng)
                    r = sim.run(d, t + 1, side, e, mid, tgt)
                    if r is not None:
                        out.append((d, r))
                    break
        else:  # failed IB: trades beyond one edge, then CLOSES back inside -> fade to the other edge
            broke = 0
            ext = None
            for t in range(ib_min, sim.T - 1):
                if broke == 0:
                    if sim.h[d, t] > ih:
                        broke, ext = 1, sim.h[d, t]
                    elif sim.l[d, t] < il:
                        broke, ext = -1, sim.l[d, t]
                    continue
                ext = max(ext, sim.h[d, t]) if broke > 0 else min(ext, sim.l[d, t])
                if (broke > 0 and sim.c[d, t] < ih) or (broke < 0 and sim.c[d, t] > il):
                    side = -broke
                    e = sim.o[d, t + 1] * (1 + side * (sim.k.half_spread + sim.k.entry_slip))
                    stop = ext * (1 + broke * 0.0002)
                    tgt = il if side < 0 else ih
                    r = sim.run(d, t + 1, side, e, stop, tgt)
                    if r is not None:
                        out.append((d, r))
                    break
    return out


def value_area(h, l, c, v, frac=0.7, nb=60):
    tp = (h + l + c) / 3
    lo, hi = l.min(), h.max()
    if hi <= lo:
        return np.nan, np.nan
    bins = np.linspace(lo, hi, nb + 1)
    w = np.where(v > 0, v, 1.0)
    prof, _ = np.histogram(tp, bins, weights=w)
    poc = prof.argmax()
    a = b = poc
    tot = prof[poc]
    while tot < frac * prof.sum():
        up = prof[b + 1] if b + 1 < nb else -1
        dn = prof[a - 1] if a - 1 >= 0 else -1
        if up >= dn:
            b += 1; tot += up
        else:
            a -= 1; tot += dn
    return bins[a], bins[b + 1]


def rule80(S, sim):
    out = []
    for d in range(1, len(sim.c)):
        val, vah = value_area(S["h"][d - 1], S["l"][d - 1], S["c"][d - 1], S["v"][d - 1])
        if not np.isfinite(val):
            continue
        op = sim.o[d, 0]
        if val <= op <= vah:
            continue
        above = op > vah
        # two consecutive 30-minute periods closing inside the value area
        for p in range(1, sim.T // 30):
            t1, t2 = p * 30 - 1, (p + 1) * 30 - 1
            if t2 >= sim.T - 1:
                break
            ins = lambda t: val <= sim.c[d, t] <= vah
            if ins(t1) and ins(t2) and (p == 1 or True):
                side = -1 if above else 1
                e = sim.o[d, t2 + 1] * (1 + side * (sim.k.half_spread + sim.k.entry_slip))
                ext = sim.h[d, :t2 + 1].max() if above else sim.l[d, :t2 + 1].min()
                tgt = val if above else vah
                r = sim.run(d, t2 + 1, side, e, ext * (1 - side * 0.0002), tgt)
                if r is not None:
                    out.append((d, r))
                break
    return out


def r8020(S, sim):
    o, h, l, c, rng, atr = daily(S)
    out = []
    for d in range(15, len(c)):
        s = d - 1
        if rng[s] <= 0:
            continue
        po, pc = (o[s] - l[s]) / rng[s], (c[s] - l[s]) / rng[s]
        for side, cond, lvl in ((1, po >= 0.8 and pc <= 0.2, l[s]), (-1, po <= 0.2 and pc >= 0.8, h[s])):
            if not cond:
                continue
            thr = lvl - side * 0.1 * atr[s]
            armed, ext = False, None
            for t in range(sim.T - 1):
                if not armed:
                    if (side > 0 and sim.l[d, t] <= thr) or (side < 0 and sim.h[d, t] >= thr):
                        armed = True
                        ext = sim.l[d, :t + 1].min() if side > 0 else sim.h[d, :t + 1].max()
                    continue
                ext = min(ext, sim.l[d, t]) if side > 0 else max(ext, sim.h[d, t])
                if (side > 0 and sim.h[d, t] >= lvl) or (side < 0 and sim.l[d, t] <= lvl):
                    e = sim.stop_fill(d, t, side, lvl)
                    r = sim.run(d, t, side, e, ext * (1 - side * 0.0002))
                    if r is not None:
                        out.append((d, r))
                    break
    return out


def pinball(S, sim):
    o, h, l, c, rng, atr = daily(S)
    d1 = pd.Series(c).diff()
    up, dn = d1.clip(lower=0), (-d1).clip(lower=0)
    rsi = (100 - 100 / (1 + up.ewm(alpha=1 / 3).mean() / dn.ewm(alpha=1 / 3).mean())).to_numpy()
    out = []
    for d in range(5, len(c)):
        s = d - 1
        side = 1 if rsi[s] < 30 else (-1 if rsi[s] > 70 else 0)
        if not side:
            continue
        fh, fl = sim.h[d, :60].max(), sim.l[d, :60].min()
        t, sd = first_cross(sim.h, sim.l, d, 60, sim.T - 1, fh if side > 0 else None, fl if side < 0 else None)
        if t is None or sd != side:
            continue
        e = sim.stop_fill(d, t, side, fh if side > 0 else fl)
        r = sim.run(d, t, side, e, fl if side > 0 else fh)
        if r is not None:
            out.append((d, r))
    return out


def turtle_soup(S, sim, plus1=False):
    o, h, l, c, rng, atr = daily(S)
    out = []
    for d in range(25, len(c)):
        for side in (1, -1):
            px = l if side > 0 else h
            win = px[d - 20:d]
            j = int(np.argmin(win) if side > 0 else np.argmax(win))
            prior = win[j]
            age = 20 - j
            if age < (3 if plus1 else 4):
                continue
            if plus1:  # day d-1 closed beyond the prior extreme; day d buy stop at the prior extreme
                win2 = px[d - 21:d - 1]
                p2 = win2.min() if side > 0 else win2.max()
                if not ((side > 0 and c[d - 1] <= p2) or (side < 0 and c[d - 1] >= p2)):
                    continue
                lvl = p2
                t, sd = first_cross(sim.h, sim.l, d, 0, sim.T - 1, lvl if side > 0 else None, lvl if side < 0 else None)
                if t is None:
                    continue
                stop = min(l[d - 1], sim.l[d, :t + 1].min()) if side > 0 else max(h[d - 1], sim.h[d, :t + 1].max())
                e = sim.stop_fill(d, t, side, lvl)
            else:  # today trades through the prior extreme, then a stop entry back at it (+0.05 ATR)
                armed, t_arm = False, None
                lvl = prior + side * 0.05 * atr[d - 1]
                t = None
                for tt in range(sim.T - 1):
                    if not armed:
                        if (side > 0 and sim.l[d, tt] < prior) or (side < 0 and sim.h[d, tt] > prior):
                            armed = True
                        continue
                    if (side > 0 and sim.h[d, tt] >= lvl) or (side < 0 and sim.l[d, tt] <= lvl):
                        t = tt
                        break
                if t is None:
                    continue
                stop = sim.l[d, :t + 1].min() if side > 0 else sim.h[d, :t + 1].max()
                e = sim.stop_fill(d, t, side, lvl)
            r = sim.run(d, t, side, e, stop * (1 - side * 0.0002))
            if r is not None:
                out.append((d, r))
    return out


def baltussen(S, k_cost, thr_sigma=0.0):
    c = S["c"]
    pc = np.r_[np.nan, c[:-1, -1]]
    r_sig = c[:, 359] / pc - 1          # prior close -> 15:30 (bar 15:29 close)
    r_last = c[:, -1] / c[:, 359] - 1
    sd = pd.Series(c[:, -1]).pct_change().rolling(20).std().shift(1).to_numpy()
    m = np.isfinite(r_sig) & np.isfinite(sd) & (np.abs(r_sig) > thr_sigma * sd)
    cost = 2 * (k_cost.half_spread + k_cost.entry_slip + k_cost.taker)
    return [(d, (np.sign(r_sig[d]) * r_last[d] - cost) * 1e4) for d in np.where(m)[0]]


def rep(name, mkt, days, res, unit="R"):
    if not res:
        print(f"  {mkt:4s} {name:34s} n=0"); return []
    df = pd.DataFrame(res, columns=["d", "r"])
    df["day"] = days[df.d.to_numpy()]
    out = []
    for per, g in (("dev", df[df.day < DEV_END]), ("hold", df[df.day >= DEV_END])):
        r = g.r.to_numpy()
        t = r.mean() / r.std() * np.sqrt(len(r)) if len(r) > 2 and r.std() > 0 else np.nan
        out.append(f"{per} n={len(r):4d} {r.mean() if len(r) else np.nan:+.3f}{unit} t={t:+.2f}")
    print(f"  {mkt:4s} {name:34s} " + " | ".join(out))
    return df.assign(mkt=mkt, strat=name)


def main():
    mk = {"NDX": (lambda: duka.load("USATECHIDXUSD"), "index"), "SPX": (lambda: duka.load("USA500IDXUSD"), "index"),
          "BTC": (lambda: flowdata.load("BTCUSDT"), "crypto"), "ETH": (lambda: flowdata.load("ETHUSDT"), "crypto")}
    allr = []
    for mkt, (ld, cls) in mk.items():
        df = ld()
        df = df[~df.index.duplicated()].sort_index()
        k = B.CLASS_COSTS[cls]
        cost_side = k.half_spread + k.entry_slip + k.taker
        days, S = sessions(df)                      # NY session for every market
        sim = Sim(S, k)
        print(f"\n===== {mkt} (NY session, {len(days)} days)")
        # 1. noise-area refinements (NY session; for crypto also the 24h UTC day)
        o, h, l, c, rng, atr = daily(S)
        nr4 = np.r_[False, [rng[i] <= rng[max(0, i - 3):i + 1].min() for i in range(len(rng) - 1)]]
        nr7 = np.r_[False, [rng[i] <= rng[max(0, i - 6):i + 1].min() for i in range(len(rng) - 1)]]
        for vm in (1.0, 1.5):
            pos = noise_area(days, S, mult=vm)
            r, turn = pnl(pos, S["c"], cost=cost_side)
            act = np.abs(pos).sum(1) > 0
            for flt, m in (("all", act), ("NR4 days", act & nr4), ("NR7 days", act & nr7)):
                allr.append(rep(f"noise VM{vm} 30m [{flt}] bp/day", mkt, days,
                                [(d, r[d] * 1e4) for d in np.where(m)[0]], "bp"))
        allr.append(rep("ID/NR4 straddle + SAR", mkt, days, id_nr4(S, sim)))
        allr.append(rep("HV<0.5 & (ID|NR4) straddle + SAR", mkt, days, id_nr4(S, sim, hv_filter=True)))
        allr.append(rep("IB breakout -> 1x ext, stop mid", mkt, days, ib(S, sim, "break")))
        allr.append(rep("failed IB fade -> other edge", mkt, days, ib(S, sim, "fail")))
        allr.append(rep("80% rule (30m)", mkt, days, rule80(S, sim)))
        allr.append(rep("80-20", mkt, days, r8020(S, sim)))
        allr.append(rep("momentum pinball (day trade)", mkt, days, pinball(S, sim)))
        allr.append(rep("turtle soup", mkt, days, turtle_soup(S, sim)))
        allr.append(rep("turtle soup +1", mkt, days, turtle_soup(S, sim, plus1=True)))
        for th in (0.0, 0.5):
            allr.append(rep(f"Baltussen last-30m |r|>{th}sd (bp)", mkt, days, baltussen(S, k, th), "bp"))
    allr = [a for a in allr if isinstance(a, pd.DataFrame)]
    t = pd.concat(allr)
    t.to_csv("data/pro2_trades.csv", index=False)
    print("\nPOOLED across markets (R strategies):")
    for s, g in t[~t.strat.str.contains("bp")].groupby("strat"):
        dv, ho = g[g.day < DEV_END].r, g[g.day >= DEV_END].r
        tt = lambda x: x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 2 else np.nan
        print(f"  {s:36s} dev n={len(dv):4d} {dv.mean():+.3f}R t={tt(dv):+.2f} | hold n={len(ho):4d} {ho.mean():+.3f}R t={tt(ho):+.2f}")


if __name__ == "__main__":
    main()
