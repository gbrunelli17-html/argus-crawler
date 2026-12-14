"""Seeded simulated baseline. Never use the process-wide random generator."""
import random
from datetime import datetime

import argus_crawler
import timing
from paper.bots import original

BOT = {"id": "random", "name": "Random", "kind": "baseline",
       "blurb": "Random simulated positions with Original's settings.",
       "written": "2026-12-14", "results_seen": False, "settings": {},
       "rules": ["Place as many simulated orders as Original, with the same settings.",
                 "Choose a random watched company and a random trading day for each, using seed 20261214."]}


def signals(findings, store, trading_days):
    if not trading_days:
        return []
    rng = random.Random(20261214)
    tickers = sorted(argus_crawler.SECTOR_OF)
    orders = []
    for order in original.signals(findings, store, trading_days):
        ticker = rng.choice(tickers)
        day = rng.choice(trading_days)
        public = datetime.fromisoformat(day + "T16:00").replace(tzinfo=timing.NY)
        orders.append({"id": "random|" + order["id"], "ticker": ticker, "sector": argus_crawler.SECTOR_OF[ticker],
                       "rule": "random", "side": "long", "why": BOT["rules"][1], "text": "", "link": "",
                       "public_at": public.isoformat(), "fill_day": timing.earliest_fill(public, trading_days),
                       "source": "baseline"})
    return orders
