from ._orders import finding_orders

BOT = {
    "id": "shrinking_shares", "name": "Shrinking shares", "kind": "findings",
    "written": "2026-12-14", "results_seen": False,
    "blurb": "Diluted share count fell from a year earlier.",
    "rules": ["A share_count finding where the share count fell.",
              "Hold 60 trading days. Stop at −15%."],
    "settings": {"hold_days": 60, "stop": -0.15},
}


def fell(finding):
    # findings/accounting.py saves ["Change", pct(chg)] even when the chart is removed.
    for label, value in finding.get("numbers") or []:
        if label == "Change" and isinstance(value, str) and value.endswith("%"):
            try:
                return float(value[:-1]) < 0
            except ValueError:
                return False
    return False


def signals(findings, store, trading_days):
    return finding_orders(findings, trading_days, "share_count", BOT["blurb"], fell)
