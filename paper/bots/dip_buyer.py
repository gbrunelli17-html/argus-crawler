BOT = {
    "id": "dip_buyer", "name": "Dip buyer", "kind": "findings",
    "written": "2026-12-14", "results_seen": False,
    "blurb": "Inactive. Market extremes compare quarterly figures across companies.",
    "rules": ["Not active: saved findings don't say which way the price moved in one day.",
              "A market_extreme finding for a large one-day fall.",
              "Hold 10 trading days. Stop at −10%."],
    "settings": {"hold_days": 10, "stop": -0.10},
}


def signals(findings, store, trading_days):
    return []
