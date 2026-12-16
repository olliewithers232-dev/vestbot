"""COMBO virtual account (brain F51/F52, workshop A): the evidence-backed strategies run TOGETHER in
one $5k funded-style account, at the F52 equal-risk weights and the SAFE scale (worst historical
minute-level drawdown = 75% of the $200 buffer). No orders of its own: it re-weights the trades of
the source paper bots, marked to market every minute with Vest prices.

Each source trade is normalised to the stream's research unit, then weighted:
  risk streams      cascade (cascade_core), wick (wick_flush): unit = 1% of $5k risked
                    factor = w * SCALE * $50 / (|entry - stop| * qty)
  notional streams  noiseE (noise_mom, ETH only), noiseN (noise_ndx), tom (tom_idx): unit = 1x notional
                    factor = w * SCALE * $5,000 / (entry * qty)
Only trades opened after the combo started count. Static floor: equity <= $4,800 at any minute check
-> 'breach' (ledger -$200 fee, a fresh virtual account). Claim: at the end of a UTC day with
P&L >= CLAIM_AT -> ledger +95%, fresh account. Called by scripts/supervisor.py every minute;
writes state/combo.json, state/combo_equity.csv (every 5 min) and state/combo_ledger.csv.
"""
from __future__ import annotations

import csv
import json
import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
ACCT, FLOOR, FEE, SPLIT, CLAIM_AT = 5000.0, 200.0, 200.0, 0.95, 100.0
SCALE = 0.72   # F52: unit-scale worst minute drawdown 4.14% -> 0.75 * 4% / 4.14%
W = {"cascade": 0.140, "wick": 0.126, "noiseE": 0.057, "noiseN": 0.303, "tom": 0.374}  # F52 weights
STREAMS = [  # name, db, symbol filter, unit
    ("cascade", "data/paper_cascade_core.db", None, "risk"),
    ("wick", "data/paper_wick.db", None, "risk"),
    ("noiseE", "data/paper_noise.db", "ETH-PERP", "notional"),
    ("noiseN", "data/paper_noise_ndx.db", None, "notional"),
    ("tom", "data/paper_tom_idx.db", None, "notional"),
]
REST = "https://api-gateway.hz.vestmarkets.com"


def _marks(symbols: set[str]) -> dict:
    if not symbols:
        return {}
    import requests
    r = requests.get(f"{REST}/v3/ticker/latest", params={"symbols": ",".join(sorted(symbols))}, timeout=5).json()
    return {t["symbol"]: float(t["markPrice"]) for t in r.get("tickers", [])}


def _trades(db: Path, since_ms: int, sym: str | None):
    if not db.exists():
        return []
    con = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True, timeout=5)
    con.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in con.execute("SELECT * FROM trades WHERE opened_ms >= ?", (since_ms,))]
    except sqlite3.Error:
        rows = []
    con.close()
    return [r for r in rows if sym is None or r["symbol"] == sym]


def _factor(t, name, unit):
    if unit == "risk":
        risk = abs(t["entry"] - t["stop"]) * t["qty"]
        return W[name] * SCALE * (0.01 * ACCT) / risk if risk > 0 else 0.0
    notional = t["entry"] * t["qty"]
    return W[name] * SCALE * ACCT / notional if notional > 0 else 0.0


def compute(since_ms: int) -> dict:
    per, opens, all_tr = {}, [], []
    for name, db, sym, unit in STREAMS:
        tr = _trades(ROOT / db, since_ms, sym)
        for t in tr:
            t["_f"], t["_s"] = _factor(t, name, unit), name
        all_tr += tr
        opens += [t for t in tr if t["status"] == "open"]
    marks = _marks({t["symbol"] for t in opens}) if opens else {}
    for name, *_ in STREAMS:
        per[name] = {"realized": 0.0, "open": 0.0, "n_closed": 0, "n_open": 0}
    for t in all_tr:
        d = per[t["_s"]]
        if t["status"] == "closed" and t["pnl"] is not None:
            d["realized"] += t["_f"] * t["pnl"]
            d["n_closed"] += 1
        elif t["status"] == "open" and t["symbol"] in marks:
            d["open"] += t["_f"] * (t["side"] * (marks[t["symbol"]] - t["entry"]) * t["qty"] - (t["entry_fee"] or 0))
            d["n_open"] += 1
    total = sum(d["realized"] + d["open"] for d in per.values())
    return {"pnl_raw": total, "streams": per, "marks": marks}


def update(now: float | None = None) -> dict:
    """One supervisor tick: recompute, apply the floor / claim rules, persist."""
    now = now or time.time()
    STATE.mkdir(exist_ok=True)
    sp = STATE / "combo.json"
    st = json.loads(sp.read_text()) if sp.exists() else {}
    if "start_ms" not in st:
        st = {"start_ms": int(now * 1000), "offset": 0.0, "acct_no": 1, "claims": 0.0, "fees": FEE,
              "n_claims": 0, "n_breaches": 0, "min_pnl": 0.0, "max_pnl": 0.0, "last_day_checked": None}
    c = compute(st["start_ms"])
    pnl = c["pnl_raw"] - st["offset"]
    st["min_pnl"], st["max_pnl"] = min(st["min_pnl"], pnl), max(st["max_pnl"], pnl)
    led = STATE / "combo_ledger.csv"
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    hhmm = time.strftime("%H:%M", time.gmtime(now))

    def ledger(event, amount, note):
        new = not led.exists()
        with open(led, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time_utc", "acct_no", "event", "amount", "note"])
            w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(now)), st["acct_no"], event, f"{amount:.2f}", note])

    if pnl <= -FLOOR:
        ledger("breach", -FEE, f"P&L {pnl:.2f} <= -{FLOOR:.0f}: new account bought")
        st.update(offset=c["pnl_raw"], fees=st["fees"] + FEE, n_breaches=st["n_breaches"] + 1, acct_no=st["acct_no"] + 1,
                  min_pnl=0.0, max_pnl=0.0)
        pnl = 0.0
    elif hhmm >= "23:58" and st.get("last_day_checked") != day:
        st["last_day_checked"] = day
        if pnl >= CLAIM_AT:
            ledger("claim", SPLIT * pnl, f"day-end P&L {pnl:.2f} >= {CLAIM_AT:.0f}")
            st.update(offset=c["pnl_raw"], claims=st["claims"] + SPLIT * pnl, n_claims=st["n_claims"] + 1,
                      acct_no=st["acct_no"] + 1, min_pnl=0.0, max_pnl=0.0)
            pnl = 0.0
    st.update(updated_utc=time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(now)), equity=ACCT + pnl, pnl=pnl,
              floor=ACCT - FLOOR, room=pnl + FLOOR, net=st["claims"] - st["fees"],
              streams={k: {kk: round(vv, 2) if isinstance(vv, float) else vv for kk, vv in v.items()}
                       for k, v in c["streams"].items()},
              weights=W, scale=SCALE)
    sp.write_text(json.dumps(st, indent=1))
    if int(now) // 60 % 5 == 0:
        eqf = STATE / "combo_equity.csv"
        new = not eqf.exists()
        with open(eqf, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time_utc", "acct_no", "equity", "pnl", *[s[0] for s in STREAMS]])
            w.writerow([st["updated_utc"], st["acct_no"], f"{ACCT + pnl:.2f}", f"{pnl:.2f}",
                        *[f"{c['streams'][s[0]]['realized'] + c['streams'][s[0]]['open']:.2f}" for s in STREAMS]])
    return st


if __name__ == "__main__":
    print(json.dumps(update(), indent=1))
