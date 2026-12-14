"""Offline tests for the paper engine and Vest rules (synthetic books and bars, no network).
Run: python -m pytest -q tests   (or: python tests/test_paper.py)"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from vestbot import paper as P  # noqa: E402
from vestbot import risk as RK  # noqa: E402
from vestbot.backtest import CLASS_COSTS  # noqa: E402

T0 = int(pd.Timestamp("2026-12-09 15:00", tz="UTC").timestamp() * 1000)  # a Wednesday
SPECS = {
    "BTC-PERP": RK.MarketSpec("BTC-PERP", "BTC-PERP", "crypto", 1e-4, 0, 0.1, 4, 25.0, 0),
    "ETH-PERP": RK.MarketSpec("ETH-PERP", "ETH-PERP", "crypto", 1e-4, 0, 0.01, 3, 15.0, 1),
    "SPX-USD-PERP": RK.MarketSpec("SPX-USD-PERP", "SP500-PERP", "index", 2.5e-5, 0, 0.25, 4, 75.0, 102),
}


class NoStrat:
    def on_bar(self, symbol, df):
        return []


def book(bid, ask, qty=10.0, levels=5, step=1.0):
    return {"bids": [[bid - i * step, qty] for i in range(levels)],
            "asks": [[ask + i * step, qty] for i in range(levels)]}


def engine(strategy=None, **risk):
    d = Path(tempfile.mkdtemp())
    eng = P.Engine(list(SPECS), strategy or NoStrat(), SPECS, RK.RiskCfg(**risk), RK.Calendar(),
                   db_path=d / "paper.db", signals_log=d / "signals.log", echo=lambda *a: None)
    return eng


def open_long(eng, sym="BTC-PERP", bid=100.0, ask=101.0, stop=91.0, target=None, now=T0):
    eng.on_depth(sym, book(bid, ask), now)
    eng.handle_signal(sym, P.Signal(1, stop, target, 45, "test", f"{sym}|{now}|k"), now)
    return eng.acct.positions.get(sym)


# ------------------------------------------------------------------ sizing
def test_risk_sizing():
    cfg = RK.RiskCfg(balance=50_000, risk_pct=0.25)
    assert cfg.risk_usd == 125
    btc = SPECS["BTC-PERP"]
    q = RK.size_for(cfg, btc, 46_000, 45_900)            # 125 / 100 = 1.25
    assert q == 1.25
    q = RK.size_for(cfg, btc, 46_000, 45_999.7)          # 416.67 -> leverage cap 25x
    assert q == round(np.floor(50_000 * 25 / 46_000 * 1e4) / 1e4, 4)
    eur = RK.MarketSpec("EUR-USD-PERP", "EUR-USD-PERP", "fx", 1.5e-5, 0, 1e-6, 0, 100.0, 90)
    assert RK.size_for(cfg, eur, 1.08, 1.0790) == 125000  # whole units, rounded down
    assert RK.size_for(cfg, btc, 100, 100) == 0


def test_entry_walks_book_and_pays_taker():
    eng = engine()
    # risk 125$ / (101 - 91) = 12.5 units; asks have 10 @101, 10 @102 -> avg (1010+255)/12.5
    p = open_long(eng)
    assert p["qty"] == 12.5
    assert abs(p["entry"] - (10 * 101 + 2.5 * 102) / 12.5) < 1e-9
    assert abs(p["entry_fee"] - 1e-4 * 12.5 * p["entry"]) < 1e-9


# ------------------------------------------------------------------ drawdown floor
def test_drawdown_floor_breach_halts():
    eng = engine(balance=50_000, dd_pct=4, daily_stop_pct=0, risk_pct=0.25)
    p = open_long(eng, stop=50.0)                 # wide stop -> big size
    assert p is not None
    qty = p["qty"]
    # move mid so the open loss exceeds 2000$ (4%) while staying above the stop
    drop = 2100 / qty
    eng.on_depth("BTC-PERP", book(p["entry"] - drop - 0.5, p["entry"] - drop + 0.5), T0 + 1000)
    assert eng.acct.halted and "FLOOR" in eng.acct.halted
    assert not eng.acct.positions                 # flattened
    assert eng.store.meta("halted")
    # no new entries afterwards
    eng.on_depth("ETH-PERP", book(100, 101), T0 + 2000)
    eng.handle_signal("ETH-PERP", P.Signal(1, 91, None, 45, "t", "eth1"), T0 + 2000)
    assert "ETH-PERP" not in eng.acct.positions
    row = eng.store.q("SELECT status, note FROM signals WHERE key='eth1'")[0]
    assert row["status"] == "blocked" and row["note"] == "halted"


def test_halt_persists_across_restart():
    eng = engine(daily_stop_pct=0)
    p = open_long(eng, stop=50.0)
    drop = 2100 / p["qty"]
    eng.on_depth("BTC-PERP", book(p["entry"] - drop - 0.5, p["entry"] - drop + 0.5), T0 + 1000)
    path = eng.store.db.execute("PRAGMA database_list").fetchone()[2]
    eng2 = P.Engine(list(SPECS), NoStrat(), SPECS, RK.RiskCfg(), db_path=Path(path), signals_log=None,
                    echo=lambda *a: None)
    assert eng2.acct.halted


# ------------------------------------------------------------------ TP / SL
def test_tp_fills_only_on_trade_through():
    eng = engine()
    p = open_long(eng, target=110.0)
    eng.on_depth("BTC-PERP", book(109.5, 110.0), T0 + 1000)   # ask at TP: not a trade-through
    assert "BTC-PERP" in eng.acct.positions
    eng.on_depth("BTC-PERP", book(110.0, 110.5), T0 + 2000)   # bid touches TP: still not through
    assert "BTC-PERP" in eng.acct.positions
    eng.on_depth("BTC-PERP", book(110.25, 110.75), T0 + 3000)  # bid > TP: filled at TP, maker fee 0
    assert "BTC-PERP" not in eng.acct.positions
    t = eng.store.q("SELECT * FROM trades")[0]
    assert t["exit_reason"] == "target" and t["exit"] == 110.0 and t["exit_fee"] == 0
    assert abs(t["pnl"] - ((110.0 - p["entry"]) * p["qty"] - p["entry_fee"])) < 1e-9


def test_short_tp_needs_ask_below():
    eng = engine()
    eng.on_depth("BTC-PERP", book(100, 101), T0)
    eng.handle_signal("BTC-PERP", P.Signal(-1, 110, 90.0, 45, "t", "s1"), T0)
    eng.on_depth("BTC-PERP", book(89.0, 90.0), T0 + 1000)
    assert "BTC-PERP" in eng.acct.positions
    eng.on_depth("BTC-PERP", book(89.0, 89.5), T0 + 2000)
    assert "BTC-PERP" not in eng.acct.positions


def test_sl_triggers_on_mid_and_fills_at_bid():
    eng = engine()
    p = open_long(eng, stop=91.0)
    # bid below the stop but mid above it: no trigger (Vest triggers on mid)
    eng.on_depth("BTC-PERP", book(90.5, 92.0), T0 + 1000)      # mid 91.25
    assert "BTC-PERP" in eng.acct.positions
    eng.on_depth("BTC-PERP", book(90.0, 91.5), T0 + 2000)      # mid 90.75 <= 91 -> stop
    assert "BTC-PERP" not in eng.acct.positions
    t = eng.store.q("SELECT * FROM trades")[0]
    exp = (10 * 90.0 + 2.5 * 89.0) / 12.5                       # walks the bids for 12.5 units
    assert t["exit_reason"] == "stop" and abs(t["exit"] - exp) < 1e-9
    assert abs(t["exit_fee"] - 1e-4 * 12.5 * exp) < 1e-9
    assert t["r"] < -1                                         # slippage beyond the stop


def test_time_exit():
    eng = engine()
    open_long(eng)
    eng.tick(T0 + 44 * 60_000)
    assert "BTC-PERP" in eng.acct.positions
    eng.tick(T0 + 45 * 60_000)
    assert eng.store.q("SELECT exit_reason FROM trades")[0][0] == "time"


# ------------------------------------------------------------------ position rules
def test_one_position_per_symbol_and_cluster_cap():
    eng = engine()
    assert open_long(eng, now=T0)
    open_long(eng, now=T0 + 60_000)                           # second BTC signal
    assert len(eng.store.q("SELECT * FROM trades WHERE symbol='BTC-PERP'")) == 1
    note = eng.store.q("SELECT note FROM signals ORDER BY id DESC LIMIT 1")[0][0]
    assert note == "position already open on this market"
    open_long(eng, sym="ETH-PERP", now=T0 + 60_000)             # same crypto cluster
    assert "ETH-PERP" not in eng.acct.positions
    assert open_long(eng, sym="SPX-USD-PERP", now=T0 + 60_000)  # other cluster is fine


def test_weekend_lock_blocks_and_flattens():
    fri = int(pd.Timestamp("2026-12-11 15:59", tz="America/New_York").timestamp() * 1000)
    eng = engine()
    assert open_long(eng, sym="SPX-USD-PERP", now=fri)
    eng.tick(fri + 2 * 60_000)                                  # 16:01 ET Friday
    assert "SPX-USD-PERP" not in eng.acct.positions
    assert "weekend" in eng.store.q("SELECT exit_reason FROM trades")[0][0]
    assert RK.weekend_blocked(fri + 2 * 60_000, "index") and not RK.weekend_blocked(fri + 2 * 60_000, "crypto")


def test_tll_window_blocks_entries():
    eng = engine()
    eng.cal.tll = RK.parse_tll({"runs": [], "scheduledRuns": [
        {"assetIds": [102], "startAt": T0 + 5 * 60_000, "liftAt": T0 + 11 * 60_000}]})
    assert open_long(eng, sym="SPX-USD-PERP", now=T0 + 4 * 60_000) is None   # inside 2-min pad
    assert eng.cal.blackout(SPECS["BTC-PERP"], T0 + 6 * 60_000) is None


def test_daily_stop():
    eng = engine(daily_stop_pct=1.0, dd_pct=4)
    p = open_long(eng, stop=50.0)
    drop = 600 / p["qty"]                                      # -600$ > 1% of 50k
    eng.on_depth("BTC-PERP", book(p["entry"] - drop - 0.5, p["entry"] - drop + 0.5), T0 + 1000)
    assert not eng.acct.positions and not eng.acct.halted and eng.acct.day_blocked


# ------------------------------------------------------------------ bars + signal dedupe
def _or_day():
    """Synthetic SPX session: 30-min opening range, then a 1m sweep of the OR high that
    closes back inside with rejection on the last bar."""
    idx = pd.date_range("2026-12-10 08:00", "2026-12-10 10:10", freq="1min",
                        tz="America/New_York").tz_convert("UTC")
    t = np.arange(len(idx))
    c = 100 + 0.5 * np.sin(t / 7.0)
    o = np.r_[c[0], c[:-1]]
    df = pd.DataFrame({"o": o, "h": np.maximum(o, c) + 0.05, "l": np.minimum(o, c) - 0.05, "c": c, "v": 1.0},
                      index=idx)
    df.insert(0, "ts", idx.as_unit("ms").asi8.astype("int64"))
    ny = idx.tz_convert("America/New_York")
    m = ny.hour * 60 + ny.minute
    hi = df["h"][(m >= 570) & (m < 600)].max()
    df.iloc[-1, 1:5] = [hi - 0.1, hi + 0.08, hi - 0.27, hi - 0.25]
    return df


def test_level_strategy_new_signals_only_and_dedupe():
    df = _or_day()
    strat = P.LevelStrategy(P.make_cfg("or", "index", max_cost_r=99), CLASS_COSTS["index"])
    assert strat.on_bar("SPX-USD-PERP", df.iloc[:-1]) == []    # before the sweep bar closes
    sig = strat.on_bar("SPX-USD-PERP", df)
    assert len(sig) == 1 and sig[0].side == -1 and sig[0].stop > df["h"].iloc[-1]
    assert strat.on_bar("SPX-USD-PERP", df) == []              # same bar again: deduped
    nxt = df.iloc[[-1]].copy()
    nxt.index = nxt.index + pd.Timedelta(minutes=1)
    nxt["ts"] += 60_000
    nxt.iloc[0, 1:5] = [df["c"].iloc[-1]] * 4
    assert P.LevelStrategy(strat.cfg, CLASS_COSTS["index"]).on_bar(
        "SPX-USD-PERP", pd.concat([df, nxt])) == []           # old signal never re-fires later


def test_engine_kline_close_dedupe_and_restart():
    df = _or_day()
    d = Path(tempfile.mkdtemp())
    mk = lambda: P.Engine(["SPX-USD-PERP"], P.LevelStrategy(P.make_cfg("or", "index", max_cost_r=99),
                                                            CLASS_COSTS["index"]),
                          {"SPX-USD-PERP": SPECS["SPX-USD-PERP"]}, RK.RiskCfg(), db_path=d / "p.db",
                          signals_log=d / "s.log", echo=lambda *a: None)
    eng = mk()
    eng.warmup("SPX-USD-PERP", df.iloc[:-1])
    now = int(df["ts"].iloc[-1]) + 61_000
    last = df.iloc[-1]
    msg = {"previous": [int(last.ts), *map(str, last[["o", "h", "l", "c", "v"]]), int(last.ts) + 60_000],
           "current": [int(last.ts) + 60_000, str(last.c)]}
    eng.on_depth("SPX-USD-PERP", book(last.c - 0.01, last.c + 0.01, qty=1000, step=0.01), now)
    assert eng.on_kline("SPX-USD-PERP", msg, now)
    assert not eng.on_kline("SPX-USD-PERP", msg, now + 1000)  # repeated "previous" is ignored
    assert len(eng.store.q("SELECT * FROM signals")) == 1
    assert "SPX-USD-PERP" in eng.acct.positions
    assert "SP500-PERP | SELL | MARKET" in (d / "s.log").read_text()
    # restart: open position resumes and the same signal is not fired again
    eng2 = mk()
    assert "SPX-USD-PERP" in eng2.acct.positions
    eng2.warmup("SPX-USD-PERP", df.iloc[:-1])
    eng2.on_kline("SPX-USD-PERP", msg, now + 5000)
    assert len(eng2.store.q("SELECT * FROM signals")) == 1


def test_kline_gap_backfill():
    df = _or_day()
    calls = []

    def fetch(sym):
        calls.append(sym)
        return df.reset_index(drop=True)
    eng = engine()
    eng.fetch_klines = fetch
    eng.warmup("SPX-USD-PERP", df.iloc[:-6])
    last = df.iloc[-1]
    msg = {"previous": [int(last.ts), *map(str, last[["o", "h", "l", "c", "v"]]), 0], "current": []}
    assert eng.on_kline("SPX-USD-PERP", msg, int(last.ts) + 61_000)
    assert calls and len(eng.bars["SPX-USD-PERP"]) == len(df)


def test_book_walk():
    b = P.Book()
    b.update(book(100, 101, qty=1, levels=3), T0)
    assert b.mid == 100.5
    assert b.walk(1, 2) == 101.5
    assert b.walk(-1, 4) == (100 + 99 + 98 + 98) / 4               # beyond depth: worst level


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for f in fns:
        f()
        print("ok", f.__name__)
    print(f"{len(fns)} passed")
