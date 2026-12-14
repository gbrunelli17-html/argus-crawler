"""The existing simulated account supplies this bot's live record."""
from paper import engine

BOT = {"id": "original", "name": "Original", "kind": "findings",
       "blurb": "The existing simulated paper strategy.",
       "written": "2026-12-14", "results_seen": False, "settings": {},
       "rules": ["Use insider_cluster or first_buy findings of medium or high strength.",
                 "Hold for 20 trading days. Exit at the next open after a close 15% or more below entry."]}


def signals(findings, store, trading_days):
    return engine.plan_orders(findings, trading_days)
