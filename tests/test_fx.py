"""sources/fx.py and its page summary, on made-up ECB answers (never real rates)."""
import unittest

from sources import fx

CSV = ("KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\n"
       "EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2025-12-01,1.0\n"
       "EXR.D.JPY.EUR.SP00.A,D,JPY,EUR,SP00,A,2025-12-01,150\n"
       "EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2026-12-01,1.25\n"
       "EXR.D.JPY.EUR.SP00.A,D,JPY,EUR,SP00,A,2026-12-01,200\n"
       "EXR.D.GBP.EUR.SP00.A,D,GBP,EUR,SP00,A,2026-12-01,NaN-ish\n")


class Reply:
    def __init__(self, text, status=200):
        self.text, self.status = text, status

    def raise_for_status(self):
        if self.status != 200:
            raise RuntimeError(f"HTTP {self.status}")


class Rates(unittest.TestCase):
    def test_parse_skips_unreadable_values(self):
        got = fx.parse(CSV)
        self.assertEqual(got["2026-12-01"], {"USD": 1.25, "JPY": 200.0})

    def test_per_dollar_and_change(self):
        days = fx.parse(CSV)
        self.assertAlmostEqual(fx.per_dollar(days["2026-12-01"], "JPY"), 160.0)   # 200 yen per euro / 1.25 dollars per euro
        self.assertAlmostEqual(fx.per_dollar(days["2026-12-01"], "USD"), 0.8)     # euros per dollar
        self.assertAlmostEqual(fx.change(days, "JPY", 365), 160 / 150 - 1)
        self.assertIsNone(fx.per_dollar({"JPY": 200}, "JPY"))                      # no dollar rate that day: nothing made up
        self.assertIsNone(fx.change(days, "JPY", 3650))

    def test_refresh_starts_from_the_newest_saved_day_and_keeps_data_on_failure(self):
        asked = []
        def get(url, params, **kw):
            asked.append(params["startPeriod"])
            return Reply(CSV)
        store = {"days": {"2026-11-30": {"USD": 1.2}}}
        self.assertEqual(fx.refresh(store, get=get, say=lambda *_: None), 2)
        self.assertEqual(asked, ["2026-11-30"])
        self.assertEqual(store["status"]["status"], "ok")
        fx.refresh(store, get=lambda *a, **k: Reply("", 503), say=lambda *_: None)
        self.assertEqual(store["status"]["status"], "partly")
        self.assertIn("2026-12-01", store["days"])

    def test_page_summary(self):
        from dashboard import site_data
        self.assertIsNone(site_data.fx_summary({}))
        f = site_data.fx_summary({"days": fx.parse(CSV)})
        self.assertEqual([r["cur"] for r in f["rows"]], ["USD", "JPY"])
        self.assertEqual(f["eurusd"], [["2025-12-01", 1.0], ["2026-12-01", 1.25]])
        self.assertAlmostEqual(f["rows"][1]["y1"], 160 / 150 - 1)


if __name__ == "__main__":
    unittest.main()
