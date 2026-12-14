"""sources/grid.py (EIA's grid monitor) and sources/pageviews.py (Wikipedia views): parsing, the "normal" each
is compared with, and fetching with a fake web. Made-up numbers only; nothing goes online."""
import unittest
from datetime import date, timedelta

from sources import grid, pageviews


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload, self.status_code = payload, status

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code} for https://x/?api_key=SECRET")


class Grid(unittest.TestCase):
    def test_parse_skips_rows_without_a_number(self):
        rows = [{"period": "2026-12-12", "type": "D", "value": "11206572"}, {"period": "2026-12-11", "type": "D", "value": None},
                {"period": "2026-12-14T00", "type": "DF", "value": "480000"}]
        self.assertEqual(grid.parse(rows), {"2026-12-12": {"D": 11206572.0}, "2026-12-14T00": {"DF": 480000.0}})

    def test_normal_uses_the_same_weekday_in_earlier_years(self):
        day = date(2026, 12, 9)   # a Wednesday
        daily = {day.isoformat(): 120.0}
        for back in range(1, 6):
            for w in range(-3, 4):
                d = day - timedelta(weeks=52 * back) + timedelta(weeks=w)
                daily[d.isoformat()] = 100.0
                daily[(d + timedelta(days=3)).isoformat()] = 1.0   # a Saturday: never compared with a Wednesday
        n = grid.normal(daily, day.isoformat())
        self.assertEqual((n["normal"], n["n"]), (100.0, 35))
        self.assertAlmostEqual(n["ratio"], 1.2)

    def test_no_normal_without_enough_history(self):
        self.assertIsNone(grid.normal({"2026-12-09": 5.0, "2025-12-10": 5.0}, "2026-12-09"))
        self.assertIsNone(grid.normal({}, "2026-12-09"))

    def test_latest_hour(self):
        h = {"2026-12-13T23": {"D": 1.0, "DF": 2.0}, "2026-12-14T00": {"DF": 3.0}}
        self.assertEqual(grid.latest_hour(h), {"hour": "2026-12-13T23", "mwh": 1.0, "forecast": 2.0})

    def test_refresh_and_a_scrubbed_failure(self):
        def get(url, params, timeout):
            if "daily" in url:
                return FakeResponse({"response": {"data": [{"period": "2026-12-12", "type": "D", "value": "10"}]}})
            return FakeResponse({"response": {"data": [{"period": "2026-12-14T00", "type": "D", "value": "4"}]}})
        store = {}
        self.assertEqual(grid.refresh(store, key="SECRET", get=get, say=lambda *_: None), 1)
        self.assertEqual(store["daily"], {"2026-12-12": 10.0})
        self.assertEqual(store["status"]["status"], "ok")
        grid.refresh(store, key="SECRET", get=lambda *a, **k: FakeResponse({}, 500), say=lambda *_: None)
        self.assertEqual(store["status"]["status"], "failed")
        self.assertNotIn("SECRET", store["status"]["detail"])
        self.assertEqual(store["daily"], {"2026-12-12": 10.0})   # the saved days stay

    def test_no_key(self):
        store = {}
        self.assertEqual(grid.refresh(store, key=""), 0)
        self.assertEqual(store["status"]["status"], "key missing")


WIKIDATA_ANSWER = {"results": {"bindings": [
    {"cik": {"value": "0000000001"}, "item": {"value": "http://www.wikidata.org/entity/Q1"}, "article": {"value": "https://en.wikipedia.org/wiki/Alpha_Inc."}},
    {"cik": {"value": "0000000002"}, "item": {"value": "http://www.wikidata.org/entity/Q2"}},
    {"cik": {"value": "0000000003"}, "item": {"value": "http://www.wikidata.org/entity/Q3"}, "article": {"value": "https://en.wikipedia.org/wiki/Gamma"}},
    {"cik": {"value": "0000000003"}, "item": {"value": "http://www.wikidata.org/entity/Q33"}, "article": {"value": "https://en.wikipedia.org/wiki/Gamma_Group"}},
]}}


