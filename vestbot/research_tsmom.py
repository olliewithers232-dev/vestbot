"""Queue #25 (brain F61): multi-lookback Donchian / time-series-momentum ensemble with vol targeting on BTC/ETH
daily (Binance spot bulk data, 2017-08..2026-11; data/daily/<SYM>_1d.parquet). Spec fixed in advance from the
literature (brain/research_backtest_failure.md), no tuning:
  for L in (10, 20, 60, 120, 250): long when the close breaks above the previous L days' highest close, flat
  again when it breaks below the previous L/2 days' lowest close; long/short mirrors it (short below the
  previous L-day low, cover above the previous L/2-day high). (Bug fixed 2026-12-17: the first run included
  today's close in the channel, so exits could never trigger.)
  position = mean of the 5 signals x (20% annual vol target / 20-day realized vol), capped at 1x; resize only
  when the change exceeds 20% of the current position; decided at the daily close, executed at the next close
  costs: Vest crypto (taker 1bp + half spread 0.5bp + slippage 1bp) per unit traded; perp funding 10.95%/yr paid
  on long notional (received on short), as Vest's base rate
Periods: dev 2017-08..2026-06, holdout 2026-07..2026-11. Run: python -m vestbot.research_tsmom
"""
import numpy as np
import pandas as pd

LOOKS = (10, 20, 60, 120, 250)
COST = 0.0001 + 0.00005 + 0.0001
FUND = 0.1095 / 365
DEV_END = pd.Timestamp("2026-07-01")


def load(sym):
    d = pd.read_parquet(f"data/daily/{sym}_1d.parquet")
    d.index = pd.to_datetime(d.ts, unit="ms")
    return d[["o", "h", "l", "c", "v"]]


def signals(c: pd.Series, both: bool) -> pd.Series:
    sigs = []
    for L in LOOKS:
        # BUGFIX: channels from the PREVIOUS days only (today's close inside the window made exits impossible)
        p = c.shift(1)
        hi, lo = p.rolling(L).max(), p.rolling(L).min()
        hi2, lo2 = p.rolling(L // 2).max(), p.rolling(L // 2).min()
        s = np.zeros(len(c))
        st = 0
        for i in range(len(c)):
            if np.isnan(hi.iloc[i]):
                continue
            x = c.iloc[i]
            if st == 1 and x < lo2.iloc[i]:
                st = 0
            elif st == -1 and x > hi2.iloc[i]:
                st = 0
            if st == 0:
                if x > hi.iloc[i]:
                    st = 1
                elif both and x < lo.iloc[i]:
                    st = -1
            s[i] = st
        sigs.append(s)
    return pd.Series(np.mean(sigs, axis=0), index=c.index)


def backtest(d, both, funding=True, target=0.20):
    c = d["c"]
    r = c.pct_change()
    vol = r.rolling(20).std() * np.sqrt(365)
    want = (signals(c, both) * (target / vol)).clip(-1, 1).fillna(0)
    pos = np.zeros(len(c))
    cur = 0.0
    for i, w in enumerate(want.to_numpy()):
        if abs(w - cur) > 0.2 * max(abs(cur), 1e-9) or (w == 0 and cur != 0):
            cur = w
        pos[i] = cur
    pos = pd.Series(pos, index=c.index)
    held = pos.shift(1).fillna(0)                      # decided at close t, earns from t to t+1
    ret = held * r - pos.diff().abs().fillna(0) * COST
    if funding:
        ret -= held * FUND                             # longs pay, shorts receive
    return ret.fillna(0), pos


def stats(x: pd.Series) -> dict:
    yrs = len(x) / 365
    sh = x.mean() / x.std() * np.sqrt(365) if x.std() > 0 else np.nan
    eq = (1 + x).cumprod()
    return dict(ann=round(100 * ((eq.iloc[-1]) ** (1 / yrs) - 1), 1), vol=round(100 * x.std() * np.sqrt(365), 1),
                sharpe=round(sh, 2), t=round(sh * np.sqrt(yrs), 2), maxdd=round(100 * (1 - eq / eq.cummax()).max(), 1),
                years=round(yrs, 1))


def main():
    pd.set_option("display.width", 200)
    allr = {}
    for sym in ("BTCUSDT", "ETHUSDT"):
        d = load(sym)
        bh = d["c"].pct_change().fillna(0)
        print(f"\n===== {sym} {d.index[0]:%Y-%m-%d}..{d.index[-1]:%Y-%m-%d}")
        print(f"  buy & hold          dev {stats(bh[bh.index < DEV_END])}  hold {stats(bh[bh.index >= DEV_END])}")
        for both in (False, True):
            for fund in (True, False):
                ret, pos = backtest(d, both, fund)
                lbl = f"{'long/short' if both else 'long-only':10s} {'+funding' if fund else 'no fund.':9s}"
                dv, ho = ret[ret.index < DEV_END], ret[ret.index >= DEV_END]
                print(f"  {lbl} dev {stats(dv)} | hold ret {100 * ((1 + ho).prod() - 1):+.1f}% sharpe {stats(ho)['sharpe']} "
                      f"| time in market {100 * (pos != 0).mean():.0f}%")
                if fund:
                    allr[(sym, both)] = ret
                    by = ret.groupby(ret.index.year).apply(lambda x: x.mean() / x.std() * np.sqrt(365) if x.std() > 0 else np.nan)
                    print(f"      Sharpe by year: {by.round(2).to_dict()}")
    for both in (False, True):
        p = (allr[("BTCUSDT", both)] + allr[("ETHUSDT", both)]) / 2
        dv, ho = p[p.index < DEV_END], p[p.index >= DEV_END]
        print(f"\nBTC+ETH 50/50 {'long/short' if both else 'long-only'} +funding: dev {stats(dv)} | hold ret {100 * ((1 + ho).prod() - 1):+.1f}%")
        sub1, sub2 = dv[dv.index < "2021-01-01"], dv[dv.index >= "2021-01-01"]
        print(f"   2017-2020 {stats(sub1)} | 2021-2026H1 {stats(sub2)}")
        # funded-account view: scale to ~5% annual vol
        k = 0.05 / (dv.std() * np.sqrt(365))
        eq = (1 + k * dv).cumprod()
        print(f"   scaled to 5% vol: ann {100 * ((eq.iloc[-1]) ** (365 / len(dv)) - 1):.1f}%/yr, max DD {100 * (1 - eq / eq.cummax()).max():.1f}% "
              f"-> on $5k: ~${5000 * dv.mean() * k:.2f}/day")


if __name__ == "__main__":
    main()
