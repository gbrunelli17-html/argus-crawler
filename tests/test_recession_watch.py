"""Recession watch and FRED's release calendar: made-up FRED answers, no internet, nothing saved."""
import json
import os
import tempfile
import unittest
from unittest import mock

from sources import macro


class Answer:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        pass

    def json(self):
        return self.data


def fake_get(url, params, timeout):
    if url.endswith("/series"):
        return Answer({"seriess": [{"notes": "Plain notes."}]})
    if params.get("sort_order") == "desc":
        return Answer({"observations": [{"date": "2026-12-11", "value": "0.51"}]})
    return Answer({"observations": [{"date": "2026-09-01", "value": "-1.0"}, {"date": "2026-10-01", "value": "."},
                                    {"date": "2026-11-01", "value": "1.0"}]})


class StandingTest(unittest.TestCase):
    def test_rank_among_its_own_months(self):
        s = macro.standing([["2026-01", 1.0], ["2026-02", 2.0], ["2026-03", 3.0], ["2026-04", 4.0]], 2.5)
        self.assertEqual(s["rank"], .5)
        self.assertEqual((s["low"], s["high"], s["median"], s["months"], s["since"]), (1.0, 4.0, 2.5, 4, "2026-01"))

    def test_no_history_no_standing(self):
        self.assertIsNone(macro.standing([], 1.0))
        self.assertIsNone(macro.standing([["2026-01", 1.0]], None))


class FetchTest(unittest.TestCase):
    def run_fetch(self):
        with mock.patch.dict(os.environ, {"FRED_API_KEY": "k" * 32}), mock.patch.object(macro.requests, "get", side_effect=fake_get) as g:
            return macro.fetch_recession(say=lambda *_: None), g

    def test_four_series_with_latest_and_monthly_history(self):
        out, g = self.run_fetch()
        self.assertEqual(out["status"], "ok")
        self.assertEqual(set(out["series"]), {"T10Y3M", "SAHMREALTIME", "ICSA", "UNRATE"})
        s = out["series"]["T10Y3M"]
        self.assertEqual(s["latest"], ["2026-12-11", 0.51])
        self.assertEqual(s["history"], [["2026-09", -1.0], ["2026-11", 1.0]])   # "." (missing) left out
        # the newest month is what's ranked, not the single newest day
        self.assertEqual(s["month"], ["2026-11", 1.0])
        self.assertEqual(s["standing"]["rank"], 1.0)
        # daily and weekly series are averaged by FRED into months; monthly ones are asked as they are
        monthly_asks = [c.kwargs["params"] if "params" in c.kwargs else c.args[1] for c in g.call_args_list]
        asked = {p["series_id"]: p for p in monthly_asks if "observation_start" in p}
        self.assertEqual(asked["T10Y3M"]["frequency"], "m")
        self.assertNotIn("frequency", asked["UNRATE"])

    def test_copyrighted_series_are_skipped(self):
        def copyrighted(url, params, timeout):
            return Answer({"seriess": [{"notes": "Copyright, 2026, Someone."}]}) if url.endswith("/series") else fake_get(url, params, timeout)
        with mock.patch.dict(os.environ, {"FRED_API_KEY": "k" * 32}), mock.patch.object(macro.requests, "get", side_effect=copyrighted):
            out = macro.fetch_recession(say=lambda *_: None)
        self.assertEqual((out["status"], out["series"]), ("failed", {}))

    def test_no_key_asks_nothing(self):
        with mock.patch.dict(os.environ, {"FRED_API_KEY": ""}), mock.patch.object(macro.requests, "get") as g:
            self.assertEqual(macro.fetch_recession()["status"], "no key")
            self.assertEqual(macro.fetch_release_dates("2026-12-12", "2027-02-06")["status"], "no key")
        g.assert_not_called()

    def test_nothing_is_written_and_the_key_stays_out(self):
        with tempfile.TemporaryDirectory() as d:
            here = os.getcwd(); os.chdir(d)
            try:
                out, _ = self.run_fetch()
            finally:
                os.chdir(here)
            self.assertEqual(os.listdir(d), [])
        self.assertNotIn("k" * 32, json.dumps(out))


class ReleasesTest(unittest.TestCase):
    def test_only_chosen_releases_once_each_in_date_order(self):
        rows = macro.release_rows({"release_dates": [
            {"release_id": 180, "release_name": "Unemployment Insurance Weekly Claims Report", "date": "2026-12-17"},
            {"release_id": 441, "release_name": "Coinbase Cryptocurrencies", "date": "2026-12-12"},
            {"release_id": 53, "release_name": "Gross Domestic Product", "date": "2026-12-23"},
            {"release_id": 180, "release_name": "Unemployment Insurance Weekly Claims Report", "date": "2026-12-17"},
            {"release_id": 46, "release_name": "Producer Price Index", "date": "2026-12-15"}]})
        self.assertEqual([(r["date"], r["id"]) for r in rows], [("2026-12-15", 46), ("2026-12-17", 180), ("2026-12-23", 53)])
        self.assertEqual(rows[1]["name"], "Weekly jobless claims")


if __name__ == "__main__":
    unittest.main()
