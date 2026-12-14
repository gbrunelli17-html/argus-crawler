"""The "Name the filing" game's clues (site_data.filing_snippets): real saved fields only, the form's name never
in a clue, kinds without detail skipped. Made-up data only."""
import unittest

from dashboard import site_data

ITEMS = {"2.02": ("Earnings results", False), "9.01": ("Financial statements and exhibits attached", False)}


def f(form, day, **kw):
    return {"ticker": "AAA", "form": form, "date": day, "link": f"{form}-link", **kw}


FILINGS = [
    f("4", "2026-09-05", insider={"owner": "Pat Doe", "role": "CFO", "txs": [{"label": "Sale", "shares": 100, "price": 50.0, "date": "2026-09-04", "owned_after": 900}]}),
    f("144", "2026-09-03", planned={"seller": "PAT DOE", "relationship": "Officer", "shares": 100, "value": 5000, "approx_date": "2026-09-04"}),
    f("8-K", "2026-08-01", items="2.02,9.01"),
    f("13G", "2026-07-01", stake={"owners": [{"name": "Big Fund", "pct": 6.1}]}),
    f("10-Q", "2026-08-02", numbers=[{"label": "Revenue", "now": 2e9, "now_start": "2026-04-01", "now_end": "2026-06-30", "before": 1.5e9}]),
    f("8-K", "2026-08-05", items=""),                  # no items: nothing to show, skipped
    f("10-K", "2026-02-20", numbers=[]),               # no dated revenue: skipped
]


class Snippets(unittest.TestCase):
    def setUp(self):
        self.out = site_data.filing_snippets(FILINGS, items=ITEMS)

    def test_one_per_filing_with_detail_newest_first(self):
        self.assertEqual([x["a"] for x in self.out], ["4", "144", "10-Q", "8-K", "13D/G"])

    def test_clues_come_from_the_record(self):
        by = {x["a"]: x for x in self.out}
        self.assertIn("Sale of 100 shares on 2026-09-04 at $50.00", by["4"]["clues"])
        self.assertEqual(by["8-K"]["clues"], ["Reports: Earnings results; Financial statements and exhibits attached"])
        self.assertIn("Says it holds 6.1% of the company's shares", by["13D/G"]["clues"])
        self.assertIn("Revenue from 2026-04-01 to 2026-06-30: $2.0B", by["10-Q"]["clues"])

    def test_the_answer_is_never_in_a_clue(self):
        names = ("Form 4", "Form 144", "8-K", "13D", "13G", "10-Q", "10-K", "Schedule")
        for x in self.out:
            for clue in x["clues"]:
                self.assertFalse(any(n in clue for n in names), clue)

    def test_at_most_per_form(self):
        many = [f("8-K", f"2026-08-{d:02d}", items="2.02") for d in range(1, 20)]
        self.assertEqual(len(site_data.filing_snippets(many, items=ITEMS, per_form=5)), 5)


if __name__ == "__main__":
    unittest.main()
