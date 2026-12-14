"""The Live crawl's number chip flies from the document to the report. The crawl
keeps reading while its block is hidden, and hidden things measure 0 by 0 at the
top-left corner, so without a guard a chip (once "$2.70") flashed over other pages."""
import unittest
from pathlib import Path

CRAWLER = Path(__file__).resolve().parent.parent / "dashboard" / "crawler.py"


class CrawlerFlyTest(unittest.TestCase):
    def test_fly_skips_when_either_end_is_hidden(self):
        src = CRAWLER.read_text(encoding="utf-8")
        fly = src[src.index("function fly(t)"):]
        guard = fly.index("if (!from.width || !to.width) { addRow(t); return; }")
        self.assertLess(guard, fly.index('chip.className = "chip-fly"'), "check before making the chip")


if __name__ == "__main__":
    unittest.main()
