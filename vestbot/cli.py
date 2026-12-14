"""`./vest <command>`: market data, backtests and the paper trader. Public Vest data only;
nothing here can place an order."""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
from dataclasses import replace

import pandas as pd

from . import paper as P
from . import risk as RK

pd.set_option("display.width", 200)
pd.set_option("display.max_rows", 200)
pd.set_option("display.max_columns", 30)


def _ts(ms) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.gmtime(ms / 1000)) if ms else "-"


# ---------------------------------------------------------------- market data
def cmd_markets(a):
    info = RK.exchange_info()
    specs = RK.parse_specs(info)
    rows = []
    for s in info["symbols"]:
        sp = specs[s["symbol"]]
        rows.append({"symbol": sp.symbol, "display": sp.display, "class": sp.cls,
                     "taker_bp": round(sp.taker * 1e4, 3), "maker_bp": round(sp.maker * 1e4, 3),
                     "tick": sp.tick, "size_dec": sp.size_dec, "funded_lev": sp.max_lev,
                     "status": s.get("tradingStatus"), "funded": s.get("capitalTradingStatus"),
                     "mid": float(s["lastMid"]["price"]) if s.get("lastMid") else None})
    df = pd.DataFrame(rows).sort_values(["class", "symbol"])
    if a.cls:
        df = df[df["class"] == a.cls]
    print(df.to_string(index=False))


def cmd_quote(a):
    from . import vest
    books: dict = {}

    def on(ch, d, ts):
        sym = ch.split("@")[0]
        if d.get("bids") and d.get("asks") and sym not in books:
            books[sym] = d

    async def go():
        task = asyncio.create_task(vest.stream([f"{s}@depth" for s in a.symbols], on, stop_after=a.timeout))
        while len(books) < len(a.symbols) and not task.done():
            await asyncio.sleep(0.2)
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
    asyncio.run(go())
    rows = []
    for s in a.symbols:
        d = books.get(s)
        if not d:
            rows.append({"symbol": s, "bid": None})
            continue
        b = P.Book()
        b.update(d, 0)
        mid = b.mid
        depth = lambda lv: sum(px * q for px, q in lv if abs(px - mid) / mid <= 10e-4)
        rows.append({"symbol": s, "bid": b.bid, "ask": b.ask, "mid": mid,
                     "spread": round(b.ask - b.bid, 6), "spread_bp": round(1e4 * (b.ask - b.bid) / mid, 3),
                     "bid_sz": b.bids[0][1], "ask_sz": b.asks[0][1],
                     "$bid<=10bp": round(depth(b.bids)), "$ask<=10bp": round(depth(b.asks)),
                     "levels": f"{len(b.bids)}/{len(b.asks)}"})
    print(pd.DataFrame(rows).to_string(index=False))


def cmd_spreads(a):
    from . import spreads
    syms = a.symbols or spreads.PRIORITY
    print(f"recording {len(syms)} books for {a.minutes} min -> {spreads.OUT}")
    spreads.record(a.minutes * 60, syms)
    df = pd.read_csv(spreads.OUT)
    df = df[(df["time"] >= (time.time() - a.minutes * 60 - 5) * 1000) & df["symbol"].isin(syms)]
    print(df.groupby("symbol")[["spread_bp", "buy10k_bp", "sell10k_bp", "buy50k_bp", "sell50k_bp"]]
          .median().round(2).to_string())


def cmd_candles(a):
    from . import vest
    if a.sync:
        path = vest.sync(a.symbol, a.interval, start=a.start, verbose=True)
        df = vest.load(a.symbol, a.interval)
        print(f"{path}: {len(df)} bars {df.index[0]} .. {df.index[-1]}")
    else:
        df = vest.klines(a.symbol, a.interval)
        df.index = pd.to_datetime(df["ts"], unit="ms", utc=True)
    print(df[["o", "h", "l", "c", "v"]].tail(a.n).to_string())


# ---------------------------------------------------------------- backtest
def _load_data(source: str, sym: str) -> pd.DataFrame:
    if source == "vest":
        from . import vest
        return vest.load(sym)
    if source == "binance":
        from . import data
        return data.load(sym)
    from . import duka
    inst = sym if sym in duka.INSTRUMENTS else next(
        (k for k, v in duka.INSTRUMENTS.items() if v[1] == sym), sym)
    return duka.load(inst)


def _class_for(source: str, sym: str, specs: dict) -> RK.MarketSpec | None:
    if source == "vest" and sym in specs:
        return specs[sym]
    if source == "duka":
        from . import duka
        v = duka.INSTRUMENTS.get(sym, (0, sym))[1]
        return specs.get(v)
    return None


