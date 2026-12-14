"""EIA oil and gas: parsing, the missing key, a series EIA doesn't know, and the key never in an error. Made-up data."""
import unittest

from sources import eia


class Reply:
    def __init__(self, code, payload):
        self.status_code, self.payload = code, payload

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"{self.status_code} error for url https://api.eia.gov/v2/x?api_key=SECRETKEY123&length=5")


ROWS = {"response": {"data": [{"period": "2026-12-01", "value": "70.5", "series-units": "$/BBL"},
                              {"period": "2026-12-02", "value": "71.25"}, {"period": "2026-12-03", "value": None}]}}


class EiaTests(unittest.TestCase):
    def test_publication_credit(self):
        source = "Source: U.S. Energy Information Administration"
        self.assertEqual(eia.credit("2026-12-10"), source + " (Dec 2026)")
        for missing in (None, "", "2026-02-31"):
            self.assertEqual(eia.credit(missing), source + " (EIA), data as published on eia.gov; publication date not recorded")

    def test_period_and_fetch_time_are_not_publication_dates(self):
        from dashboard.headlines_view import energy_panel

        store = {}
        response = dict(ROWS["response"], frequency="daily", dateFormat="YYYY-MM-DD", total="3")
        eia.refresh(store, key="test", get=lambda *args: Reply(200, {"response": response}))
        store["fetched"] = "2026-12-10"
        self.assertIn(eia.credit(), energy_panel(store))
        self.assertNotIn(eia.credit("2026-12-10"), energy_panel(store))

    def test_parse_newest_first_and_skips_empty(self):
        self.assertEqual(eia.parse(ROWS), ("$/BBL", [["2026-12-02", 71.25], ["2026-12-01", 70.5]]))

    def test_no_key_fetches_nothing(self):
        store = {}
        self.assertEqual(eia.refresh(store, key="", get=lambda *a: self.fail("fetched without a key")), 0)
        self.assertEqual(store["status"]["status"], "key missing")

    def test_unknown_series_and_errors_never_show_the_key(self):
        said, store = [], {}
        replies = iter([Reply(200, ROWS), Reply(200, {"response": {"data": []}}), Reply(500, {}), Reply(200, ROWS), Reply(200, ROWS)])
        got = eia.refresh(store, key="SECRETKEY123", get=lambda url, params: next(replies), say=said.append)
        self.assertEqual(got, 3)
        self.assertEqual(store["status"]["status"], "partly")
        self.assertIn("series not found", store["status"]["detail"])
        self.assertNotIn("SECRETKEY123", repr(store) + " ".join(said))
        self.assertEqual(store["series"]["wti"]["points"][0], ["2026-12-02", 71.25])


if __name__ == "__main__":
    unittest.main()
