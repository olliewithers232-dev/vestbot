"""Workshop step 1 (brain F51): put every strategy that survived dev AND holdout on one daily P&L
scale and ask what a funded account can do with the combination.
Streams (all costs included, % of account per day):
  cascade  cascade_fast BTC+ETH longs (30m candle > 2 ATR, vol > 5x median, 1.5R)   at 1% risk/trade
  wick     8x flush wick limit at the zone bottom, longs, 2R (F35)                at 1% risk/trade
  noiseE   noise-area ETH, 24h UTC, 60m checks (F48)                              at 1x notional
  noiseN   noise-area NDX, NY session, 30m checks (F48)                           at 1x notional
  tom      NDX turn of month: last-session close -> 3rd session close (F40)       at 1x notional
  smc      1h breaker + daily bias, 3R, BTC+ETH (F49, weak)                       at 1% risk/trade
Run: python -m vestbot.research_portfolio
"""
import numpy as np
import pandas as pd

from vestbot import backtest as B
from vestbot import duka, flowdata
from vestbot.research_pro import noise_area, pnl, sessions
from vestbot.strats import crypto as CR
from vestbot.strats import flowflip as FF

DEV_END = pd.Timestamp("2026-07-01")


def daily_from_trades(tr, risk_pct=1.0):
    t = pd.to_datetime(tr["time"])
    t = t.dt.tz_convert("UTC").dt.tz_localize(None) if t.dt.tz is not None else t
    return (tr["r"].to_numpy() * risk_pct / 100 * 1).__class__(tr["r"].to_numpy() * risk_pct / 100) if False else \
        pd.Series(tr["r"].to_numpy() * risk_pct / 100, index=t.dt.normalize()).groupby(level=0).sum()


def main():
    S = {}
    ck = B.CLASS_COSTS["crypto"]
    casc, wick = [], []
    for sym in ("BTCUSDT", "ETHUSDT"):
        df = flowdata.load(sym)
        df = df[~df.index.duplicated()].sort_index()
        sig = CR.signals_shock(df[["o", "h", "l", "c", "v"]], tf=30, k=2.0, mode="cont", vol_mult=5.0)
        sig = sig[sig.side > 0]
        casc.append(B.simulate(df, sig, target_r=1.5, max_bars=960, costs=ck))
        ws = FF.signals_wick(df, move_k=8.0, limit_at="bottom", fill_from=1, sides="long")
        wick.append(FF.simulate_wick(df, ws, target_r=2.0))
        if sym == "ETHUSDT":
            days, Ss = sessions(df, start="00:00", n_min=1440, tz="UTC")
            r, _ = pnl(noise_area(days, Ss, check_every=60, first_check=60), Ss["c"], cost=ck.half_spread + ck.entry_slip + ck.taker)
            S["noiseE"] = pd.Series(r, index=days)
    S["cascade"] = daily_from_trades(pd.concat(casc))
    S["wick"] = daily_from_trades(pd.concat(wick))
    ki = B.CLASS_COSTS["index"]
    nd = duka.load("USATECHIDXUSD")
    nd = nd[~nd.index.duplicated()].sort_index()
    days, Sn = sessions(nd)
    r, _ = pnl(noise_area(days, Sn), Sn["c"], cost=ki.half_spread + ki.entry_slip + ki.taker)
    S["noiseN"] = pd.Series(r, index=days)
    c = pd.Series(Sn["c"][:, -1], index=days)
    m = days.to_period("M")
    rk = pd.Series(1, index=days).groupby(m).cumcount().to_numpy()
    rkr = pd.Series(1, index=days).groupby(m).cumcount(ascending=False).to_numpy()
    tom = {}
    for i in np.where(rkr == 0)[0]:
        if i + 3 < len(days) and rk[i + 3] == 2:
            tom[days[i + 3]] = c.iloc[i + 3] / c.iloc[i] - 1 - 2 * (ki.half_spread + ki.entry_slip + ki.taker)
    S["tom"] = pd.Series(tom)
    sm = pd.read_parquet("data/smc2_trades.parquet")
    sm = sm[(sm.fam == "A") & (sm.tf == 60) & (sm.entry == "brk") & (sm.flt == "bias") & (sm.target == "r3")
            & sm.mkt.isin(["BTC", "ETH"])].drop_duplicates(["mkt", "time", "side"])
    S["smc"] = daily_from_trades(sm)

    idx = pd.date_range("2025-01-15", "2026-11-30", freq="D")
    D = pd.DataFrame({k: v.reindex(idx).fillna(0.0) for k, v in S.items()})
    pd.set_option("display.width", 200)
    print("per-stream daily stats (% of account; trades at 1% risk, noise/tom at 1x notional):")
    for per, g in (("dev", D[D.index < DEV_END]), ("hold", D[D.index >= DEV_END])):
        st = pd.DataFrame({"mean%/day": g.mean() * 100, "sd%": g.std() * 100,
                           "sharpe": g.mean() / g.std() * np.sqrt(365), "active days": (g != 0).sum()})
        print(f"\n[{per}]\n" + st.round(3).to_string())
    print("\ncorrelation of daily P&L (all days):\n" + D.corr().round(2).to_string())
    # equal-risk portfolio of the evidence-backed streams (exclude smc = weak), scale each to the same vol on DEV
    core = ["cascade", "wick", "noiseE", "noiseN", "tom"]
    w = 1 / D[D.index < DEV_END][core].std()
    w = w / w.sum()
    P = (D[core] * w).sum(1)
    for name, ser in (("equal-risk core", P), ("core + smc", (D[core + ["smc"]] * (1 / D[D.index < DEV_END][core + ['smc']].std()).pipe(lambda x: x / x.sum())).sum(1))):
        for per, g in (("dev", ser[ser.index < DEV_END]), ("hold", ser[ser.index >= DEV_END])):
            print(f"{name:16s} {per}: Sharpe {g.mean() / g.std() * np.sqrt(365):+.2f}  mean {g.mean() * 1e4:+.2f}bp/day  sd {g.std() * 1e4:.1f}bp")
    print("\nweights (of a unit of risk):", w.round(3).to_dict())
    # funded-account sizing: scale the core portfolio so its worst historical drawdown uses 75% of the buffer
    eq = P.cumsum()
    mdd = (eq.cummax() - eq).max()
    for acct, dd in ((5000, 0.04), (500, 0.02)):
        k = 0.75 * dd / mdd
        print(f"${acct:,} account ({dd:.0%} static DD): scale x{k:.2f} -> worst DD {k * mdd:.2%}, "
              f"dev ${k * P[P.index < DEV_END].mean() * acct:+.2f}/day, hold ${k * P[P.index >= DEV_END].mean() * acct:+.2f}/day")
    print("single-stream weights at that scale (multiply: % risk per trade or x notional):",
          (w * (0.75 * 0.04 / mdd)).round(3).to_dict())
    D.to_csv("data/portfolio_daily.csv")


if __name__ == "__main__":
    main()
