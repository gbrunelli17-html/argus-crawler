"""sources/schedules.py: official release calendars, copied as published (made-up windows, the real tables)."""
import unittest
from datetime import date

from sources import schedules


class EiaTest(unittest.TestCase):
    def test_wednesdays_at_10_30_except_the_listed_shifts(self):
        ev = schedules.eia(date(2027, 1, 11), date(2027, 1, 24))
        petro = [(e["d"], e["time"]) for e in ev if e["what"].startswith("Weekly Petroleum")]
        # Jan 13 is a normal Wednesday; the week of Martin Luther King Jr. Day moves to Thursday Jan 21 at noon
        self.assertEqual(petro, [("2027-01-13", "10:30"), ("2027-01-21", "12:00")])

    def test_gas_storage_thursdays_and_its_own_shifts(self):
        ev = schedules.eia(date(2027, 11, 8), date(2027, 11, 28))
        gas = [(e["d"], e["time"]) for e in ev if e["what"].startswith("Weekly Natural Gas")]
        self.assertEqual(gas, [("2027-11-10", "12:00"), ("2027-11-18", "10:30"), ("2027-11-24", "12:00")])

    def test_nothing_outside_the_published_range(self):
        self.assertEqual(schedules.eia(date(2030, 1, 1), date(2030, 2, 1)), [])   # rule not published that far


class FedAndFinraTest(unittest.TestCase):
    def test_fomc_decision_on_the_last_day(self):
        ev = schedules.fomc(date(2027, 3, 1), date(2027, 3, 31))
        self.assertEqual(len(ev), 1)
        self.assertEqual(ev[0]["d"], "2027-03-17")
        self.assertIn("Mar 16–17", ev[0]["what"])
        self.assertIn("projections", ev[0]["note"])
        self.assertIsNone(ev[0]["time"])          # the Fed's calendar page doesn't give a time

    def test_finra_publication_dates(self):
        ev = schedules.finra(date(2026, 12, 20), date(2027, 1, 15))
        self.assertEqual([e["d"] for e in ev], ["2026-12-24", "2027-01-12"])
        self.assertIn("Dec 15", ev[0]["what"])

    def test_events_sorted_and_finra_only_when_asked(self):
        pub = schedules.events(date(2026, 12, 12), date(2027, 2, 6), private=False)
        self.assertFalse(any(e["kind"] == "finra" for e in pub))
        self.assertEqual([e["d"] for e in pub], sorted(e["d"] for e in pub))
        self.assertTrue(any(e["kind"] == "finra" for e in schedules.events(date(2026, 12, 12), date(2027, 2, 6), private=True)))


if __name__ == "__main__":
    unittest.main()
