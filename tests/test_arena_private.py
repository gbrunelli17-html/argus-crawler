"""The simulated Bot Arena stays on the private page: site_data adds it only when public is False, and
check_public.py refuses a public page that carries it. Made-up text only."""
import re
import unittest
from pathlib import Path

import check_public

ROOT = Path(__file__).resolve().parent.parent


class ArenaPrivateTest(unittest.TestCase):
    def test_public_check_catches_arena(self):
        # what the private page's data looks like when the Arena is in it
        sample = 'var siteData = {"arena":{"bots":[{"id":"spy_hold","results_seen":false}]}};'
        caught = [why for pat, why in check_public.NEVER if re.search(pat, sample, re.I)]
        self.assertIn("the simulated Bot Arena (private page only)", caught)

    def test_site_data_adds_arena_only_when_private(self):
        src = (ROOT / "dashboard" / "site_data.py").read_text()
        build = src[src.index("def build("):]
        private_block = build[build.index("    if not public:\n        data[\"names\"]"):build.index("    return data")]
        self.assertIn('data["arena"]', private_block)
        self.assertEqual(build.count('data["arena"]'), 1)   # nowhere else in build()


if __name__ == "__main__":
    unittest.main()
