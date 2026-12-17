"""Offline test for vestbot.trade_forensics (dr1bex plan, step 1): synthetic NDX-like series, a futures
basis of +250 points, known outcomes, and a look-ahead check on the entry bar."""
import numpy as np
import pandas as pd

from vestbot import trade_forensics as TF

BASIS = 250.0


def _series():
    idx = pd.date_range("2026-11-01 00:00", "2026-11-21 00:00", freq="1min", tz="UTC", inclusive="left")
    n = len(idx)
    c = 100 + 0.2 * np.sin(np.arange(n) / 37.0)
    df = pd.DataFrame({"o": c, "h": c + 0.05, "l": c - 0.05, "c": c, "v": 1.0}, index=idx)
    # trade A: long 2026-11-18 10:00 ET = 15:00 UTC; entry bar 99.5..101; then a rise to 112 -> target
    tA = pd.Timestamp("2026-11-18 15:00", tz="UTC")
    df.loc[tA, ["o", "h", "l", "c"]] = [100.0, 101.0, 99.5, 100.5]
    up = df.index[(df.index > tA) & (df.index <= tA + pd.Timedelta(minutes=30))]
    path = np.linspace(100.5, 112.0, len(up))
    df.loc[up, "o"], df.loc[up, "c"] = path, path
    df.loc[up, "h"], df.loc[up, "l"] = path + 0.1, path - 0.1
    # trade B: short 2026-11-19 10:00 ET; then a rise to 106 -> stop
    tB = pd.Timestamp("2026-11-19 15:00", tz="UTC")
    df.loc[tB, ["o", "h", "l", "c"]] = [100.0, 100.6, 99.8, 100.2]
    up = df.index[(df.index > tB) & (df.index <= tB + pd.Timedelta(minutes=30))]
    path = np.linspace(100.2, 106.0, len(up))
    df.loc[up, "o"], df.loc[up, "c"] = path, path
    df.loc[up, "h"], df.loc[up, "l"] = path + 0.1, path - 0.1
    return df, tA, tB


def test_basis_entry_and_outcomes(tmp_path):
    df, tA, tB = _series()
    TF._cache["USATECHIDXUSD"] = df
    csv = tmp_path / "t.csv"
    pd.DataFrame([
        dict(instrument="NQ", trade_date="2026-11-18", entry_time="10:00:30", time_zone="ET", direction="long",
             entry_price=100.5 + BASIS, stop_price=95 + BASIS, target_price=110 + BASIS, exit_price=110 + BASIS),
        dict(instrument="NQ", trade_date="2026-11-19", entry_time="10:00:10", time_zone="ET", direction="short",
             entry_price=100.2 + BASIS, stop_price=105 + BASIS, target_price=90 + BASIS, exit_price=105 + BASIS),
    ]).to_csv(csv, index=False)
    R = TF.run(csv, basis_by_date={"2026-11-18": BASIS, "2026-11-19": BASIS}, with_base=False, verbose=False)
    assert list(R.status) == ["ok", "ok"]
    assert R.entered.all()                      # stated prices sit inside the entry bars once the basis is removed
    assert list(R.replay) == ["target", "stop"]
    assert list(R.claimed) == ["target", "stop"]
    assert 1.70 < R.replay_R.iloc[0] <= 9.5 / 5.5 and -1.2 < R.replay_R.iloc[1] < -1.0   # (110-100.5)/(100.5-95) less costs
    # without the basis the same trades are 'not entered' (prices 250 points away)
    R0 = TF.run(csv, with_base=False, verbose=False)
    assert not R0.entered.any()


def test_context_ignores_the_entry_bar():
    df, tA, _ = _series()
    a = TF.context(df, tA, 1, "et")
    spiked = df.copy()
    spiked.loc[tA, ["h", "c"]] = [500.0, 480.0]    # a huge move inside the entry minute
    b = TF.context(spiked, tA, 1, "et")
    for k in ("move5_z", "move60_z", "vwap_dist", "to_asia_low", "rng24_pos"):
        assert a[k] == b[k] or (np.isnan(a[k]) and np.isnan(b[k])), k


def test_et_sessions():
    t = pd.Timestamp("2026-11-18 15:00", tz="UTC")       # 10:00 ET
    w = _series()[0]
    win = TF.session_windows(w, t, "et")
    assert win["asia"][0] == pd.Timestamp("2026-11-17 23:00", tz="UTC")    # 18:00 ET previous evening
    assert win["asia"][1] == pd.Timestamp("2026-11-18 08:00", tz="UTC")    # 03:00 ET
    assert win["london"][1] == pd.Timestamp("2026-11-18 14:30", tz="UTC")  # 09:30 ET
    assert win["pd"][0] == pd.Timestamp("2026-11-17 14:30", tz="UTC")      # previous RTH 09:30 ET
    late = pd.Timestamp("2026-11-18 23:30", tz="UTC")    # 18:30 ET -> belongs to Nov 19
    assert TF.et_day(late).day == 19
