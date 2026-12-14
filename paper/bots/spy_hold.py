"""A standing simulated allocation, independent of any price observation."""
from datetime import date, timedelta

import timing

BOT = {"id": "spy_hold", "name": "SPY", "kind": "baseline",
       "blurb": "One simulated position in SPY.",
       "written": "2026-12-14", "results_seen": False,
       "settings": {"size": 1.0, "max_position": 1.0, "max_sector": 1.0,
                    "hold_days": 10**9, "stop": None},
       "rules": ["Use 100% of simulated cash for whole shares of SPY at the first open. Hold to the end."]}


def standing_order(public, days):
    return {"id": "spy_hold", "ticker": "SPY", "sector": "Index", "rule": "spy_hold",
            "side": "long", "why": BOT["rules"][0], "text": "", "link": "",
            "public_at": public.isoformat(), "fill_day": timing.earliest_fill(public, days), "source": "baseline"}


def signals(findings, store, trading_days):
    if not trading_days:
        return []
    # The backtest starts with the allocation already decided before the first open.
    prior = date.fromisoformat(trading_days[0]) - timedelta(days=1)
    return [standing_order(timing.end_of_day(prior.isoformat()), trading_days)]
