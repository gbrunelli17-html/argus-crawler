"""Ask the crawler (dashboard/static/ask.js), run in node with made-up companies and findings.
Skipped if node isn't installed."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ASK = Path(__file__).resolve().parent.parent / "dashboard" / "static" / "ask.js"
CTX = {"today": "2026-12-12",
       "cos": [{"t": "JPM", "name": "JPMorgan Chase & Co", "sector": "Banks"}, {"t": "AAPL", "name": "Apple Inc.", "sector": "Big tech"},
               {"t": "XOM", "name": "Exxon Mobil Corp", "sector": "Energy"}, {"t": "C", "name": "Citigroup Inc", "sector": "Banks"}],
       "sectors": ["Big tech", "Banks", "Energy", "Chips & AI"],
       "rules": [{"rule": "large_sale", "title": "Unusually large insider sale", "kind": "Insider trades"},
                 {"rule": "first_buy", "title": "First insider buy", "kind": "Insider trades"},
                 {"rule": "margins", "title": "Margin below a year earlier", "kind": "Financials"},
                 {"rule": "debt_vs_cash", "title": "Debt up, cash down", "kind": "Financials"},
                 {"rule": "risk_factor_changes", "title": "Risk factors changed", "kind": "Filing text"}]}
DATA = {"cos": CTX["cos"],
        "findings": [{"t": "JPM", "rule": "large_sale", "s": "high", "d": "2026-12-05"},
                     {"t": "C", "rule": "margins", "s": "medium", "d": "2026-11-20"},
                     {"t": "AAPL", "rule": "first_buy", "s": "high", "d": "2026-12-10"},
                     {"t": "XOM", "rule": "risk_factor_changes", "s": "low", "d": "2026-10-01"}],
        "trades": {"JPM": [{"d": "2026-12-04", "buy": 0, "v": 25_000_000}, {"d": "2026-12-03", "buy": 0, "v": 2_000_000}],
                   "AAPL": [{"d": "2026-12-09", "buy": 1, "v": 400_000}]}}


@unittest.skipUnless(shutil.which("node"), "node isn't installed")
class AskTest(unittest.TestCase):
    def ask(self, text):
        code = (f"const Ask = require({json.dumps(str(ASK))}); const p = Ask.parse({json.dumps(text)}, {json.dumps(CTX)});"
                f"const r = Ask.run(p.f, {json.dumps(DATA)}); console.log(JSON.stringify({{...p, n: r.findings.map(x => x.t), tr: r.trades.map(x => x.t + ':' + x.v)}}));")
        return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)

    def test_sector_strength_and_month(self):
        a = self.ask("high strength findings in banks this month")
        self.assertEqual(a["f"]["sectors"], ["Banks"])
        self.assertEqual(a["f"]["strength"], ["high"])
        self.assertEqual((a["f"]["from"], a["f"]["to"]), ("2026-12-01", "2026-12-12"))
        self.assertEqual(a["n"], ["JPM"])
        self.assertIn(["sector", "Banks"], a["chips"])
        self.assertEqual(a["ignored"], ["strength"])                # said back, not silently dropped

    def test_money_and_side_select_trades(self):
        a = self.ask("insider sales over $10M in the last 30 days")
        self.assertEqual(a["f"]["side"], "sell")
        self.assertEqual(a["f"]["minUsd"], 10_000_000)
        self.assertEqual(a["f"]["from"], "2026-11-13")
        self.assertEqual(a["tr"], ["JPM:25000000"])
        self.assertEqual(a["n"], ["JPM"])                            # the sale finding, not AAPL's first buy

    def test_company_by_ticker_and_by_name(self):
        self.assertEqual(self.ask("what about AAPL")["f"]["tickers"], ["AAPL"])
        self.assertEqual(self.ask("anything on apple since Dec 1")["f"]["tickers"], ["AAPL"])
        self.assertEqual(self.ask("anything on apple since Dec 1")["f"]["from"], "2026-12-01")
        # a lower-case word that happens to be a ticker ("c") isn't taken for Citigroup
        self.assertEqual(self.ask("debt in c sector")["f"]["tickers"], [])

    def test_kinds_and_other_sector_words(self):
        a = self.ask("accounting problems at oil companies")
        self.assertEqual(a["f"]["rules"], ["margins", "debt_vs_cash"])
        self.assertEqual(a["f"]["sectors"], ["Energy"])
        self.assertEqual(a["ignored"], ["problems"])

    def test_in_a_month_and_since_last_year(self):
        a = self.ask("risk factors in october")
        self.assertEqual((a["f"]["from"], a["f"]["to"]), ("2026-10-01", "2026-10-31"))
        self.assertEqual(a["n"], ["XOM"])
        self.assertEqual(self.ask("since march")["f"]["from"], "2026-03-01")
        self.assertEqual(self.ask("since 2026-11-15")["f"]["from"], "2026-11-15")

    def test_a_kind_this_copy_doesnt_have_says_so(self):
        a = self.ask("shorts")
        self.assertIn(["kind", "short selling data (none on this copy)"], a["chips"])
        self.assertEqual(a["f"]["rules"], [])

    def test_nothing_understood(self):
        a = self.ask("hello there friend")
        self.assertEqual(a["chips"], [])
        self.assertEqual(a["ignored"], ["hello", "friend"])


if __name__ == "__main__":
    unittest.main()
