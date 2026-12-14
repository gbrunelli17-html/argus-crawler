"""The Coverage page's cards (dashboard/site_data.coverage_cards): span, refresh, count and one real row per
dataset; FINRA and prices on the private copy only. Made-up data only."""
import unittest

from dashboard import site_data


def filings():
    return [
        {"ticker": "AAA", "form": "10-Q", "date": "2026-08-01", "period": "2026-06-30", "link": "q-link"},
        {"ticker": "AAA", "form": "10-K", "date": "2026-02-20", "period": "2025-12-31", "link": "k-link"},
        {"ticker": "AAA", "form": "8-K", "date": "2026-09-03", "items": "2.02", "link": "8k-link"},
        {"ticker": "BBB", "form": "4", "date": "2026-09-05", "link": "f4-link",
         "insider": {"owner": "Pat Doe", "role": "CFO", "txs": [{"code": "S", "date": "2026-09-04", "shares": 100, "price": 50.0}]}},
        {"ticker": "BBB", "form": "4", "date": "2026-09-06", "link": "gift-link",   # a gift only: not a sample
         "insider": {"owner": "Sam Roe", "txs": [{"code": "G", "date": "2026-09-05", "shares": 10}]}},
        {"ticker": "BBB", "form": "4", "date": "0025-07-25", "link": "typo-link", "insider": {"txs": []}},   # a mistyped year
    ]


OUTSIDE = {"shorts": {"days": {"2026-09-04": {"AAA": {"short": 10, "total": 40}}}},
           "short_interest": {"dates": {"2026-08-29": {"AAA": {"short": 500, "days_to_cover": 1.5}}}}}
PRICES = {"closes": {"SPY": {"2026-09-03": {"c": 600.0}, "2026-09-04": {"c": 601.5}}}}


def by_name(cards):
    return {c["name"]: c for c in cards}


class CoverageCards(unittest.TestCase):
    def test_each_card_has_a_span_and_one_real_row(self):
        c = by_name(site_data.coverage_cards(filings(), {}, {}, public=True))
        rep = c["Quarterly and yearly reports"]
        self.assertEqual((rep["first"], rep["last"]), ("2026-02-20", "2026-08-01"))
        self.assertIn("AAA 10-Q", rep["sample"])
        self.assertEqual(rep["link"], "q-link")
        self.assertEqual(rep["every"], "Each check")
        self.assertIn("items 2.02", c["Event reports"]["sample"])

    def test_the_insider_sample_is_a_buy_or_sale_never_a_gift(self):
        c = by_name(site_data.coverage_cards(filings(), {}, {}, public=True))["Insider trades"]
        self.assertIn("Pat Doe (CFO) sold 100 shares at $50.00", c["sample"])
        self.assertEqual(c["link"], "f4-link")

    def test_mistyped_years_dont_stretch_the_span(self):
        c = by_name(site_data.coverage_cards(filings(), {}, {}, public=True))["Insider trades"]
        self.assertEqual(c["first"], "2026-09-05")

    def test_nothing_saved_means_no_sample(self):
        c = by_name(site_data.coverage_cards([], {}, {}, public=True))
        self.assertIsNone(c["Event reports"]["sample"])
        self.assertIsNone(c["Event reports"]["first"])

    def test_finra_and_prices_only_on_the_private_copy(self):
        public = by_name(site_data.coverage_cards(filings(), {}, OUTSIDE, public=True, prices=PRICES))
        for name in ("Short volume", "Short interest", "Daily prices"):
            self.assertNotIn(name, public)
        private = by_name(site_data.coverage_cards(filings(), {}, OUTSIDE, public=False, prices=PRICES))
        self.assertTrue(private["Short volume"]["private"])
        self.assertIn("10 of 40", private["Short volume"]["sample"])
        self.assertIn("SPY closed at $601.50 on 2026-09-04", private["Daily prices"]["sample"])

    def test_no_fred_card(self):
        names = [c["name"] for c in site_data.coverage_cards(filings(), {}, OUTSIDE, public=False, prices=PRICES)]
        self.assertFalse(any("FRED" in n or "Economy" in n for n in names))


if __name__ == "__main__":
    unittest.main()
