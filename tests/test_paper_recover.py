"""Offline tests for paper.Engine.recover (outage replay of an open position)."""
from types import SimpleNamespace

import pandas as pd

from vestbot.paper import MIN, Engine


def _stub(pos, bars, last_eq):
    closed = []
    st = SimpleNamespace(q=lambda sql, args=(): [{"m": last_eq}])
    eng = SimpleNamespace(acct=SimpleNamespace(positions={"X": pos}), bars={"X": bars}, store=st,
                          close_position=lambda s, reason, ms, px=None, maker=False: closed.append((reason, ms, px)))
    return eng, closed


def _bars(t0, rows):
    df = pd.DataFrame(rows, columns=["o", "h", "l", "c"])
    df["ts"] = [t0 + i * MIN for i in range(len(df))]
    df["v"] = 1.0
    return df


T0 = 1_800_000_000_000 // MIN * MIN


def test_stop_during_outage():
    pos = dict(side=1, stop=95.0, target=120.0, opened_ms=T0, max_minutes=600)
    b = _bars(T0, [(100, 101, 99, 100)] * 5 + [(98, 99, 94, 95)] + [(96, 97, 90, 91)])
    eng, closed = _stub(pos, b, T0 + 2 * MIN)
    Engine.recover(eng, "X")
    assert closed and closed[0][0].startswith("stop") and closed[0][1] // MIN * MIN == T0 + 5 * MIN
    assert abs(closed[0][2] - 95 * (1 - 0.00035)) < 1e-9


def test_time_exit_at_max_minutes():
    pos = dict(side=1, stop=50.0, target=None, opened_ms=T0 + 332, max_minutes=10)
    b = _bars(T0, [(100 + i, 101 + i, 99 + i, 100 + i) for i in range(15)])
    eng, closed = _stub(pos, b, T0 + 3 * MIN)
    Engine.recover(eng, "X")
    assert closed[0][0].startswith("time") and closed[0][1] == T0 + 10 * MIN and abs(closed[0][2] - 110 * (1 - 0.00005)) < 1e-9


def test_nothing_hit_keeps_position():
    pos = dict(side=-1, stop=110.0, target=90.0, opened_ms=T0, max_minutes=600)
    b = _bars(T0, [(100, 102, 98, 100)] * 20)
    eng, closed = _stub(pos, b, T0)
    Engine.recover(eng, "X")
    assert closed == []
