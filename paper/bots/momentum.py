from math import prod
from pathlib import Path

import quant
import timing
import watchlist
from ._orders import make_order

BOT = {
    "id": "momentum", "name": "Momentum", "kind": "price",
    "written": "2026-12-14", "results_seen": False,
    "blurb": "Ranks watched companies by past return, skipping the last month.",
    "rules": ["On the first trading day of each month, rank the watchlist by return "
              "from trading day t−126 to t−21. That skips the last month.",
              "The top 5 get simulated orders, held 21 trading days, no stop.",
              "A company needs all 126 days saved to be ranked."],
    "settings": {"hold_days": 21, "stop": None},
}


def sectors():
    groups, _ = watchlist.load(Path(__file__).resolve().parents[2] / "watchlist.txt")
    return groups


def signals(findings, store, trading_days):
    groups = sectors()
    closes = store.get("closes") or {}
    orders = []
    for i in range(126, len(trading_days)):
        day = trading_days[i]
        if day[:7] == trading_days[i-1][:7]:
            continue
        history = trading_days[i-126:i]
        ranks = []
        for sector, tickers in groups.items():
            for ticker in tickers:
                rows = closes.get(ticker) or {}
                if not all(((rows.get(d) or {}).get("c") or 0) > 0 for d in history):
                    continue
                # Require the full history, but score only through t−21.
                prices = [(d, rows[d]["c"], rows[d].get("div") or 0, rows[d].get("split") or 1)
                          for d in history[:-20]]
                gain = prod(1 + r for r in quant.daily_returns(prices).values()) - 1
                ranks.append((-gain, ticker, sector))
        # Alphabetical order breaks ties.
        for negative_gain, ticker, sector in sorted(ranks)[:5]:
            text = f"{ticker} returned {-negative_gain:.2%} from {history[0]} to {history[-21]}."
            orders.append(make_order(ticker, sector, BOT["id"], BOT["blurb"], text, "",
                                     timing.end_of_day(day).isoformat(), trading_days, "price"))
    return orders
