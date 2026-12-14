"""Made-up closes only. No network calls or real price files."""
import json
import unittest
from datetime import date, datetime, timezone
from unittest.mock import Mock

from dashboard import site_data
from sources import prices, tiingo_prices


MON, TUE, WED = "2026-12-07", "2026-12-08", "2026-12-09"


class PriceCorrectionsTest(unittest.TestCase):
    def test_different_closes_keep_the_original_and_each_first_observation(self):
        original = {"c": 100, "src": "finnhub"}
        store = {"closes": {"AAA": {MON: original.copy()}}}
        first = {"c": 101, "src": "tiingo", "o": 99, "h": 102, "l": 98, "v": 500, "div": 0.5, "split": 2}
        self.assertEqual(prices.merge_day(store, "AAA", MON, first, today=date(2026, 12, 8)), "differs")
        versions = store["corrections"]["AAA"][MON]
        self.assertEqual(versions, [{**first, "seen": TUE}])

        # Seeing the same close again must leave the first date and volume intact.
        self.assertEqual(prices.merge_day(store, "AAA", MON, {**first, "v": 600}, today=date(2026, 12, 9)), "differs")
        second = {"c": 102, "src": "tiingo"}
        self.assertEqual(prices.merge_day(store, "AAA", MON, second, today=date(2026, 12, 9)), "differs")
        self.assertEqual(store["corrections"]["AAA"][MON], [{**first, "seen": TUE}, {**second, "seen": WED}])
        self.assertEqual(store["closes"]["AAA"][MON], original)

    def test_added_and_same_do_not_create_corrections(self):
        store = {}
        self.assertEqual(prices.merge_day(store, "AAA", MON, {"c": 100, "src": "finnhub"}), "added")
        self.assertEqual(prices.merge_day(store, "AAA", MON, {"c": 100.01, "src": "tiingo", "v": 50}), "same")
        self.assertEqual(store["closes"]["AAA"][MON]["v"], 50)
        self.assertEqual(prices.corrections_for(store, "AAA"), [])
        self.assertNotIn("corrections", store)

    def test_both_sources_keep_their_own_dates_and_survive_json_reload(self):
        store = {"closes": {"AAA": {MON: {"c": 100}, TUE: {"c": 100}}}}
        close = datetime(2026, 12, 8, 16, tzinfo=prices.NY)
        now = datetime(2026, 12, 9, 1, tzinfo=timezone.utc)  # still Tuesday in New York
        prices.record(store, "AAA", {"c": 101, "pc": 100, "t": close.timestamp()}, now)
        store = json.loads(json.dumps(store))
        response = Mock(status_code=200)
        response.json.return_value = [{"date": MON, "close": 99}, {"date": TUE, "close": 101}]
        tiingo_prices.refresh(store, ["AAA"], key="test", get=Mock(return_value=response),
                              today=date(2026, 12, 9), say=lambda message: None)
        self.assertEqual(prices.corrections_for(json.loads(json.dumps(store)), "AAA"), [
            {"day": MON, "c": 99, "src": "tiingo", "seen": WED},
            {"day": TUE, "c": 101, "src": "finnhub", "seen": TUE},
            {"day": TUE, "c": 101, "src": "tiingo", "seen": WED},
        ])

    def test_dashboard_skips_a_missing_trading_day(self):
        store = {"closes": {
            "SPY": {MON: {"c": 200}, TUE: {"c": 220}, WED: {"c": 209}},
            "AAA": {MON: {"c": 100}, WED: {"c": 121}},
        }}
        stats = site_data.stats(store, ["AAA", "SPY"])
        # 121 / 100 - 1 = 21% over two days. Neither daily return is known.
        self.assertEqual(stats["co"]["AAA"]["px"], [100, None, 121])
        self.assertEqual(stats["co"]["AAA"]["ret"], [None, None])
        # SPY has both daily moves: 20 / 200 = 10% and -11 / 220 = -5%.
        self.assertEqual(stats["co"]["SPY"]["ret"], [0.1, -0.05])
