"""The data behind the ready-made workflows (Research → Workflows): report dates, findings made from a report,
insider trades by month, and the fed funds rate's direction by month. Made-up data only."""
import unittest
from datetime import date

from dashboard import site_data
from sources import macro


def filing(t, form, day, acc, txs=None):
    f = {"ticker": t, "form": form, "date": day, "accession": acc}
    if txs is not None:
        f["insider"] = {"txs": txs}
    return f


def tx(code, day, value):
    return {"code": code, "date": day, "value": value}


class ReportDates(unittest.TestCase):
    def test_reports_only_oldest_first_amendments_left_out(self):
        fs = [filing("AAA", "10-Q", "2026-08-01", "1"), filing("AAA", "10-K", "2026-02-20", "2"),
              filing("AAA", "10-Q/A", "2026-08-09", "3"), filing("AAA", "8-K", "2026-07-30", "4"),
              filing("BBB", "10-Q", "2026-11-03", "5")]
        self.assertEqual(site_data.report_dates(fs), {"AAA": [["2026-02-20", "10-K"], ["2026-08-01", "10-Q"]],
                                                     "BBB": [["2026-11-03", "10-Q"]]})

    def test_same_report_saved_twice_counts_once(self):
        fs = [filing("AAA", "10-Q", "2026-08-01", "1"), filing("AAA", "10-Q", "2026-08-01", "1")]
        self.assertEqual(site_data.report_dates(fs), {"AAA": [["2026-08-01", "10-Q"]]})


class MadeFromReport(unittest.TestCase):
    def test_findings_linking_into_a_report_are_marked(self):
        fs = [filing("AAA", "10-Q", "2026-08-01", "0000000001-26-000005"), filing("AAA", "8-K", "2026-08-02", "0000000001-26-000006")]
        base = {"ticker": "AAA", "date": "2026-08-01", "strength": "low"}
        found = [{**base, "rule": "margins", "link": "https://www.sec.gov/Archives/edgar/data/1/000000000126000005/a.htm"},
                 {**base, "rule": "large_sale", "link": "https://www.sec.gov/Archives/edgar/data/1/000000000126000006/"}]
        rows = site_data.findings_list(found, fs)
        self.assertEqual(rows[0].get("rep"), 1)
        self.assertNotIn("rep", rows[1])

    def test_no_filings_marks_nothing(self):
        rows = site_data.findings_list([{"ticker": "AAA", "date": "2026-08-01", "strength": "low", "rule": "margins", "link": "x"}])
        self.assertNotIn("rep", rows[0])


class InsiderMonths(unittest.TestCase):
    def test_sales_and_buys_by_month_each_filing_once(self):
        history = {"filings": {"A-1": filing("AAA", "4", "2026-06-02", "A-1", [tx("S", "2026-06-01", 1000), tx("M", "2026-06-01", 50)])}}
        saved = [filing("AAA", "4", "2026-06-02", "A-1", [tx("S", "2026-06-01", 1000)]),   # the same filing again
                 filing("AAA", "4", "2026-07-03", "A-2", [tx("P", "2026-07-02", 400), tx("S", "2026-07-02", -250)])]
        got = site_data.insider_months(history, saved, date(2026, 8, 15))
        self.assertEqual(got["months"], [["2026-06", 1000, 0, 1, 0], ["2026-07", 250, 400, 1, 1]])

    def test_the_month_still_running_is_left_out(self):
        saved = [filing("AAA", "4", "2026-08-03", "A-3", [tx("S", "2026-08-02", 900)])]
        self.assertEqual(site_data.insider_months(None, saved, date(2026, 8, 15))["months"], [])

    def test_trades_without_a_value_are_skipped(self):
        saved = [filing("AAA", "4", "2026-07-03", "A-4", [tx("S", "2026-07-02", None), tx("S", "", 10)])]
        self.assertEqual(site_data.insider_months({}, saved, date(2026, 8, 15))["months"], [])

    def test_months_start_with_the_data_sets_first_quarter(self):
        history = {"quarters": ["2023q4", "2024q1"], "filings": {"A-5": filing("AAA", "4", "2023-09-02", "A-5", [tx("S", "2023-09-01", 70)]),
                                                                "A-6": filing("AAA", "4", "2023-10-02", "A-6", [tx("S", "2023-10-01", 80)])}}
        got = site_data.insider_months(history, [], date(2024, 3, 1))
        self.assertEqual(got["from"], "2023-10")
        self.assertEqual(got["months"], [["2023-10", 80, 0, 1, 0]])

    def test_a_price_hundreds_of_times_too_high_is_left_out_and_listed(self):
        def sale(acc, px, shares=10):
            return filing("AAA", "4", "2026-07-03", acc, [{"code": "S", "date": "2026-07-02", "price": px, "value": px * shares}])
        saved = [sale("B-1", 1000), sale("B-2", 1010), sale("B-3", 990), sale("B-4", 1_000_000), sale("B-5", 90)]
        got = site_data.insider_months({}, saved, date(2026, 8, 15))
        self.assertEqual(got["months"], [["2026-07", 30900, 0, 4, 0]])   # the low price stays: a split makes those real
        self.assertEqual([x["price"] for x in got["left_out"]], [1_000_000])


class RateDirection(unittest.TestCase):
    def test_rising_falling_steady_and_first_month_left_out(self):
        pts = [("2024-07-01", 5.33), ("2024-08-01", 5.33), ("2024-09-01", 5.13), ("2024-10-01", 4.83),
               ("2024-11-01", 4.86), ("2024-12-01", 5.0)]
        self.assertEqual(macro.rate_regimes(pts), [["2024-08", 5.33, "steady"], ["2024-09", 5.13, "falling"],
                                                   ["2024-10", 4.83, "falling"], ["2024-11", 4.86, "steady"],
                                                   ["2024-12", 5.0, "rising"]])

    def test_nothing_to_compare(self):
        self.assertEqual(macro.rate_regimes([("2024-07-01", 5.33)]), [])
        self.assertEqual(macro.rate_regimes([]), [])

    def test_no_key_asks_nothing(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"FRED_API_KEY": ""}), mock.patch.object(macro, "_get") as get:
            self.assertEqual(macro.fetch_rates(say=lambda m: None)["status"], "no key")
            get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
