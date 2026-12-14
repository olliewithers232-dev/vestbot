"""Vest Capital funded-account rules for the paper trader (pure logic, no network in the core).

- static drawdown floor: start * (1 - dd%), on equity incl. open PnL at MID; breach => halt
- risk per trade = risk% of the STARTING balance; size = risk$ / |entry - stop|, rounded DOWN
  to sizeDecimals and capped by funded leverage (1 / fundedInitMarginRatio)
- one position per market (Vest merges same-market orders) + optional correlated-cluster cap
- daily stop (own discipline; Vest has none on new accounts), weekend lock for non-crypto,
  temporary leverage-limit (TLL) windows, market hours from /v4/market-hours

Market metadata comes from the public /v3/exchangeInfo (cached to data/vest_exchange_info.json).
"""
from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
EXINFO_CACHE = ROOT / "data" / "vest_exchange_info.json"
EVENTS_FILE = ROOT / "data" / "events.txt"   # optional static high-impact event times
ET = ZoneInfo("America/New_York")
CLUSTERS = {"BTC-PERP": "crypto", "ETH-PERP": "crypto", "SOL-PERP": "crypto", "HYPE-PERP": "crypto"}


# ---------------------------------------------------------------- market metadata
@dataclass
class MarketSpec:
    symbol: str
    display: str
    cls: str            # crypto | index | commodity | fx | stock
    taker: float
    maker: float
    tick: float
    size_dec: int
    max_lev: float      # funded leverage = 1 / fundedInitMarginRatio
    asset_id: int | None = None

    @property
    def session_market(self) -> str:
        """levels.Cfg.market convention for this class."""
        return {"crypto": "crypto", "fx": "fx", "commodity": "fx"}.get(self.cls, "index")


def _cls(s: dict) -> str:
    cats = s.get("categories") or []
    if cats:
        return {"index": "index", "commodity": "commodity"}.get(cats[0], cats[0])
    return {"forex": "fx", "etf": "stock"}.get(s.get("asset"), s.get("asset") or "stock")


def parse_specs(info: dict) -> dict[str, MarketSpec]:
    out = {}
    for s in info["symbols"]:
        fim = float(s.get("fundedInitMarginRatio") or s.get("initMarginRatio") or 1)
        out[s["symbol"]] = MarketSpec(
            symbol=s["symbol"], display=s.get("displaySymbol") or s["symbol"], cls=_cls(s),
            taker=float(s["takerFee"]), maker=float(s["makerFee"]), tick=float(s["minTickSize"]),
            size_dec=int(s.get("sizeDecimals") or 0), max_lev=round(1 / fim, 2), asset_id=s.get("assetId"))
    return out


def exchange_info(refresh: bool = True) -> dict:
    """Public /v3/exchangeInfo; falls back to the local cache when offline."""
    if refresh:
        try:
            from . import vest
            d = vest._get("/v3/exchangeInfo")
            EXINFO_CACHE.parent.mkdir(parents=True, exist_ok=True)
            EXINFO_CACHE.write_text(json.dumps(d))
            return d
        except Exception:
            if not EXINFO_CACHE.exists():
                raise
    return json.loads(EXINFO_CACHE.read_text())


def load_specs(refresh: bool = True) -> dict[str, MarketSpec]:
    return parse_specs(exchange_info(refresh))


# ---------------------------------------------------------------- calendar
def weekend_blocked(now_ms: int, cls: str, flatten_hour_et: int = 16) -> bool:
    """Non-crypto: flat and no entries from Fri 16:00 ET until Sun 18:00 ET (Vest reopen)."""
    if cls == "crypto":
        return False
    t = datetime.fromtimestamp(now_ms / 1000, ET)
    wd, hm = t.weekday(), t.hour + t.minute / 60
    return (wd == 4 and hm >= flatten_hour_et) or wd == 5 or (wd == 6 and hm < 18)


def load_static_events(path: Path = EVENTS_FILE, before_min: float = 7, after_min: float = 2):
    """data/events.txt: one ISO time per line (naive = US/Eastern), '#' comments.
    Returns [(start_ms, end_ms)] blackout windows for all non-crypto markets."""
    if not path.exists():
        return []
    out = []
    for line in path.read_text().splitlines():
        line = line.split("#")[0].strip()
        if not line:
            continue
        t = datetime.fromisoformat(line)
        if t.tzinfo is None:
            t = t.replace(tzinfo=ET)
        ms = int(t.timestamp() * 1000)
        out.append((ms - int(before_min * 60e3), ms + int(after_min * 60e3)))
    return out


def parse_tll(d: dict, pad_min: float = 2) -> list[tuple[int, int, set]]:
    """/v3/exchangeInfo/leverageLimits -> [(start_ms - pad, lift_ms, {assetIds})]."""
    out = []
    for run in (d.get("runs") or []) + (d.get("scheduledRuns") or []):
        try:
            out.append((int(run["startAt"]) - int(pad_min * 60e3), int(run["liftAt"]),
                        set(run.get("assetIds") or [])))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def parse_market_hours(rows: list) -> dict[int, list[tuple[int, int, bool]]]:
    """/v4/market-hours -> {assetId: [(from_ms, to_ms, tradable)]}."""
    out = {}
    for a in rows:
        per = []
        for p in a.get("periods", []):
            st = p.get("state", {})
            ok = st.get("tradingStatus") == "OPEN" and (st.get("price") or {}).get("allow", True)
            per.append((int(p["fromMs"]), int(p["toMs"]), bool(ok)))
        out[a["assetId"]] = per
    return out


