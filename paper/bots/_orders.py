"""Shared simulated orders. A missing next open leaves the order waiting."""
import timing


def make_order(ticker, sector, rule, why, text, link, public_at, trading_days, source):
    public = timing.to_ny(public_at)
    return {"id": f"{rule}|{ticker}|{public_at}|{link}", "ticker": ticker, "sector": sector,
            "rule": rule, "side": "long", "why": why, "text": text, "link": link,
            "public_at": public_at, "fill_day": timing.earliest_fill(public, trading_days),
            "source": source}


def finding_orders(findings, trading_days, rule, why, matches=None):
    orders = {}
    for f in findings:
        if f.get("rule") != rule or (matches and not matches(f)):
            continue
        order = make_order(f["ticker"], f.get("sector", "Other"), rule, why,
                           f.get("text", ""), f.get("link", ""), f.get("public_at"),
                           trading_days, f.get("source", "live"))
        if f.get("docs"):
            order["id"] = "|".join([rule, f["ticker"], ",".join(sorted(f["docs"]))])
        orders.setdefault(order["id"], order)
    return sorted(orders.values(), key=lambda o: (o["fill_day"] or "9999", o["id"]))
