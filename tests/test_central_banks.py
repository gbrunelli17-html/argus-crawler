"""sources/ecb_rates.py, the ECB and Bank of England dates in sources/schedules.py, and the page data's privacy split."""
import unittest
from datetime import date

from sources import ecb_rates, schedules

CSV = ("KEY,FREQ,REF_AREA,CURRENCY,PROVIDER_FM,INSTRUMENT_FM,PROVIDER_FM_ID,DATA_TYPE_FM,TIME_PERIOD,OBS_VALUE\n"
       "FM.B.U2.EUR.4F.KR.DFR.LEV,B,U2,EUR,4F,KR,DFR,LEV,2020-01-01,1.0\n"
       "FM.B.U2.EUR.4F.KR.DFR.LEV,B,U2,EUR,4F,KR,DFR,LEV,2021-01-01,1.5\n"
       "FM.B.U2.EUR.4F.KR.DFR.LEV,B,U2,EUR,4F,KR,DFR,LEV,2030-01-01,2.0\n"
       "FM.B.U2.EUR.4F.KR.MLFR.LEV,B,U2,EUR,4F,KR,MLFR,LEV,2020-01-01,oops\n")


class Reply:
    def __init__(self, text, status=200):
        self.text, self.status = text, status

    def raise_for_status(self):
        if self.status != 200:
            raise RuntimeError(f"HTTP {self.status}")


class EcbRates(unittest.TestCase):
    def test_parse_and_latest(self):
        got = ecb_rates.parse(CSV)
        self.assertEqual(got, {"DFR": [["2020-01-01", 1.0], ["2021-01-01", 1.5], ["2030-01-01", 2.0]]})
        now = ecb_rates.latest(got["DFR"], date(2026, 12, 13))
        self.assertEqual((now["rate"], now["since"], now["before"]), (1.5, "2021-01-01", 1.0))
        self.assertEqual(now["next"], ["2030-01-01", 2.0])          # announced for later: not in force yet
        self.assertIsNone(ecb_rates.latest(got["DFR"], date(2019, 1, 1)))

    def test_a_failed_fetch_keeps_the_saved_rates(self):
        store = {"rates": {"DFR": [["2020-01-01", 1.0]]}}
        ecb_rates.refresh(store, get=lambda *a, **k: Reply("", 503), say=lambda *_: None)
        self.assertEqual(store["rates"], {"DFR": [["2020-01-01", 1.0]]})
        self.assertEqual(store["status"]["status"], "partly")


class Calendars(unittest.TestCase):
    def test_bank_of_england_only_on_the_private_copy(self):
        span = (date(2026, 12, 1), date(2027, 2, 28))
        public = {e["kind"] for e in schedules.events(*span, private=False)}
        private = {e["kind"] for e in schedules.events(*span, private=True)}
        self.assertIn("ecb", public)
        self.assertNotIn("boe", public)
        self.assertIn("boe", private)

    def test_page_data_leaves_the_bank_of_england_out_of_the_public_copy(self):
        from dashboard import site_data
        outside, day = {"ecb": {"rates": ecb_rates.parse(CSV)}}, date(2026, 12, 13)
        pub = site_data.central_banks(outside, public=True, today=day)
        self.assertNotIn("boe", pub)
        self.assertNotIn("boe", {m["kind"] for m in pub["meetings"]})
        self.assertEqual(pub["ecb"]["DFR"]["now"]["rate"], 1.5)
        self.assertEqual(pub["ecbNext"]["d"], "2026-12-17")
        own = site_data.central_banks(outside, public=False, today=day)
        self.assertEqual(own["boe"]["rate"], schedules.BOE_RATE["rate"])
        self.assertIn("boe", {m["kind"] for m in own["meetings"]})


if __name__ == "__main__":
    unittest.main()
