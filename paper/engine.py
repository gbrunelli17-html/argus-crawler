"""
paper/engine.py: the simulation itself. SIMULATED: fake money, no brokerage, no real orders, ever.

One function, simulate(), plays the written rules (paper/strategy.py) day by day over saved prices. Live paper and
the backtest both call it, so they can't drift apart; only their inputs and where they save differ (paper/__main__.py).

Each trading day D (SPY's saved days), in this order:
  1. close what is due at D's open: held HOLD_DAYS trading days, or the last close was STOP or more under the entry;
  2. open what is due at D's open: each order fills at timing.earliest_fill(public_at), the first open after the
     finding was public, never earlier, at the open plus slippage and spread;
  3. at D's close: dividends paid into cash, splits applied to share counts, and equity marked at the close.
Whole shares only. Cash never goes below 0: an order that doesn't fit is skipped, with the reason logged.
"""
import math
from dataclasses import dataclass, fields, replace
from typing import Optional

import timing
from paper import strategy as S


@dataclass(frozen=True)
class Settings:
    start_cash: float
    size: float
    max_position: float
    max_sector: float
    hold_days: int
    stop: Optional[float]
    commission: float
    slippage_bps: float
    spread_bps: float

    @classmethod
    def from_strategy(cls, module):
        return cls(**{f.name: getattr(module, f.name.upper()) for f in fields(cls)})

    def replace(self, **changes):
        return replace(self, **changes)


def finding_id(f):
    """A short, stable name for a finding: rule, company and source filings (or its link)."""
    docs = ",".join(sorted(f.get("docs") or [])) or f.get("link", "")
    return f"{f['rule']}|{f['ticker']}|{docs}"


def plan_orders(findings, trading_days, rule_for=S.rule_for):
    """[order, ...] for every finding the rules act on, each with its earliest fill day.
    An order whose fill day isn't saved yet waits (fill None)."""
    orders, seen = [], set()
    for f in findings:
        r = rule_for(f)
        if not r:
            continue
        fid = finding_id(f)
        if fid in seen:
            continue
        seen.add(fid)
        public = timing.to_ny(f.get("public_at"))
        orders.append({"id": fid, "ticker": f["ticker"], "sector": f.get("sector", "Other"), "rule": f["rule"],
                       "side": r["side"], "why": r["why"], "text": f.get("text", ""), "link": f.get("link", ""),
                       "public_at": f.get("public_at"), "fill_day": timing.earliest_fill(public, trading_days),
                       "source": f.get("source", "live")})
    return sorted(orders, key=lambda o: (o["fill_day"] or "9999", o["id"]))


