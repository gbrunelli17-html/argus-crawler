from ._orders import finding_orders

BOT = {
    "id": "first_buyer", "name": "First buyer", "kind": "findings",
    "written": "2026-12-14", "results_seen": False,
    "blurb": "Tracks an insider's first reported purchase in the saved history.",
    "rules": ["Any first_buy finding of any strength.", "Hold 60 trading days. Stop at −20%."],
    "settings": {"hold_days": 60, "stop": -0.20},
}


def signals(findings, store, trading_days):
    return finding_orders(findings, trading_days, "first_buy", BOT["blurb"])