@dataclass
class Calendar:
    """Blackouts: weekend lock, TLL runs, static events, market hours."""
    tll: list = field(default_factory=list)           # [(start, end, assetIds)]
    events: list = field(default_factory=list)        # [(start, end)] non-crypto
    hours: dict = field(default_factory=dict)         # assetId -> [(from, to, ok)]
    flatten_hour_et: int = 16

    def market_open(self, spec: MarketSpec, now_ms: int) -> bool:
        per = self.hours.get(spec.asset_id)
        if not per:
            return True  # unknown => assume open (crypto is 24/7)
        for f, t, ok in per:
            if f <= now_ms < t:
                return ok
        return spec.cls == "crypto"

    def blackout(self, spec: MarketSpec, now_ms: int) -> str | None:
        """Reason string if the market must be flat / closed to new entries, else None."""
        if weekend_blocked(now_ms, spec.cls, self.flatten_hour_et):
            return "weekend lock"
        for s, e, ids in self.tll:
            if s <= now_ms < e and spec.asset_id in ids:
                return "TLL window"
        if spec.cls != "crypto":
            for s, e in self.events:
                if s <= now_ms < e:
                    return "news event"
        return None


# ---------------------------------------------------------------- account
@dataclass
class RiskCfg:
    balance: float = 50_000.0
    risk_pct: float = 0.25        # % of STARTING balance risked per trade
    dd_pct: float = 4.0           # static max drawdown below start
    daily_stop_pct: float = 1.0   # 0 disables
    cluster_cap: int = 1          # max open positions per correlated cluster (0 = no cap)

    @property
    def floor(self) -> float:
        return self.balance * (1 - self.dd_pct / 100)

    @property
    def risk_usd(self) -> float:
        return self.balance * self.risk_pct / 100


def size_for(cfg: RiskCfg, spec: MarketSpec, entry: float, stop: float, equity: float | None = None,
             used_margin: float = 0.0) -> float:
    """Units to trade so a stop-out loses ~risk$ (before costs); 0 if impossible."""
    dist = abs(entry - stop)
    if dist <= 0 or entry <= 0:
        return 0.0
    q = cfg.risk_usd / dist
    eq = cfg.balance if equity is None else equity
    q_lev = max(eq * spec.max_lev - used_margin * spec.max_lev, 0) / entry
    q = min(q, q_lev)
    step = 10 ** -spec.size_dec
    q = math.floor(round(q / step, 6)) * step
    return round(q, spec.size_dec)


class Account:
    """Balance, open positions and the halt switch. Positions are dicts with keys
    symbol, side (+1/-1), qty, entry, stop, target, opened_ms, max_minutes, ..."""

    def __init__(self, cfg: RiskCfg, realized: float = 0.0, halted: str | None = None):
        self.cfg = cfg
        self.realized = realized          # closed PnL net of fees since start
        self.open_fees = 0.0              # entry fees of open positions (already paid)
        self.positions: dict[str, dict] = {}
        self.halted = halted
        self.day = None
        self.day_start_equity = cfg.balance
        self.day_blocked = False

    @property
    def cash(self) -> float:
        return self.cfg.balance + self.realized - self.open_fees

    def unrealized(self, mids: dict) -> float:
        u = 0.0
        for s, p in self.positions.items():
            m = mids.get(s, p["entry"])
            u += (m - p["entry"]) * p["side"] * p["qty"]
        return u

    def equity(self, mids: dict) -> float:
        return self.cash + self.unrealized(mids)

    def used_margin(self, specs: dict) -> float:
        return sum(p["qty"] * p["entry"] / specs[s].max_lev for s, p in self.positions.items() if s in specs)

    def roll_day(self, now_ms: int, mids: dict):
        d = time.strftime("%Y-%m-%d", time.gmtime(now_ms / 1000))
        if d != self.day:
            self.day, self.day_blocked = d, False
            self.day_start_equity = self.equity(mids)

    def check(self, now_ms: int, mids: dict) -> str | None:
        """Run every update. Returns 'halt' on floor breach, 'daily' on daily stop, else None."""
        self.roll_day(now_ms, mids)
        eq = self.equity(mids)
        if self.halted:
            return None
        if eq <= self.cfg.floor:
            self.halted = f"MAX DRAWDOWN FLOOR BREACHED: equity {eq:,.2f} <= floor {self.cfg.floor:,.2f}"
            return "halt"
        if (self.cfg.daily_stop_pct and not self.day_blocked
                and eq - self.day_start_equity <= -self.cfg.balance * self.cfg.daily_stop_pct / 100):
            self.day_blocked = True
            return "daily"
        return None

    def can_open(self, symbol: str) -> str | None:
        """None if a new position is allowed, else the reason it isn't."""
        if self.halted:
            return "halted"
        if self.day_blocked:
            return "daily stop"
        if symbol in self.positions:
            return "position already open on this market"
        cl = CLUSTERS.get(symbol)
        if cl and self.cfg.cluster_cap:
            n = sum(1 for s in self.positions if CLUSTERS.get(s) == cl)
            if n >= self.cfg.cluster_cap:
                return f"cluster cap ({cl})"
        return None
