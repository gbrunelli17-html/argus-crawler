"""Company tabs, research groups and old-address redirects (dashboard/static/routes.js), run in node.
Skipped if node isn't installed."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROUTES = Path(__file__).resolve().parent.parent / "dashboard" / "static" / "routes.js"


@unittest.skipUnless(shutil.which("node"), "node isn't installed")
class RoutesTest(unittest.TestCase):
    def run_js(self, expr):
        code = f"const Routes = require({json.dumps(str(ROUTES))}); console.log(JSON.stringify({expr}));"
        return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)

    def test_company_tabs_private(self):
        tabs = self.run_js("Routes.companyTabs(true)")
        expected = [
            ["overview", "Overview"],
            ["income", "Income"],
            ["balance", "Balance and cash"],
            ["peers", "Against its peers"],
            ["risk", "Price and risk"],
            ["insiders", "Insiders"],
            ["owners", "Funds"],
            ["shorts", "Short selling"],
            ["findings", "Findings"],
            ["news", "News"],
            ["filings", "Filings"],
            ["paper", "Paper (simulated)"],
            ["ahead", "Ahead"],
            ["memo", "Memo"],
        ]
        self.assertEqual(tabs, expected)
        self.assertEqual(len(tabs), 14)

    def test_company_tabs_public(self):
        tabs = self.run_js("Routes.companyTabs(false)")
        keys = [k for k, _ in tabs]
        self.assertEqual(len(tabs), 11)
        self.assertNotIn("risk", keys)
        self.assertNotIn("shorts", keys)
        self.assertNotIn("paper", keys)
        self.assertEqual(keys, [
            "overview", "income", "balance", "peers", "insiders",
            "owners", "findings", "news", "filings", "ahead", "memo",
        ])

    def test_redirects(self):
        cases = [
            ("#study", "#research/past/study"),
            ("#study/20", "#research/past/study/20"),
            ("#backtest", "#research/past/backtest"),
            ("#backtest/60", "#research/past/backtest/60"),
            ("#sim/replay", "#research/past/replay"),
            ("#sim/paper", "#research/live/paper"),
            ("#league", "#research/live/predictions"),
        ]
        for old, new in cases:
            with self.subTest(old=old):
                self.assertEqual(self.run_js(f"Routes.redirect({json.dumps(old)})"), new)

    def test_redirect_ignores_others(self):
        for h in ("#company/NVDA", "#research", "#research/past/study", "#lab/dcf", "", "#study2"):
            with self.subTest(hash=h):
                self.assertIsNone(self.run_js(f"Routes.redirect({json.dumps(h)})"))

    def test_groups_cover_inner(self):
        data = self.run_js("{ groups: Routes.GROUPS, inner: Routes.INNER }")
        groups, inner = data["groups"], data["inner"]
        self.assertFalse(groups["past"]["private"])
        self.assertTrue(groups["live"]["private"])
        self.assertIn(["arena", "Arena"], groups["live"]["subs"])
        self.assertEqual(inner["arena"], "sim/arena")
        for g in groups.values():
            for key, _label in g["subs"]:
                self.assertIn(key, inner)


if __name__ == "__main__":
    unittest.main()
