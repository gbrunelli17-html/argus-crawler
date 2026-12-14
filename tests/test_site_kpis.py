"""The home web's filings, the KPI strip and each company's state (made-up data, no internet)."""
import unittest
from datetime import date

from dashboard import site_data

TODAY = date(2026, 12, 12)


def f4(day, code, value, trade_day=None):
    return {"ticker": "AAA", "form": "4", "date": day,
            "insider": {"owner": "X", "txs": [{"date": trade_day or day, "code": code, "value": value}]}}


class WebTest(unittest.TestCase):
    def test_one_strand_per_kind_and_only_the_last_30_days(self):
        fs = [{"ticker": "A", "form": "4", "date": "2026-12-11"}, {"ticker": "B", "form": "8-K/A", "date": "2026-12-01"},
              {"ticker": "C", "form": "13G", "date": "2026-11-20"}, {"ticker": "D", "form": "10-K", "date": "2026-10-01"},
              {"ticker": "E", "form": "S-8", "date": "2026-12-10"}]
        w = site_data.web_filings(fs, TODAY)
        self.assertEqual({s[0]: s[2] for s in w["strands"]}, {"4": 1, "144": 0, "8-K": 1, "13": 1, "rep": 0})
        self.assertEqual(w["rows"][0], ["A", "4", "2026-12-11"])      # newest first
        self.assertEqual(w["newest"], "2026-12-11")

    def test_nothing_saved_means_no_nodes_not_made_up_ones(self):
        w = site_data.web_filings([], TODAY)
        self.assertEqual(w["rows"], [])
        self.assertIsNone(w["newest"])


class KpiTest(unittest.TestCase):
    def kpi(self, filings=(), found=(), q=None, stories=None):
        return {k["id"]: k for k in site_data.kpis(list(filings), list(found), q or {}, stories or {}, TODAY)}

    def test_net_selling_is_sales_minus_buys_in_45_days(self):
        k = self.kpi([f4("2026-12-10", "S", 1000.0), f4("2026-12-09", "P", 300.0),
                      f4("2026-10-01", "S", 5000.0),            # too old
                      f4("2026-12-08", "A", 9999.0)])["net"]     # a grant: not a market trade
        self.assertEqual(k["v"], 700.0)
        self.assertEqual(len(k["spark"]), 12)
        self.assertEqual(k["spark"][-1], 700.0)

    def test_counts_by_window(self):
        k = self.kpi([{"form": "144", "date": "2026-12-10"}, {"form": "144", "date": "2026-12-01"},
                      {"form": "13D", "date": "2026-11-20"}, {"form": "13D", "date": "2026-11-21", "amend": True}],
                     [{"strength": "high", "date": "2026-12-11"}, {"strength": "medium", "date": "2026-12-11"}],
                     {"AAA": {"s": {"Revenue": [["2026-06-30", 1, 0], ["2026-09-30", 2, 0]], "Net income": [["2026-09-30", 1, 0]]}}},
                     {"AAA": [{"first": "2026-12-11T09:00:00+00:00"}, {"first": "2026-11-01T09:00:00+00:00"}]})
        self.assertEqual(k["144"]["v"], 1)
        self.assertEqual(k["13d"]["v"], 1)          # the amendment isn't a new stake
        self.assertEqual(k["high"]["v"], 1)
        self.assertEqual(k["xbrl"]["v"], 2)         # two distinct quarter ends
        self.assertIsNone(k["xbrl"]["spark"])
        self.assertEqual(k["news"]["v"], 1)
        self.assertIsNone(k["news"]["spark"])      # older weeks aren't fully kept, so no weekly chart

    def test_weekly_windows_end_today(self):
        self.assertEqual(site_data._weekly(TODAY, [("2026-12-12", 1), ("2026-12-05", 2), ("2026-12-06", 4)], weeks=2), [2, 5])


class StateTest(unittest.TestCase):
    def test_company_rows_carry_state_and_city(self):
        rows = site_data.companies([], {"AAA": {"name": "A", "state": "CA", "city": "CUPERTINO"}, "BBB": {"name": "B"}},
                                   {"AAA": "Tech"}, [])
        by = {r["t"]: r for r in rows}
        self.assertEqual((by["AAA"]["st"], by["AAA"]["city"]), ("CA", "Cupertino"))
        self.assertIsNone(by["BBB"]["st"])


class MapTest(unittest.TestCase):
    def test_the_dot_grid_loads_and_has_every_lower_48_state(self):
        m = site_data.us_map()
        self.assertGreater(len(m["dots"]), 1000)
        self.assertEqual(len({d[2] for d in m["dots"]}), 48)
        self.assertIn("DC", m["centers"])



class FedTest(unittest.TestCase):
    def test_only_fed_items_newest_first(self):
        h = {"items": [{"feed": "fed_rss", "title": "Old", "published": "2026-11-01T10:00:00+00:00", "topics": ["Federal Reserve", "Monetary policy"]},
                       {"feed": "gdelt", "title": "Not the Fed", "published": "2026-12-10T10:00:00+00:00"},
                       {"feed": "fed_rss", "title": "New", "link": "https://www.federalreserve.gov/x", "published": "2026-12-04T21:30:00+00:00"}]}
        rows = site_data.fed_news(h)
        self.assertEqual([r["title"] for r in rows], ["New", "Old"])
        self.assertEqual(rows[1]["topics"], ["Monetary policy"])
        self.assertEqual(site_data.fed_news(None), [])
        keyed = {"items": {str(k): x for k, x in enumerate(h["items"])}}      # how the store really keeps them
        self.assertEqual([r["title"] for r in site_data.fed_news(keyed)], ["New", "Old"])


if __name__ == "__main__":
    unittest.main()
