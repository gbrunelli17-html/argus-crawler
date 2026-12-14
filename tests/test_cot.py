"""sources/cot.py and its page summary, on made-up CFTC rows (never real positions)."""
import unittest
from datetime import date, timedelta

from sources import cot


def row(day, oi, ml, ms, pl, ps):
    return {"report_date_as_yyyy_mm_dd": f"{day}T00:00:00.000", "open_interest_all": str(oi),
            "m_money_positions_long_all": str(ml), "m_money_positions_short_all": str(ms),
            "prod_merc_positions_long": str(pl), "prod_merc_positions_short": str(ps)}


class Reply:
    def __init__(self, rows, status=200):
        self.rows, self.status = rows, status

    def json(self):
        return self.rows

    def raise_for_status(self):
        if self.status != 200:
            raise RuntimeError(f"HTTP {self.status}")


class Parse(unittest.TestCase):
    def test_reads_rows_and_skips_broken_ones(self):
        got = cot.parse([row("2026-12-08", 1000, 300, 100, 50, 400), {"report_date_as_yyyy_mm_dd": "2026-12-01T00:00:00.000"}], cot.DISAGG)
        self.assertEqual(got, {"2026-12-08": [1000, 300, 100, 50, 400]})


class Refresh(unittest.TestCase):
    def test_asks_by_code_and_only_after_the_last_saved_week(self):
        asked = []
        def get(url, params, **kw):
            asked.append(params["$where"])
            return Reply([row("2026-12-08", 1000, 300, 100, 50, 400)] if "067651" in params["$where"] else [])
        store = {"weeks": {"wti": {"2026-12-01": [900, 200, 100, 50, 300]}}}
        new = cot.refresh(store, get=get, today=date(2026, 12, 13), say=lambda *_: None)
        self.assertEqual(new, 1)
        self.assertIn("cftc_contract_market_code='067651' AND report_date_as_yyyy_mm_dd > '2026-12-01'", asked[0])
        self.assertEqual(len(asked), len(cot.MARKETS))
        self.assertEqual(store["status"]["status"], "ok")

    def test_a_failing_market_keeps_its_weeks(self):
        def get(url, params, **kw):
            return Reply([], 500) if "023651" in params["$where"] else Reply([])
        store = {"weeks": {"natgas": {"2026-12-01": [1, 1, 1, 1, 1]}}}
        cot.refresh(store, get=get, say=lambda *_: None)
        self.assertEqual(store["weeks"]["natgas"], {"2026-12-01": [1, 1, 1, 1, 1]})
        self.assertEqual(store["status"]["status"], "partly")
        self.assertIn("Natural gas", store["status"]["detail"])


class Summary(unittest.TestCase):
    def weeks(self, nets):
        start = date(2023, 1, 3)
        return {(start + timedelta(weeks=i)).isoformat(): [1000, 500 + n, 500, 10, 20] for i, n in enumerate(nets)}

    def test_net_share_change_and_percentile(self):
        s = cot.market_summary(self.weeks(list(range(100)) + [-50]), cot.DISAGG)
        g = s["groups"][0]
        self.assertEqual((g["net"], g["share"]), (-50, -5.0))
        self.assertEqual(s["change"], -50 - 99)
        self.assertEqual(s["pct"], 1)                 # lowest of 101 weeks: 1 of 101 at or below
        self.assertEqual((s["lo"], s["hi"], s["n"]), (-50, 99, 101))
        self.assertEqual(s["groups"][1]["net"], -10)

    def test_no_percentile_under_a_year(self):
        self.assertIsNone(cot.market_summary(self.weeks(range(30)), cot.DISAGG)["pct"])
        self.assertIsNone(cot.market_summary({}, cot.DISAGG))

    def test_page_data(self):
        from dashboard import site_data
        self.assertIsNone(site_data.positioning_summary({}))
        p = site_data.positioning_summary({"weeks": {"wti": self.weeks(range(60))}})
        self.assertEqual([m["key"] for m in p["markets"]], ["wti"])
        self.assertEqual(p["markets"][0]["groups"][0]["name"], "Managed Money")


if __name__ == "__main__":
    unittest.main()
