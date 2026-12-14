"""Cortex counts findings by their rule. The page's findings carry the rule
under "rule" (see dashboard/site_data.py), so any filter on a one-letter "r"
field would silently count nothing (this made the Convergence card show 0)."""
import re
import unittest
from pathlib import Path

SITE_JS = Path(__file__).resolve().parent.parent / "dashboard" / "static" / "site.js"


class CortexCountsTest(unittest.TestCase):
    def test_findings_are_filtered_by_rule_not_r(self):
        js = SITE_JS.read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"\bf\.r\s*===", js), [], "findings have no 'r' field; use f.rule")
        self.assertIn('f.rule === "convergence"', js)


if __name__ == "__main__":
    unittest.main()
