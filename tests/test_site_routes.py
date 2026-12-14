"""Checks on dashboard/static/site.js routing, hubs and research groups."""
import re
import unittest
from pathlib import Path

SITE_JS = Path(__file__).resolve().parent.parent / "dashboard" / "static" / "site.js"


def _block(text, start_pat, end_pat):
    m = re.search(start_pat + r"(.*?)" + end_pat, text, re.S)
    return m.group(1) if m else ""


class SiteRoutesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = SITE_JS.read_text(encoding="utf-8")

    def test_router_redirects_old_addresses(self):
        route_fn = _block(self.js, r"function route\(\)\s*\{", r"\n\}")
        self.assertIn("Routes.redirect(", route_fn)
        self.assertIn("history.replaceState", route_fn)

    def test_research_hub_lists_groups(self):
        hub = _block(self.js, r"research:\s*\{", r"\n  data:")
        self.assertIn("#research/past", hub)
        self.assertIn("#research/live", hub)
        # #research/live must only appear behind PRIVATE so the public copy hides it
        self.assertRegex(hub, r"PRIVATE\s*\?[^\n]*#research/live")

    def test_tools_hub_has_no_research_pages(self):
        hub = _block(self.js, r"tools:\s*\{", r"\n\};")
        for old in ("#backtest", "#sim/paper", "#sim/replay", "#league"):
            self.assertNotIn(old, hub)

    def test_site_tabs_use_routes(self):
        self.assertIn("Routes.companyTabs(PRIVATE)", self.js)
        self.assertIn("function filingsTab", self.js)
        self.assertIn("function paperTab", self.js)

    def test_missing_block_says_so(self):
        fn = _block(self.js, r"function filingsTab\(", r"\n\}")
        self.assertIn("No filings saved", fn)

    def test_arena_page_and_hub_copy(self):
        hub = _block(self.js, r"research:\s*\{", r"\n  data:")
        self.assertIn("Paper account, predictions and the Bot Arena", hub)
        self.assertIn('page("sim/arena"', self.js)
        arena_code = _block(self.js, r"function arenaMountWeb\(", r"\nfunction arenaBotSection\(")
        self.assertTrue(arena_code)
        self.assertNotIn("Web.spider", arena_code)


if __name__ == "__main__":
    unittest.main()
