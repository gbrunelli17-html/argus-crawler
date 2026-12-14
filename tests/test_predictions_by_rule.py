"""predictions.by_rule: each written rule's logged calls and how they came out (made-up data only)."""
import unittest

import predictions as p


def row(ticker, call, reasons, basis="2026-12-01", close=100.0):
    return {"ticker": ticker, "basis_day": basis, "basis_close": close, "call": call, "horizons": [1, 5],
            "reasons": [{"rule": r} for r in reasons]}


def prices(ticker, closes):
    """Back-to-back saved days from 2026-12-01: each day's previous close (pc) is the day before's close."""
    days, prev = {}, None
    for i, c in enumerate(closes):
        days[f"2026-12-{i + 1:02d}"] = {"c": c, **({"pc": prev} if prev is not None else {})}
        prev = c
    return {"closes": {ticker: days}}


class ByRule(unittest.TestCase):
    def test_every_rule_listed_even_without_calls(self):
        out = p.by_rule([], {})
        self.assertEqual(set(out), set(p.RULES))
        self.assertEqual(out["large_sale"]["calls"], 0)
        self.assertTrue(out["large_sale"]["guess"].startswith("down"))

    def test_right_wrong_and_waiting_at_five_days(self):
        px = prices("AAA", [100, 99, 98, 97, 96, 95])                     # down five days after the basis
        rows = [row("AAA", "down", ["large_sale", "margins"]),          # right, for both rules
                row("AAA", "up", ["first_buy"]),                        # wrong
                row("AAA", "down", ["large_sale"], basis="2026-12-04")]  # not five days on yet
        out = p.by_rule(rows, px)
        self.assertEqual((out["large_sale"]["calls"], out["large_sale"]["right"], out["large_sale"]["waiting"]), (2, 1, 1))
        self.assertEqual(out["margins"]["right"], 1)
        self.assertEqual(out["first_buy"]["wrong"], 1)

    def test_no_clear_signal_is_not_a_call(self):
        out = p.by_rule([row("AAA", "no clear signal", ["large_sale", "first_buy"])], {})
        self.assertEqual(out["large_sale"]["calls"], 0)


if __name__ == "__main__":
    unittest.main()