def cmd_backtest(a):
    from . import backtest as B
    from . import levels as LV
    try:
        specs = RK.load_specs(refresh=False) if RK.EXINFO_CACHE.exists() else RK.load_specs()
    except Exception:
        specs = {}
    rows, trs = [], []
    for sym in a.symbols:
        df = _load_data(a.data, sym)
        spec = _class_for(a.data, sym, specs)
        market = a.market if a.market != "auto" else (spec.session_market if spec else "crypto")
        costs = P.class_costs(spec) if spec else B.CLASS_COSTS["crypto"]
        if a.cost_mult != 1:
            costs = replace(costs.scaled(a.cost_mult), taker=costs.taker)
        cfg = P.make_cfg(a.strategy, market, max_cost_r=a.max_cost_r, mode=a.mode)
        sig = LV.signals(df, cfg, costs)
        tr = B.simulate(df, sig, target_r=cfg.target or 2.0, max_bars=cfg.H, costs=costs,
                        min_risk_bp=0, min_rr=2.0)
        tr["sym"] = sym
        trs.append(tr)
        rows.append({"symbol": sym, "market": market, "bars": len(df),
                     "from": df.index[0].date(), "to": df.index[-1].date(), **B.stats(tr)})
    if len(trs) > 1:
        rows.append({"symbol": "POOLED", **B.stats(pd.concat(trs, ignore_index=True))})
    print(f"strategy={a.strategy} mode={a.mode} data={a.data} max_cost_r={a.max_cost_r} cost_mult={a.cost_mult}")
    print(pd.DataFrame(rows).to_string(index=False))


# ---------------------------------------------------------------- paper
def cmd_paper_start(a):
    rc = RK.RiskCfg(balance=a.balance, risk_pct=a.risk, dd_pct=a.dd, daily_stop_pct=a.daily_stop,
                    cluster_cap=a.cluster_cap)
    over = {}
    if a.target is not None:
        over["target"] = a.target
    if a.hold is not None:
        over["H"] = a.hold
    if getattr(a, "both_sides", False):
        over["both_sides"] = True
    P.run(a.symbols, a.strategy, a.market, rc, warmup_days=a.warmup_days, run_minutes=a.minutes,
          max_cost_r=a.max_cost_r, db_path=a.db, **over)


def cmd_paper_status(a):
    st = P.Store(a.db)
    rc = st.meta("risk")
    if not rc:
        print("no paper account yet; run `./vest paper start ...`")
        return
    cfg = RK.RiskCfg(**rc)
    eq = st.q("SELECT * FROM equity ORDER BY ts_ms DESC LIMIT 1")
    realized = st.realized()
    print(f"account: start {cfg.balance:,.2f} | floor {cfg.floor:,.2f} ({cfg.dd_pct}% static) | "
          f"risk/trade ${cfg.risk_usd:,.2f} ({cfg.risk_pct}%) | daily stop {cfg.daily_stop_pct}%")
    halted = st.meta("halted")
    print("STATUS: " + (f"HALTED -- {halted}" if halted else "active"))
    if eq:
        e = eq[0]
        print(f"equity {e['equity']:,.2f} (as of {_ts(e['ts_ms'])} UTC, open PnL {e['upnl']:+,.2f}) | "
              f"room to floor {e['equity'] - cfg.floor:,.2f} | realized {realized:+,.2f}")
    day0 = int(pd.Timestamp.now(tz="UTC").normalize().timestamp() * 1000)
    today = st.q("SELECT COALESCE(SUM(pnl),0) s, COUNT(*) n FROM trades WHERE status='closed' AND exit_ms>=?",
                 (day0,))[0]
    print(f"today (UTC): {today['n']} closed trades, realized {today['s']:+,.2f}")
    op = pd.DataFrame([dict(r) for r in st.q("SELECT symbol, side, qty, entry, stop, target, opened_ms, "
                                              "max_minutes FROM trades WHERE status='open'")])
    print(f"\nopen positions: {len(op)}")
    if len(op):
        op["opened"] = op.pop("opened_ms").map(_ts)
        print(op.to_string(index=False))
    sg = pd.DataFrame([dict(r) for r in st.q("SELECT ts_ms, symbol, side, est_entry, stop, target, size, "
                                              "status, note FROM signals ORDER BY id DESC LIMIT ?", (a.n,))])
    print(f"\nlast signals: {len(sg)}")
    if len(sg):
        sg["time"] = sg.pop("ts_ms").map(_ts)
        print(sg.to_string(index=False))
    ev = st.q("SELECT ts_ms, kind, msg FROM events ORDER BY rowid DESC LIMIT ?", (a.n,))
    print("\nlast events:")
    for r in reversed(ev):
        print(f"  {_ts(r['ts_ms'])} [{r['kind']}] {r['msg'][:160]}")


def cmd_paper_trades(a):
    st = P.Store(a.db)
    tr = pd.DataFrame([dict(r) for r in st.q("SELECT * FROM trades WHERE status='closed' ORDER BY exit_ms")])
    if not len(tr):
        print("no closed paper trades yet")
        return
    tr["opened"] = tr["opened_ms"].map(_ts)
    tr["mins"] = ((tr["exit_ms"] - tr["opened_ms"]) / 60000).round(1)
    print(tr[["opened", "symbol", "side", "qty", "entry", "exit", "exit_reason", "mins", "pnl", "r"]]
          .tail(a.n).round(4).to_string(index=False))
    from . import backtest as B
    s = B.stats(pd.DataFrame({"time": pd.to_datetime(tr["exit_ms"], unit="ms"), "r": tr["r"]}))
    print(f"\nstats: {s} | net PnL {tr['pnl'].sum():+,.2f} | fees "
          f"{(tr['entry_fee'] + tr['exit_fee']).sum():,.2f}")
    print(tr.groupby("exit_reason")["r"].agg(["count", "mean"]).round(3).to_string())


