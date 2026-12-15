"""Smart Money Concepts (SMC / ICT) as mechanical, look-ahead-free rules.

One configurable REVERSAL pipeline (the user's own process: a flush into liquidity, a flip, an entry
on the retrace) plus a CONTINUATION model:

  liquidity source (where the resting stops are)
      swing  : confirmed fractal swing lows/highs on the setup timeframe (n bars each side)
      eq     : equal lows/highs: two confirmed swings within 0.15 ATR of each other (a pool)
      pd     : previous UTC day's low/high
      asia   : the Asia range (00:00-06:00 UTC) low/high, live 06:00-21:00 UTC (ICT 'Power of 3')
      htf    : confirmed 1h fractal swings (higher-timeframe liquidity)
  sweep    : a bar trades through the level and a close back inside follows within 2 bars
             (else it was a real breakdown and the setup is dropped)
  trigger
      choch  : change of character: a close beyond the last confirmed opposite swing (the last
               lower high, for a long) within `win` bars of the reclaim
      ifvg   : inversion FVG: a close through the most recent FVG of the sweep leg (a bearish FVG
               closed above flips to support, for a long)
  entry (resting LIMIT, maker fee 0; live from the bar after the trigger closes)
      fvg    : top of the most recent FVG of the displacement leg (first touch)
      fvg_ce : its midpoint ('consequent encroachment')
      ob     : top of the order block (the last down-close candle at or before the sweep low)
      ote    : 70.5% retracement of the displacement leg ('optimal trade entry')
      brk    : breaker: the top of the last up-close candle before the sweep leg began
  stop: beyond the sweep extreme by 0.1 ATR.  targets: r2 / r3 / liq (the next opposite liquidity:
        the most recent confirmed swing beyond the leg extreme; 3R if none or under 1.5R).

Continuation (BOS + FVG): a close beyond the last confirmed swing in the direction of the
structure (higher low then higher high, for a long) -> limit at the top of the leg's latest FVG,
stop beyond the leg origin.

Every setup carries features measured at or before the trigger bar (never later), for slicing:
hour/killzone, sweep depth (ATR), displacement (largest body in the leg / ATR), sweep-bar volume
ratio, sweep-bar aggressor share (flow data, crypto), level age, risk in bp.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ENTRIES = ("fvg", "fvg_ce", "ob", "ote", "brk")


def resample(df1m: pd.DataFrame, tf: int) -> pd.DataFrame:
    agg = {"o": "first", "h": "max", "l": "min", "c": "last", "v": "sum"}
    if "buy_v" in df1m:
        agg["buy_v"] = "sum"
    b = df1m.resample(f"{tf}min", label="left", closed="left").agg(agg).dropna(subset=["o"])
    return b


def _swings(h: np.ndarray, l: np.ndarray, n: int):
    """Fractal swings. Returns arrays of (bar, price, confirm_bar) for highs and lows."""
    hs = pd.Series(h).rolling(2 * n + 1, center=True).max().to_numpy()
    ls = pd.Series(l).rolling(2 * n + 1, center=True).min().to_numpy()
    hi = np.where(h == hs)[0]
    lo = np.where(l == ls)[0]
    return hi, lo


def _atr(b: pd.DataFrame, n=14) -> np.ndarray:
    h, l, c = b.h.to_numpy(), b.l.to_numpy(), b.c.to_numpy()
    pc = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    return pd.Series(tr).rolling(n, min_periods=5).mean().to_numpy()


def _levels(b: pd.DataFrame, src: str, side: int, n: int, atr: np.ndarray, df1m: pd.DataFrame):
    """Liquidity levels for a LONG setup (side=+1: lows that get swept) or SHORT (side=-1: highs).
    Returns a list of (valid_from_bar, valid_to_bar, price, birth_bar)."""
    N = len(b)
    h, l = b.h.to_numpy(), b.l.to_numpy()
    t = b.index
    out = []
    if src in ("swing", "eq"):
        hi, lo = _swings(h, l, n)
        piv = lo if side > 0 else hi
        px = l if side > 0 else h
        if src == "swing":
            for j in piv:
                if j + n < N:
                    out.append((j + n, min(N - 1, j + n + 288), px[j], j))
        else:
            prev: list[int] = []
            for j in piv:
                if j + n >= N:
                    continue
                for p in prev[-6:]:
                    if j - p >= 3 and np.isfinite(atr[j]) and abs(px[j] - px[p]) <= 0.15 * atr[j]:
                        lvl = min(px[j], px[p]) if side > 0 else max(px[j], px[p])
                        out.append((j + n, min(N - 1, j + n + 288), lvl, p))
                        break
                prev.append(j)
    elif src in ("pd", "asia"):
        day = t.normalize()
        if src == "pd":
            g = b.groupby(day)
            ext = (g.l.min() if side > 0 else g.h.max()).shift(1)  # previous day's extreme
            for d, v in ext.dropna().items():
                idx = np.where(day == d)[0]
                if len(idx):
                    out.append((idx[0], idx[-1], v, idx[0]))
        else:
            hrs = t.hour
            asia = b[(hrs < 6)]
            g = asia.groupby(asia.index.normalize())
            ext = g.l.min() if side > 0 else g.h.max()
            for d, v in ext.items():
                idx = np.where((day == d) & (hrs >= 6) & (hrs < 21))[0]
                if len(idx):
                    out.append((idx[0], idx[-1], v, idx[0]))
    elif src == "htf":
        hb = resample(df1m, 60)
        hi, lo = _swings(hb.h.to_numpy(), hb.l.to_numpy(), 3)
        piv = lo if side > 0 else hi
        px = hb.l.to_numpy() if side > 0 else hb.h.to_numpy()
        for j in piv:
            if j + 3 >= len(hb):
                continue
            conf_t = hb.index[j + 3] + pd.Timedelta(hours=1)  # confirmed when bar j+3 closes
            k = int(t.searchsorted(conf_t))
            if k < N:
                out.append((k, min(N - 1, k + 576), px[j], int(t.searchsorted(hb.index[j]))))
    return sorted(out)


def reversal_setups(df1m: pd.DataFrame, tf=5, src="swing", trigger="choch", n=3, win=24,
                    side_set=(1, -1), killzone=None) -> pd.DataFrame:
    """All reversal setups. One row per (setup); entry variants as columns lim_<entry>."""
    b = resample(df1m, tf)
    N = len(b)
    o, h, l, c, v = (b[k].to_numpy() for k in ("o", "h", "l", "c", "v"))
    buy = b["buy_v"].to_numpy() if "buy_v" in b else None
    atr = _atr(b)
    vavg = pd.Series(v).rolling(50, min_periods=10).mean().shift(1).to_numpy()
    hi_p, lo_p = _swings(h, l, n)
    t1m = df1m.index
    rows = []
    for side in side_set:
        lv = _levels(b, src, side, n, atr, df1m)
        # confirmed opposite swings (for CHoCH) and same-side swings, by confirm bar
        opp = hi_p if side > 0 else lo_p   # for a long: swing highs
        opp_conf = opp + n
        li = 0
        active: list[list] = []  # [from, to, price, birth]
        k = 0
        while k < N:
            while li < len(lv) and lv[li][0] <= k:
                active.append(list(lv[li])); li += 1
            active = [a for a in active if a[1] >= k]
            if not active or not np.isfinite(atr[k]):
                k += 1; continue
            # sweep: price trades through a level (long: low below a liquidity low)
            if side > 0:
                hit = [a for a in active if l[k] < a[2] and a[0] < k]
            else:
                hit = [a for a in active if h[k] > a[2] and a[0] < k]
            if not hit:
                k += 1; continue
            lvl = min(a[2] for a in hit) if side > 0 else max(a[2] for a in hit)
            birth = min(a[3] for a in hit)
            for a in hit:
                active.remove(a)
            # reclaim within 2 bars (close back on the right side of the level)
            rk = -1
            for j in range(k, min(k + 3, N)):
                if (side > 0 and c[j] > lvl) or (side < 0 and c[j] < lvl):
                    rk = j; break
            if rk < 0:
                k += 1; continue
            ext_bar = k + int(np.argmin(l[k:rk + 1]) if side > 0 else np.argmax(h[k:rk + 1]))
            ext = l[ext_bar] if side > 0 else h[ext_bar]
            a_k = atr[k]
            # trigger
            tb, zone = -1, None
            if trigger == "choch":
                cand = opp[(opp_conf <= rk) & (opp < ext_bar)]
                ref = None
                for j in cand[::-1]:
                    p = h[j] if side > 0 else l[j]
                    if (side > 0 and p > c[rk]) or (side < 0 and p < c[rk]):
                        ref = p; break
                if ref is None:
                    k = rk + 1; continue
                for j in range(rk, min(rk + win, N)):
                    if (side > 0 and l[j] < ext) or (side < 0 and h[j] > ext):
                        ext_bar, ext = j, (l[j] if side > 0 else h[j])
                        if abs(ext - lvl) > 1.5 * a_k:
                            break
                    if (side > 0 and c[j] > ref) or (side < 0 and c[j] < ref):
                        tb = j; break
            else:  # ifvg: the latest opposite FVG formed in the sweep leg (<=30 bars before)
                z = None
                for m in range(ext_bar, max(ext_bar - 30, 2), -1):
                    if side > 0 and h[m] < l[m - 2]:
                        z = (h[m], l[m - 2]); break       # bearish FVG zone (bottom, top)
                    if side < 0 and l[m] > h[m - 2]:
                        z = (h[m - 2], l[m]); break       # bullish FVG zone (bottom, top)
                if z is None:
                    k = rk + 1; continue
                for j in range(rk, min(rk + win, N)):
                    if (side > 0 and l[j] < ext) or (side < 0 and h[j] > ext):
                        ext_bar, ext = j, (l[j] if side > 0 else h[j])
                        if abs(ext - lvl) > 1.5 * a_k:
                            break
                    if (side > 0 and c[j] > z[1]) or (side < 0 and c[j] < z[0]):
                        tb, zone = j, z; break
            if tb < 0:
                k = rk + 1; continue
            # entry zones from the displacement leg ext_bar..tb
            leg_hi = h[ext_bar:tb + 1].max() if side > 0 else l[ext_bar:tb + 1].min()
            lim = {}
            for m in range(tb, ext_bar + 1, -1):
                if side > 0 and l[m] > h[m - 2]:
                    lim["fvg"], lim["fvg_ce"] = l[m], (l[m] + h[m - 2]) / 2; break
                if side < 0 and h[m] < l[m - 2]:
                    lim["fvg"], lim["fvg_ce"] = h[m], (h[m] + l[m - 2]) / 2; break
            for m in range(ext_bar, max(ext_bar - 6, 0), -1):
                if (side > 0 and c[m] < o[m]) or (side < 0 and c[m] > o[m]):
                    lim["ob"] = h[m] if side > 0 else l[m]; break
            lim["ote"] = leg_hi - side * 0.705 * abs(leg_hi - ext)
            for m in range(ext_bar - 1, max(ext_bar - 40, 0), -1):
                if (side > 0 and c[m] > o[m]) or (side < 0 and c[m] < o[m]):
                    lim["brk"] = h[m] if side > 0 else l[m]; break
            if trigger == "ifvg" and zone is not None:
                lim["ifvg"] = zone[1] if side > 0 else zone[0]
            stop = ext - side * 0.1 * a_k
            # next opposite liquidity beyond the leg extreme (confirmed by tb)
            cand = opp[(opp_conf <= tb)]
            liq = np.nan
            for j in cand[::-1]:
                p = h[j] if side > 0 else l[j]
                if (side > 0 and p > leg_hi) or (side < 0 and p < leg_hi):
                    liq = p; break
            t_close = b.index[tb] + pd.Timedelta(minutes=tf)
            ny = t_close.tz_convert("America/New_York")
            hm = ny.hour * 60 + ny.minute
            kz = ("lon" if 120 <= hm < 300 else "nyam" if 510 <= hm < 660 else
                  "nypm" if 810 <= hm < 960 else "none")
            body = np.abs(c[ext_bar:tb + 1] - o[ext_bar:tb + 1]).max() / a_k
            sv = np.nan
            if buy is not None and v[k:rk + 1].sum() > 0:
                agg = buy[k:rk + 1].sum() / v[k:rk + 1].sum()
                sv = (1 - agg) if side > 0 else agg  # aggressor share AGAINST our side at the sweep
            lf = np.nan
            if buy is not None and v[ext_bar:tb + 1].sum() > 0:
                bs = buy[ext_bar:tb + 1].sum() / v[ext_bar:tb + 1].sum()
                lf = bs if side > 0 else 1 - bs  # aggressor share WITH our side in the flip leg
            row = dict(idx=int(t1m.searchsorted(t_close)), time=t_close, side=side, stop=stop,
                       sweep_t=b.index[k], birth_t=b.index[birth], leg_flow=lf, n_hit=len(hit),
                       px=c[tb], liq=liq, leg_ext=leg_hi, kz=kz, hour=t_close.hour,
                       depth_atr=abs(lvl - ext) / a_k, disp_atr=body,
                       vol_ratio=v[k:rk + 1].max() / vavg[k] if vavg[k] > 0 else np.nan,
                       against_share=sv, age=k - birth, bars_to_trigger=tb - rk, atr_bp=1e4 * a_k / c[tb])
            for e in ENTRIES + ("ifvg",):
                row[f"lim_{e}"] = lim.get(e, np.nan)
            rows.append(row)
            k = tb + 1
    df = pd.DataFrame(rows)
    if len(df) and killzone:
        df = df[df.kz.isin(killzone)]
    return df.sort_values("idx").reset_index(drop=True) if len(df) else df


def continuation_setups(df1m: pd.DataFrame, tf=5, n=3) -> pd.DataFrame:
    """BOS + FVG: in an up-structure (last confirmed swing low higher than the one before), a close
    above the last confirmed swing high = BOS; limit at the top of the latest FVG of the leg from
    the last swing low; stop below that swing low (0.1 ATR). Mirror for shorts."""
    b = resample(df1m, tf)
    N = len(b)
    o, h, l, c = (b[k].to_numpy() for k in ("o", "h", "l", "c"))
    atr = _atr(b)
    hi_p, lo_p = _swings(h, l, n)
    t1m = df1m.index
    rows = []
    for side in (1, -1):
        same = lo_p if side > 0 else hi_p    # structure points we protect (higher lows)
        opp = hi_p if side > 0 else lo_p     # the swing we break
        used = set()
        for k in range(50, N):
            if not np.isfinite(atr[k]):
                continue
            s_c = same[same + n <= k]
            o_c = opp[opp + n <= k]
            if len(s_c) < 2 or len(o_c) < 1:
                continue
            s1, s0 = s_c[-1], s_c[-2]
            px = l if side > 0 else h
            if not ((side > 0 and px[s1] > px[s0]) or (side < 0 and px[s1] < px[s0])):
                continue
            ob = o_c[-1]
            ref = h[ob] if side > 0 else l[ob]
            if ob in used or ob < s1 - 40:
                continue
            if not ((side > 0 and c[k] > ref and c[k - 1] <= ref) or (side < 0 and c[k] < ref and c[k - 1] >= ref)):
                continue
            used.add(ob)
            lim = np.nan
            for m in range(k, s1 + 1, -1):
                if side > 0 and l[m] > h[m - 2]:
                    lim = l[m]; break
                if side < 0 and h[m] < l[m - 2]:
                    lim = h[m]; break
            if not np.isfinite(lim):
                continue
            t_close = b.index[k] + pd.Timedelta(minutes=tf)
            ny = t_close.tz_convert("America/New_York")
            hm = ny.hour * 60 + ny.minute
            kz = ("lon" if 120 <= hm < 300 else "nyam" if 510 <= hm < 660 else
                  "nypm" if 810 <= hm < 960 else "none")
            rows.append(dict(idx=int(t1m.searchsorted(t_close)), time=t_close, side=side,
                             stop=px[s1] - side * 0.1 * atr[k], lim_fvg=lim, px=c[k], kz=kz,
                             hour=t_close.hour, disp_atr=abs(c[k] - o[k]) / atr[k], atr_bp=1e4 * atr[k] / c[k]))
    df = pd.DataFrame(rows)
    return df.sort_values("idx").reset_index(drop=True) if len(df) else df
