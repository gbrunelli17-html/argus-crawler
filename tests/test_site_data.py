"""dashboard/site_data.py: the numbers the site's pages draw from (made-up data only)."""
import unittest

from dashboard import site_data


class QuartersTest(unittest.TestCase):
    def test_last_twelve_quarters_with_derived_marked(self):
        pts = [[f"2023-{m:02d}-28", m * 1e9, m == 12] for m in range(1, 13)] + [["2024-03-31", 13e9, False], ["2024-06-30", 14e9, False]]
        out = site_data.quarters({"AAA": {"history": {"series": {"Revenue": pts}, "link": "L", "filed": "2024-08-01"}},
                                  "BBB": {"history": {}}})
        self.assertEqual(list(out), ["AAA"])                     # no history: left out, never made up
        rev = out["AAA"]["s"]["Revenue"]
        self.assertEqual(len(rev), 12)                           # the newest twelve
        self.assertEqual(rev[-1], ["2024-06-30", 14e9, 0])
        self.assertIn(["2023-12-28", 12e9, 1], rev)              # year minus nine months is marked


class PlacementTest(unittest.TestCase):
    def test_no_frames_means_no_placement(self):
        self.assertIsNone(site_data.placement({}, {"AAA": {"cik": "1"}}))


class EventsTest(unittest.TestCase):
    def test_filings_and_open_market_trades_since_a_date(self):
        filings = [
            {"ticker": "AAA", "form": "10-Q", "date": "2026-05-01"},
            {"ticker": "AAA", "form": "8-K/A", "date": "2026-06-01"},
            {"ticker": "AAA", "form": "144", "date": "2026-06-02"},                     # notices aren't marked
            {"ticker": "AAA", "form": "10-K", "date": "2024-01-01"},                    # before the window
            {"ticker": "AAA", "form": "4", "date": "2026-07-03", "insider": {"txs": [
                {"code": "S", "date": "2026-07-01"}, {"code": "S", "date": "2026-07-01"},  # one mark per day and kind
                {"code": "P", "date": "2026-07-02"}, {"code": "A", "date": "2026-07-02"}]}},  # grants aren't trades
        ]
        self.assertEqual(site_data.events(filings, "2025-12-01"),
                         {"AAA": [["2026-05-01", "filing", "10-Q"], ["2026-06-01", "filing", "8-K/A"],
                                  ["2026-07-01", "sell", "2 sales"], ["2026-07-02", "buy", "1 buy"]]})


class TradesOwnersShortsTest(unittest.TestCase):
    def test_open_market_trades_newest_first(self):
        filings = [{"ticker": "AAA", "form": "4", "date": "2026-07-03", "link": "L1", "insider": {"owner": "Pat Doe", "role": "CFO", "plan_10b5_1": True, "txs": [
                       {"date": "2026-07-01", "code": "S", "shares": 100.0, "price": 10.0, "value": 1000.0},
                       {"date": "2026-07-01", "code": "M", "shares": 5.0, "price": 1.0, "value": 5.0}]}},       # option exercise: left out
                   {"ticker": "AAA", "form": "4", "date": "2026-08-03", "link": "L2", "insider": {"owner": "Sam Roe", "role": "Director", "txs": [
                       {"date": "2026-08-01", "code": "P", "shares": 50.0, "price": 12.0, "value": 600.0}]}},
                   {"ticker": "AAA", "form": "4", "date": "2020-01-03", "link": "L0", "insider": {"owner": "Old", "txs": [
                       {"date": "2020-01-01", "code": "P", "shares": 1.0, "price": 1.0, "value": 1.0}]}}]
        out = site_data.trades(filings, "2025-12-01")["AAA"]
        self.assertEqual([x["d"] for x in out], ["2026-08-01", "2026-07-01"])
        self.assertEqual(out[1], {"d": "2026-07-01", "who": "Pat Doe", "role": "CFO", "buy": 0, "sh": 100.0, "px": 10.0, "v": 1000.0, "plan": 1, "link": "L1"})

    def test_owners_keep_only_the_counts_and_top_holders(self):
        funds = {"companies": {"AAA": {"cusip": "x", "period": "2026-06-30", "before": "2026-03-31", "filers": 9, "shares": 90,
                                       "left_out": 1, "filers_before": 8, "shares_before": 80, "left_out_before": 0,
                                       "top": [{"cik": "1", "name": "Fund", "shares": 50, "value": 500, "shares_before": 40}]}}}
        o = site_data.owners(funds)["AAA"]
        self.assertNotIn("cusip", o)
        self.assertEqual((o["filers"], o["top"][0]["name"]), (9, "Fund"))
        self.assertEqual(site_data.owners(None), {})

    def test_short_volume_ratio_and_short_interest_stay_apart(self):
        shorts = {"days": {"2026-12-04": {"AAA": {"short": 25.0, "total": 100.0}}, "2026-12-03": {"AAA": {"short": 0, "total": 0}},
                           "2026-11-26": None}}                     # a market holiday is saved as None
        si = {"dates": {"2026-11-13": {"AAA": {"short": 1000, "before": 900, "avg_volume": 500, "days_to_cover": 2.0}}}}
        out = site_data.short_data(shorts, si)["AAA"]
        self.assertEqual(out["vol"], [["2026-12-04", 0.25]])       # a day with no volume is left out, not 0%
        self.assertEqual(out["si"], [["2026-11-13", 1000, 900, 2.0]])


if __name__ == "__main__":
    unittest.main()
