"""Offline unit tests for the 4 keyless US government API adapters (Fiscal Data, BLS, USAspending, OpenFDA)."""
import unittest
from datetime import date

from sources import bls, fiscal_data, openfda, usaspending


class FakeResp:
    def __init__(self, code, payload):
        self.status_code, self._payload = code, payload

    def json(self):
        return self._payload


class PublicApisTest(unittest.TestCase):
    def test_fiscal_data_parses_debt_and_tga(self):
        debt_payload = {"data": [
            {"record_date": "2026-12-10", "tot_pub_debt_out_amt": "40800000000000.00", "debt_held_public_amt": "33000000000000.00"},
            {"record_date": "2026-12-09", "tot_pub_debt_out_amt": "40700000000000.00", "debt_held_public_amt": "32900000000000.00"},
        ]}
        tga_payload = {"data": [
            {"record_date": "2026-12-10", "account_type": "Treasury General Account (TGA) Opening Balance", "open_today_bal": "823000"},
            {"record_date": "2026-12-10", "account_type": "Total TGA Deposits (Table II)", "open_today_bal": "300000"},
        ]}
        store = {}
        def fake_get(url, **kw):
            return FakeResp(200, debt_payload if "debt_to_penny" in url else tga_payload)
        fiscal_data.refresh(store, get=fake_get, today=date(2026, 12, 14), say=lambda *_: None)
        self.assertEqual(store["debt"][-1], ["2026-12-10", 40.8, 33.0])
        self.assertEqual(store["tga"], [["2026-12-10", 823.0]])

    def test_bls_parses_series_and_yoy(self):
        payload = {"status": "REQUEST_SUCCEEDED", "Results": {"series": [
            {"seriesID": "CUSR0000SA0", "data": [
                {"year": "2026", "period": "M11", "value": "330.0"},
                {"year": "2025", "period": "M11", "value": "320.0"},
            ]},
            {"seriesID": "LNS14000000", "data": [{"year": "2026", "period": "M11", "value": "4.0"}]},
        ]}}
        store = {}
        n = bls.refresh(store, post=lambda *a, **k: FakeResp(200, payload), today=date(2026, 12, 14), say=lambda *_: None)
        self.assertEqual(n, 2)
        self.assertAlmostEqual(store["meta"]["CUSR0000SA0"]["latest"]["yoy"], 3.12, places=2)
        self.assertEqual(store["meta"]["LNS14000000"]["latest"]["value"], 4.0)

    def test_usaspending_parses_fiscal_years(self):
        payload = {"results": [
            {"time_period": {"fiscal_year": "2025"}, "aggregated_amount": 1020000000.0},
            {"time_period": {"fiscal_year": "2026"}, "aggregated_amount": 2290000000.0},
        ]}
        store = {}
        n = usaspending.refresh(store, tickers=["PLTR"], post=lambda *a, **k: FakeResp(200, payload), today=date(2026, 12, 14), say=lambda *_: None)
        self.assertEqual(n, 1)
        self.assertEqual(store["by_ticker"]["PLTR"]["years"], [["2025", 1.02], ["2026", 2.29]])

    def test_openfda_parses_recalls(self):
        payload = {"results": [
            {"report_date": "20261202", "recalling_firm": "Acme Pharma", "classification": "Class II",
             "status": "Ongoing", "reason_for_recall": "Labeling mismatch", "product_description": "Tablet 10mg"}
        ]}
        store = {}
        n = openfda.refresh(store, get=lambda *a, **k: FakeResp(200, payload), today=date(2026, 12, 14), say=lambda *_: None)
        self.assertEqual(n, 1)
        self.assertEqual(store["recalls"][0]["date"], "2026-12-02")
        self.assertEqual(store["recalls"][0]["firm"], "Acme Pharma")


if __name__ == "__main__":
    unittest.main()