def simulate(orders, store, trading_days, start=None, settings=None, *, cash=None):
    """-> {"trades": [...], "equity": [...], "positions": {...}, "cash": x}. Nothing is saved here."""
    # Older callers could pass starting cash as the fifth argument.
    if isinstance(settings, (int, float)):
        cash, settings = settings, None
    settings = settings or Settings.from_strategy(S)
    if cash is None:
        cash = settings.start_cash
    closes = store.get("closes") or {}
    days = [d for d in trading_days if not start or d >= start]
    by_day = {}
    for o in orders:
        if o["fill_day"]:
            by_day.setdefault(o["fill_day"], []).append(o)
    positions, trades, equity_rows, last_close = {}, [], [], {}
    cost = (settings.slippage_bps + settings.spread_bps) / 10_000
    spy_tr, spy_prev = 1.0, None

    def price(t, d, k):
        return ((closes.get(t) or {}).get(d) or {}).get(k)

    def equity_now():
        return cash + sum(p["shares"] * last_close.get(t, p["entry"]) for t, p in positions.items())

    for i, d in enumerate(days):
        # 0. Corporate actions before the open:
        #    - Prices and opens are reported on the post-split share basis, so adjust shares, entry,
        #      and last_close consistently before any stop check, exit, or equity sizing.
        #    - Ex-dividend entitlement belongs to holders entering day `d` (held at prior close),
        #      not to positions newly opened on `d`.
        for t, p in positions.items():
            day = (closes.get(t) or {}).get(d) or {}
            split = day.get("split") or 1.0
            if split != 1:
                p["shares"] *= split
                p["entry"] /= split
                if t in last_close:
                    last_close[t] /= split
            if day.get("div"):
                payout = p["shares"] * day["div"]
                cash += payout
                p["div_total"] = p.get("div_total", 0.0) + payout
        # 1. closes at the open
        for t in list(positions):
            p = positions[t]
            due = i - p["opened_i"] >= settings.hold_days
            stopped = settings.stop is not None and last_close.get(t) is not None and last_close[t] <= p["entry"] * (1 + settings.stop)
            o = price(t, d, "o")
            if (due or stopped) and o:
                fill = o * (1 - cost)
                cash += p["shares"] * fill - settings.commission
                price_pnl = p["shares"] * (fill - p["entry"]) - settings.commission * 2
                div_pnl = p.get("div_total", 0.0)
                trades.append({"kind": "close", "day": d, "ticker": t, "id": p["id"], "shares": p["shares"],
                               "price": round(fill, 4), "open": o, "costs": round(p["shares"] * o * cost + settings.commission, 2),
                               "why": f"stop: last close {-settings.stop:.0%}+ under the entry" if stopped and not due else f"held {settings.hold_days} trading days",
                               "price_pnl": round(price_pnl, 2), "dividends": round(div_pnl, 2),
                               "pnl": round(price_pnl + div_pnl, 2)})
                del positions[t]
        # 2. opens at the open
        for o_ in by_day.get(d, []):
            t, o = o_["ticker"], price(o_["ticker"], d, "o")
            base = {"kind": "open", "day": d, "ticker": t, "id": o_["id"], "rule": o_["rule"], "why": o_["why"],
                    "text": o_["text"], "link": o_["link"], "public_at": o_["public_at"], "source": o_["source"]}
            eq = equity_now()
            in_sector = sum(p["shares"] * last_close.get(x, p["entry"]) for x, p in positions.items() if p["sector"] == o_["sector"])
            skip = ("no open price saved for that day" if not o else
                    "already holding a simulated position in this company" if t in positions else
                    f"the sector would pass {settings.max_sector:.0%} of equity" if in_sector + eq * settings.size > eq * settings.max_sector else None)
            fill = o * (1 + cost) if o else None
            spend = min(eq * settings.size, eq * settings.max_position, cash - settings.commission)
            shares = math.floor(spend / fill) if fill and spend > 0 else 0
            if not skip and shares < 1:
                skip = "not enough simulated cash"
            if skip:
                trades.append({**base, "kind": "skipped", "skip": skip})
                continue
            cash -= shares * fill + settings.commission
            positions[t] = {"id": o_["id"], "shares": shares, "entry": fill, "opened": d, "opened_i": i,
                            "sector": o_["sector"], "div_total": 0.0}
            trades.append({**base, "shares": shares, "price": round(fill, 4), "open": o,
                           "costs": round(shares * o * cost + settings.commission, 2)})
        # 3. at the close: mark positions and SPY total-return benchmark
        for t, p in positions.items():
            day = (closes.get(t) or {}).get(d) or {}
            if day.get("c"):
                last_close[t] = day["c"]
        spy_day = (closes.get("SPY") or {}).get(d) or {}
        spy_c = spy_day.get("c")
        if spy_c:
            if spy_prev:
                spy_tr *= (spy_c + (spy_day.get("div") or 0.0)) * (spy_day.get("split") or 1.0) / spy_prev
            spy_prev = spy_c
        equity_rows.append({"day": d, "equity": round(equity_now(), 2), "cash": round(cash, 2),
                            "positions": len(positions), "spy": spy_c, "spy_tr": round(spy_tr, 6) if spy_c else None})
    return {"trades": trades, "equity": equity_rows, "cash": cash,
            "positions": {t: {k: v for k, v in p.items() if k != "opened_i"} for t, p in positions.items()}}


def summary(result, settings=None):
    """Headline numbers for the Paper page: return vs SPY total return over the same days, Sharpe, max drawdown, trade counts."""
    import quant
    settings = settings or Settings.from_strategy(S)
    eq = result["equity"]
    if len(eq) < 2:
        return {"days": len(eq)}
    rets = {eq[0]["day"]: eq[0]["equity"] / settings.start_cash - 1} if settings.start_cash else {}
    for a, b in zip(eq, eq[1:]):
        if a["equity"]:
            rets[b["day"]] = b["equity"] / a["equity"] - 1
    spy_tr = [r for r in eq if r.get("spy_tr")]
    spy = [r for r in eq if r.get("spy")]
    spy_ret = (spy_tr[-1]["spy_tr"] / spy_tr[0]["spy_tr"] - 1 if len(spy_tr) >= 2 else
               spy[-1]["spy"] / spy[0]["spy"] - 1 if len(spy) >= 2 else None)
    closed = [t for t in result["trades"] if t["kind"] == "close"]
    return {"days": len(eq), "first": eq[0]["day"], "last": eq[-1]["day"],
            "start": settings.start_cash, "equity": eq[-1]["equity"], "return": eq[-1]["equity"] / settings.start_cash - 1,
            "spy_return": spy_ret,
            "sharpe": quant.sharpe(rets, 0.0, last=len(rets), min_days=20), "drawdown": quant.max_drawdown(rets),
            "opened": sum(1 for t in result["trades"] if t["kind"] == "open"), "closed": len(closed),
            "skipped": sum(1 for t in result["trades"] if t["kind"] == "skipped"),
            "won": sum(1 for t in closed if t["pnl"] > 0), "open_now": len(result["positions"])}
