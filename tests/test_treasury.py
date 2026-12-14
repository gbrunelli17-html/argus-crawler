"""sources/treasury.py and its page summary, on made-up feed pages (never real rates)."""
import unittest
from datetime import date

from sources import treasury

HEAD = ('<?xml version="1.0" encoding="utf-8"?><feed xmlns:d="http://schemas.microsoft.com/ado/2007/08/dataservices" '
        'xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata" xmlns="http://www.w3.org/2005/Atom">')


def entry(day, **rates):
    cells = "".join(f'<d:{k} m:type="Edm.Double">{v}</d:{k}>' for k, v in rates.items())
    return f'<entry><content type="application/xml"><m:properties><d:NEW_DATE m:type="Edm.DateTime">{day}T00:00:00</d:NEW_DATE>{cells}</m:properties></content></entry>'


def page(*entries):
    return HEAD + "".join(entries) + "</feed>"


class Reply:
    def __init__(self, text, status=200):
        self.text, self.status = text, status

    def raise_for_status(self):
        if self.status != 200:
            raise RuntimeError(f"HTTP {self.status}")


class Parse(unittest.TestCase):
    def test_reads_rates_and_leaves_missing_ones_out(self):
        got = treasury.parse(page(entry("2026-01-02", BC_3MONTH=1.0, BC_10YEAR=2.5),
                                  entry("2026-01-05", BC_3MONTH="", BC_10YEAR=2.4)))
        self.assertEqual(got["2026-01-02"], {"BC_3MONTH": 1.0, "BC_10YEAR": 2.5})
        self.assertEqual(got["2026-01-05"], {"BC_10YEAR": 2.4})     # an empty value is never filled in

    def test_spread_and_runs_below_zero(self):
        days = {"2026-01-0%d" % i: {"BC_3MONTH": 2.0, "BC_10YEAR": v} for i, v in zip(range(1, 7), [2.5, 1.9, 1.8, 2.1, 1.5, 1.9])}
        s = treasury.spread(days)
        self.assertEqual([v for _, v in s], [0.5, -0.1, -0.2, 0.1, -0.5, -0.1])
        self.assertEqual(treasury.inverted_runs(s), [["2026-01-02", "2026-01-03", 2, -0.2], ["2026-01-05", "2026-01-06", 2, -0.5]])


class Refresh(unittest.TestCase):
    def test_first_run_fetches_every_year_then_only_this_one(self):
        asked = []
        def get(url, params, **kw):
            y = params["field_tdr_date_value"]; asked.append(y)
            return Reply(page(entry(f"{y}-06-01", BC_10YEAR=3.0)))
        store = {}
        treasury.refresh(store, get=get, today=date(2018, 3, 1), say=lambda *_: None)
        self.assertEqual(asked, ["2016", "2017", "2018"])
        self.assertEqual(store["years_done"], [2016, 2017])
        asked.clear()
        treasury.refresh(store, get=get, today=date(2018, 3, 2), say=lambda *_: None)
        self.assertEqual(asked, ["2018"])                           # finished years aren't asked again
        self.assertEqual(store["status"]["status"], "ok")

    def test_a_failed_year_keeps_what_was_saved_and_is_tried_again(self):
        def get(url, params, **kw):
            return Reply("", 500) if params["field_tdr_date_value"] == "2017" else Reply(page(entry(params["field_tdr_date_value"] + "-06-01", BC_10YEAR=3.0)))
        store = {}
        treasury.refresh(store, get=get, today=date(2018, 3, 1), say=lambda *_: None)
        self.assertEqual(store["status"]["status"], "partly")
        self.assertIn("couldn't get 2017", store["status"]["detail"])
        self.assertNotIn(2017, store["years_done"])


class PageData(unittest.TestCase):
    def test_rates_summary(self):
        from dashboard import site_data
        self.assertIsNone(site_data.rates_summary({}))
        days = {"2025-12-10": {"BC_3MONTH": 4.0, "BC_2YEAR": 3.6, "BC_10YEAR": 4.1},
                "2026-11-10": {"BC_3MONTH": 4.4, "BC_2YEAR": 4.7, "BC_10YEAR": 4.3},
                "2026-12-11": {"BC_3MONTH": 4.37, "BC_2YEAR": 4.74, "BC_10YEAR": 4.88}}
        r = site_data.rates_summary({"days": days})
        self.assertEqual(r["dates"], {"now": "2026-12-11", "month": "2026-11-10", "year": "2025-12-10"})
        self.assertEqual(r["curves"]["now"], [["3 mo", 0.25, 4.37], ["2 yr", 2, 4.74], ["10 yr", 10, 4.88]])
        self.assertEqual(r["s3m"][-1], ["2026-12-11", 0.51])
        self.assertEqual(r["runs3m"], [["2026-11-10", "2026-11-10", 1, -0.1]])


if __name__ == "__main__":
    unittest.main()
