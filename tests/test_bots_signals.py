import unittest
from datetime import date, timedelta
from unittest.mock import patch

from paper.bots import first_buyer, shrinking_shares, dip_buyer, momentum


class Signals(unittest.TestCase):
    def setUp(self):
        dates = [date(2024, 1, 1) + timedelta(days=i) for i in range(420)]
        self.days = [d.isoformat() for d in dates if d.weekday() < 5]
        self.months = [i for i in range(126, 300) if self.days[i][:7] != self.days[i-1][:7]]
        self.rows = {t: {d: {"c": 100 + k*i} for i, d in enumerate(self.days)}
                     for k, t in enumerate("ABCDEFGH")}
        self.store = {"closes": self.rows}

    def findings(self, rule):
        return [dict(rule=rule, ticker=t, strength=s, public_at=self.days[0]+"T15:00:00-05:00",
                     numbers=[["Change", change]])
                for t, s, change in zip("ABC", ["low", "medium", "high"], ["-5.0%", "+5.0%", ""])]

    def test_first_buyer_any_strength(self):
        rows = self.findings("first_buy") + self.findings("other")
        self.assertEqual([o["ticker"] for o in first_buyer.signals(rows, {}, self.days)], list("ABC"))

    def test_shrinking_shares_only_falls(self):
        orders = shrinking_shares.signals(self.findings("share_count"), {}, self.days)
        self.assertEqual([o["ticker"] for o in orders], ["A"])

    def test_dip_buyer_only_falls(self):
        self.assertEqual(dip_buyer.signals(self.findings("market_extreme"), {}, self.days), [])
        self.assertTrue(dip_buyer.BOT["rules"][0].startswith("Not active"))

    def picks(self):
        with patch.object(momentum, "sectors", return_value={"Test": list("ABCDEFGH")}):
            return momentum.signals([], self.store, self.days)

    def test_momentum_monthly_top5(self):
        orders = self.picks()
        self.assertEqual(len(orders), 5 * len(self.months))
        for i in self.months:
            self.assertEqual({o["ticker"] for o in orders if o["public_at"][:10] == self.days[i]},
                             set("DEFGH"))
        i = self.months[0]
        self.rows["A"][self.days[i-21]]["c"] = 10000
        self.assertIn("A", [o["ticker"] for o in self.picks()[:5]])

    def test_momentum_no_lookahead(self):
        before = self.picks()[:5]
        for d in self.days[self.months[0]-20:]:
            self.rows["A"][d]["c"] = 100000
        self.assertEqual(before, self.picks()[:5])

    def test_momentum_needs_full_history(self):
        for offset in (126, 80, 1):
            d = self.days[self.months[0]-offset]
            row = self.rows["H"].pop(d)
            self.assertEqual({o["ticker"] for o in self.picks()[:5]}, set("CDEFG"))
            self.rows["H"][d] = row

    def test_orders_fill_after_public(self):
        orders = self.picks()
        for bot, rule in [(first_buyer, "first_buy"), (shrinking_shares, "share_count")]:
            orders += bot.signals(self.findings(rule), {}, self.days)
        for order in orders:
            self.assertGreater(order["fill_day"], order["public_at"][:10])
