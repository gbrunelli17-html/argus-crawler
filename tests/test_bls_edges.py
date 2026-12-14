"""Offline tests using made-up BLS rows."""
import unittest

from sources.bls import parse_series, yoy_latest


def payload(rows):
    return {"Results": {"series": [{"seriesID": "TEST", "data": rows}]}}


class ParseSeriesTest(unittest.TestCase):
    def test_only_monthly_rows(self):
        # M13 is the annual average. Q01 and S01 cover multiple months.
        rows = [
            {"year": "2025", "period": "M13", "value": "20"},
            {"year": "2025", "period": "Q01", "value": "21"},
            {"year": "2025", "period": "S01", "value": "22"},
            {"year": "2025", "period": "M12", "value": "23"},
        ]
        self.assertEqual(parse_series(payload(rows)), {"TEST": [["2025-12", 23.0]]})

    def test_skips_impossible_months(self):
        # M00 and M14 are not calendar months, so they must not become "2025-00" or "2025-14".
        rows = [
            {"year": "2025", "period": "M00", "value": "1"},
            {"year": "2025", "period": "M14", "value": "2"},
            {"year": "2025", "period": "M07", "value": "3"},
        ]
        self.assertEqual(parse_series(payload(rows)), {"TEST": [["2025-07", 3.0]]})

    def test_bad_rows_leave_good_rows_intact(self):
        rows = [
            {"year": "2025", "period": "M01", "value": "10"},
            {"year": "bad", "period": "M02", "value": "11"},
            {"period": "M03", "value": "12"},
            {"year": "2025", "period": "M04", "value": "-"},
            {"year": "2025", "period": "M05"},
            {"year": "2025", "period": "M06", "value": "15"},
        ]
        self.assertEqual(parse_series(payload(rows)),
                         {"TEST": [["2025-01", 10.0], ["2025-06", 15.0]]})

    def test_oldest_first(self):
        rows = [
            {"year": "2026", "period": "M02", "value": "3"},
            {"year": "2026", "period": "M01", "value": "2"},
            {"year": "2025", "period": "M12", "value": "1"},
        ]
        self.assertEqual(parse_series(payload(rows))["TEST"],
                         [["2025-12", 1.0], ["2026-01", 2.0], ["2026-02", 3.0]])

    def test_empty_payloads(self):
        self.assertEqual(parse_series(None), {})
        self.assertEqual(parse_series({}), {})

    def test_omits_series_without_usable_rows(self):
        rows = [{"year": "2025", "period": "M01", "value": "-"}]
        self.assertNotIn("TEST", parse_series(payload(rows)))


class YoyLatestTest(unittest.TestCase):
    def test_empty_list(self):
        self.assertIsNone(yoy_latest([]))

    def test_requires_exact_month(self):
        # Neither neighboring month can stand in for March 2025.
        points = [["2025-02", 10], ["2025-04", 12], ["2026-03", 15]]
        self.assertIsNone(yoy_latest(points)["yoy"])

    def test_zero_prior_value(self):
        self.assertIsNone(yoy_latest([["2025-03", 0], ["2026-03", 15]])["yoy"])

    def test_rounds_to_two_decimals(self):
        # (16 - 15) / 15 * 100 = 6.666...%, which rounds to 6.67%.
        points = [["2025-03", 15], ["2026-02", 14], ["2026-03", 16]]
        self.assertEqual(yoy_latest(points)["yoy"], 6.67)


if __name__ == "__main__":
    unittest.main()
