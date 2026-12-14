"""Check that BLS macro sparklines stick to the dashboard's fixed data palette."""

from pathlib import Path
import re
import unittest

# Path to the dashboard script, found relative to this test file so it works
# from any working directory and needs no network access.
SITE_JS = Path(__file__).resolve().parent.parent / "dashboard" / "static" / "site.js"

# The four allowed data hues: up/buys teal, down/sales coral, highlight amber,
# and slate (--muted) for everything else.
ALLOWED_COLORS = {"#2bb3a3", "#f0703c", "#fbbf24", "#94a3b8"}


class TestMacroPalette(unittest.TestCase):
    def test_bls_macro_sparklines_use_allowed_palette(self):
        # Read site.js as plain text and pick out the BLS sparkline lines.
        lines = [
            line
            for line in SITE_JS.read_text(encoding="utf-8").splitlines()
            if "macroSpark(D.bls.series" in line
        ]
        # Fail loudly if the calls ever move or get renamed so this test stays honest.
        self.assertTrue(lines, "Expected at least one macroSpark(D.bls.series call in site.js")

        for line in lines:
            colors = re.findall(r"#[0-9a-fA-F]{3,6}\b", line)
            self.assertTrue(colors, f"Expected a hex colour on line: {line.strip()}")
            for color in colors:
                self.assertIn(
                    color.lower(),
                    ALLOWED_COLORS,
                    f"Off-palette colour {color} found on line: {line.strip()}",
                )


if __name__ == "__main__":
    unittest.main()