def cmd_paper_reset(a):
    from pathlib import Path
    p = Path(a.db)
    if not p.exists():
        print("nothing to reset")
        return
    bak = p.with_name(p.name + time.strftime(".%Y%m%d-%H%M%S.bak"))
    p.rename(bak)
    print(f"archived {p} -> {bak}; next `paper start` opens a fresh account")


def cmd_signals(a):
    p = P.SIGNALS_LOG
    if not p.exists():
        print("no signals yet")
        return
    for line in p.read_text().splitlines()[-a.n:]:
        print(line)


# ---------------------------------------------------------------- argparse
def build() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="vest", description="vestbot: Vest public data, backtests, paper "
                                 "trading and signal mode (no order placement).")
    sp = ap.add_subparsers(dest="cmd", required=True)

    p = sp.add_parser("markets", help="market table from /v3/exchangeInfo")
    p.add_argument("--class", dest="cls", choices=["crypto", "index", "commodity", "fx", "stock"])
    p.set_defaults(fn=cmd_markets)

    p = sp.add_parser("quote", help="bid/ask/spread from one depth snapshot")
    p.add_argument("symbols", nargs="+")
    p.add_argument("--timeout", type=float, default=15)
    p.set_defaults(fn=cmd_quote)

    p = sp.add_parser("spreads", help="record spreads/depth from the WS (wraps spreads.record)")
    p.add_argument("--minutes", type=float, default=10)
    p.add_argument("--symbols", nargs="*")
    p.set_defaults(fn=cmd_spreads)

    p = sp.add_parser("candles", help="recent candles, or --sync the local parquet cache")
    p.add_argument("symbol")
    p.add_argument("--interval", default="1m")
    p.add_argument("--sync", action="store_true")
    p.add_argument("--start", default="2025-01-01")
    p.add_argument("-n", type=int, default=10)
    p.set_defaults(fn=cmd_candles)

    strat = dict(choices=list(P.PRESETS), default="or")
    p = sp.add_parser("backtest", help="levels + backtest on local data")
    p.add_argument("--strategy", **strat)
    p.add_argument("--symbols", nargs="+", required=True)
    p.add_argument("--data", choices=["vest", "binance", "duka"], default="vest")
    p.add_argument("--market", choices=["auto", "crypto", "index", "fx"], default="auto")
    p.add_argument("--mode", choices=["fade", "random", "breakout"], default="fade")
    p.add_argument("--max-cost-r", type=float, default=0.10)
    p.add_argument("--cost-mult", type=float, default=1.0, help="scale spread/slippage (stress test)")
    p.set_defaults(fn=cmd_backtest)

    pp = sp.add_parser("paper", help="live paper trader").add_subparsers(dest="sub", required=True)
    p = pp.add_parser("start", help="run the engine in the foreground (use nohup for background)")
    p.add_argument("--symbols", nargs="+", required=True)
    p.add_argument("--strategy", **strat)
    p.add_argument("--market", choices=["auto", "crypto", "index", "fx"], default="auto",
                   help="session conventions; auto = per symbol class")
    p.add_argument("--balance", type=float, default=50_000)
    p.add_argument("--risk", type=float, default=0.25, help="%% of starting balance per trade")
    p.add_argument("--dd", type=float, default=4.0, help="static max drawdown %%")
    p.add_argument("--daily-stop", type=float, default=1.0, help="%% of start; 0 disables")
    p.add_argument("--cluster-cap", type=int, default=1, help="max open crypto (BTC/ETH/SOL/HYPE); 0 = off")
    p.add_argument("--max-cost-r", type=float, default=99.0)
    p.add_argument("--target", type=float, help="R multiple (0 = opposing level)")
    p.add_argument("--hold", type=int, help="max hold minutes (Cfg.H)")
    p.add_argument("--both-sides", action="store_true", help="cascade: also take shorts (default long-only)")
    p.add_argument("--warmup-days", type=float, default=3)
    p.add_argument("--minutes", type=float, help="stop after N minutes (default: run forever)")
    p.set_defaults(fn=cmd_paper_start)
    p = pp.add_parser("status", help="equity, drawdown room, open positions, last signals")
    p.add_argument("-n", type=int, default=10)
    p.set_defaults(fn=cmd_paper_status)
    p = pp.add_parser("trades", help="closed trades + stats")
    p.add_argument("-n", type=int, default=50)
    p.set_defaults(fn=cmd_paper_trades)
    p = pp.add_parser("reset", help="archive data/paper.db and start a fresh account next time")
    p.set_defaults(fn=cmd_paper_reset)
    for q in pp.choices.values():
        q.add_argument("--db", default=str(P.DB))

    p = sp.add_parser("signals", help="tail data/signals.log")
    p.add_argument("-n", type=int, default=20)
    p.set_defaults(fn=cmd_signals)
    return ap


def main(argv=None):
    a = build().parse_args(argv)
    a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