class Pageviews(unittest.TestCase):
    def test_articles_only_when_unambiguous(self):
        out = pageviews.find_articles({"AAA": "1", "BBB": "2", "CCC": "3", "DDD": "4"}, get=lambda *a, **k: FakeResponse(WIKIDATA_ANSWER))
        self.assertEqual(out["AAA"], {"article": "Alpha_Inc.", "item": "Q1"})
        self.assertIn("no English Wikipedia article", out["BBB"]["none"])
        self.assertIn("more than one", out["CCC"]["none"])
        self.assertIn("no item", out["DDD"]["none"])

    def test_parse(self):
        p = {"items": [{"timestamp": "2026120100", "views": 14023}, {"timestamp": "bad", "views": 1}, {"timestamp": "2026120200", "views": None}]}
        self.assertEqual(pageviews.parse(p), {"2026-12-01": 14023})

    def test_refresh_asks_only_for_new_days(self):
        asked = []
        def get(url, params=None, headers=None, timeout=None):
            self.assertTrue(headers["User-Agent"].startswith("sec-crawler/"))
            if "wikidata" in url:
                return FakeResponse(WIKIDATA_ANSWER)
            asked.append(url)
            return FakeResponse({"items": [{"timestamp": "2026121200", "views": 7}]})
        store = {"views": {"AAA": {"2026-12-10": 5}}}
        added = pageviews.refresh(store, {"AAA": "1", "BBB": "2"}, get=get, today=date(2026, 12, 13), sleep=lambda s: None, say=lambda *_: None)
        self.assertEqual(added, 1)
        self.assertEqual(len(asked), 1)   # BBB has no article: never asked
        self.assertTrue(asked[0].endswith("/Alpha_Inc./daily/20261211/20261212"))
        self.assertEqual(store["views"]["AAA"], {"2026-12-10": 5, "2026-12-12": 7})

    def test_a_second_refusal_stops_and_leaves_the_rest(self):
        class R(FakeResponse):
            headers = {"Retry-After": "2"}
        waits = []
        def get(url, params=None, headers=None, timeout=None):
            return FakeResponse(WIKIDATA_ANSWER) if "wikidata" in url else R({}, 429)
        store = {}
        pageviews.refresh(store, {"AAA": "1", "CCC": "3"}, get=get, today=date(2026, 12, 13), sleep=waits.append, say=lambda *_: None)
        self.assertEqual(waits, [2])   # waited as asked once, then stopped
        self.assertEqual(store["status"]["status"], "partly")
        self.assertIn("1 left for the next check", store["status"]["detail"])

    def test_attention(self):
        days = {(date(2026, 1, 1) + timedelta(days=i)).isoformat(): 100 for i in range(90)}
        days["2026-04-01"] = 300
        a = pageviews.attention(days)
        self.assertEqual((a["day"], a["normal"], a["ratio"]), ("2026-04-01", 100, 3.0))
        self.assertIsNone(pageviews.attention({"2026-01-01": 5}))


if __name__ == "__main__":
    unittest.main()


class PageData(unittest.TestCase):
    """dashboard/site_data.py's summaries of the two sources (both public: EIA public domain, Wikimedia CC0)."""

    def test_grid_summary(self):
        from dashboard import site_data
        self.assertIsNone(site_data.grid_summary({}))
        daily = {(date(2026, 1, 1) + timedelta(days=i)).isoformat(): 1e7 for i in range(30)}
        g = site_data.grid_summary({"daily": daily, "hourly": {"2026-01-30T05": {"D": 4.0e5, "DF": 4.1e5}}})
        self.assertEqual(g["days"][-1], ["2026-01-30", 10000.0, None])   # GWh; no normal without earlier years
        self.assertIsNone(g["newest"])
        self.assertEqual(g["hour"], {"hour": "2026-01-30T05", "mwh": 4.0e5, "forecast": 4.1e5})

    def test_attention_summary_says_why_a_company_is_missing(self):
        from dashboard import site_data
        views = {(date(2026, 1, 1) + timedelta(days=i)).isoformat(): 10 for i in range(40)}
        a = site_data.attention_summary({"articles": {"AAA": {"article": "Alpha"}, "BBB": {"none": "no item"}, "CCC": {"article": "Gamma"}},
                                         "views": {"AAA": views}}, ["AAA", "BBB", "CCC", "DDD"])
        self.assertEqual(sorted(a["cos"]), ["AAA"])
        self.assertEqual(a["cos"]["AAA"]["now"]["ratio"], 1.0)
        self.assertEqual(a["none"], {"BBB": "no item", "CCC": "views not fetched yet", "DDD": "not looked up yet"})

    def test_coverage_cards_on_the_public_copy(self):
        from dashboard import site_data
        outside = {"grid": {"daily": {"2026-12-12": 11206572.0}},
                   "pageviews": {"articles": {"AAA": {"article": "Alpha_Inc."}}, "views": {"AAA": {"2026-12-12": 4920}}}}
        cards = {c["name"]: c for c in site_data.coverage_cards([], {"AAA": {}}, outside, public=True)}
        self.assertIn("11.21 TWh", cards["Electricity demand"]["sample"])
        self.assertEqual(cards["Wikipedia views"]["link"], "https://en.wikipedia.org/wiki/Alpha_Inc.")
        self.assertIn("4,920 views", cards["Wikipedia views"]["sample"])
