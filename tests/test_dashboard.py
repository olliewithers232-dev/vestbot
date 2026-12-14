"""Offline tests for the supervision dashboard (temp dirs, synthetic SQLite, no network, no real bots)."""
from __future__ import annotations

import json
import sys
import tempfile
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vestbot import dashboard as D  # noqa: E402
from vestbot import paper as P  # noqa: E402


def make_root(tmp: Path):
    """A fake project root with one bot db holding an open trade, a closed trade and signals."""
    (tmp / "data").mkdir()
    (tmp / "state").mkdir()
    now = int(time.time() * 1000)
    st = P.Store(tmp / "data" / "paper_t.db")
    st.set_meta("risk", {"balance": 5000.0, "risk_pct": 2.0, "dd_pct": 4.0, "daily_stop_pct": 0.0, "cluster_cap": 1})
    st.x("INSERT INTO trades(symbol,side,qty,entry,stop,target,opened_ms,max_minutes,entry_fee,signal_key,status,"
         "exit,exit_ms,exit_reason,exit_fee,pnl,r) VALUES('ETH-PERP',1,1.0,1000,990,1015,?,480,0.1,'k1','closed',"
         "1015,?, 'target',0.1,14.8,1.48)", (now - 7_200_000, now - 3_600_000))
    st.x("INSERT INTO trades(symbol,side,qty,entry,stop,target,opened_ms,max_minutes,entry_fee,signal_key,status)"
         " VALUES('BTC-PERP',1,0.01,50000,49000,51500,?,480,0.05,'k2','open')", (now - 1_800_000,))
    st.x("INSERT INTO signals(ts_ms,symbol,key,side,stop,target,max_minutes,reason,est_entry,size,status,note)"
         " VALUES(?,'BTC-PERP','k3',1,49000,0,480,'x',50000,0.01,'blocked','paused from dashboard')", (now,))
    for i in range(10):
        st.x("INSERT INTO equity VALUES(?,?,?,?,?,?,?)", (now - (10 - i) * 60_000, 5000 + i, 5000, 0, 1, 4800, 0))
    st.db.close()
    sup = types.SimpleNamespace(BOTS=[{"name": "t", "db": "data/paper_t.db", "recycle": True, "claim_at": 150.0,
                                       "args": ["--strategy", "cascade_fast", "--risk", "2"]}],
                                CLAIM_AT=100.0, FEE=200.0, pids=lambda db: [])
    return sup


def patch(tmp: Path, sup):
    D.ROOT, D.STATE, D._SUP = tmp, tmp / "state", sup
    D.CONTROL, D.LEDGER = tmp / "state" / "control.json", tmp / "state" / "ledger.csv"
    D.SUP_LOG, D.SIGNALS_LOG = tmp / "state" / "supervisor.log", tmp / "data" / "signals.log"
    D._px.update(ts=time.time(), data={"BTC-PERP": {"mark": 50500.0}}, error=None, fetched=time.time())


def test_state_and_snapshot():
    saved = {k: getattr(D, k) for k in ("ROOT", "STATE", "_SUP", "CONTROL", "LEDGER", "SUP_LOG", "SIGNALS_LOG")}
    try:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            patch(tmp, make_root(tmp))
            (tmp / "state" / "ledger.csv").write_text("time_utc,bot,event,amount_usd,note\n"
                                                     "2026-12-14 10:00:00,t,claim,142.50,x\n"
                                                     "2026-12-14 11:00:00,t,buy,-200.00,breach\n")
            s = D.build_state()
            b = s["bots"][0]
            assert b["error"] is None and b["strategy"] == "cascade_fast" and b["floor"] == 4800.0
            assert b["trades"] == 1 and b["wins"] == 1 and abs(b["sum_r"] - 1.48) < 1e-9
            assert abs(b["open"][0]["upnl"] - 5.0) < 1e-9          # (50500-50000)*0.01 from the live mark
            assert abs(b["equity"] - (5000 + 14.8 - 0.05 + 5.0)) < 1e-9
            assert b["signals"][0]["note"] == "paused from dashboard" and len(b["spark"]) == 10
            assert abs(s["ledger"]["totals"]["t"]["net"] - (142.5 - 200 + 14.8)) < 1e-9
            json.dumps(s)
            out = D.render_snapshot(tmp / "state" / "dashboard.html")
            html = out.read_text()
            assert "window.__STATE__=" in html and "</script>" in html
    finally:
        for k, v in saved.items():
            setattr(D, k, v)


def test_control_roundtrip():
    with tempfile.TemporaryDirectory() as td:
        ctl = Path(td) / "control.json"
        D.set_paused("data/paper_x.db", True, path=ctl)
        D.set_paused("data\\paper_y.db", True, path=ctl)
        assert D.read_control(ctl)["paused"] == ["data/paper_x.db", "data/paper_y.db"]
        D.set_paused("data/paper_x.db", False, path=ctl)
        assert D.read_control(ctl)["paused"] == ["data/paper_y.db"]
        ctl.write_text("not json")                                   # corrupt file -> recovers
        assert D.set_paused("data/paper_x.db", True, path=ctl)["paused"] == ["data/paper_x.db"]


if __name__ == "__main__":
    test_state_and_snapshot()
    test_control_roundtrip()
    print("ok")
