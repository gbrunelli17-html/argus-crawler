"""The site's shell: motion rules for every canvas, the twinkle layer, the wordmark spider (text checks, no browser)."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = (ROOT / "dashboard" / "static" / "web.js").read_text()


class MotionTest(unittest.TestCase):
    def test_every_canvas_honours_motion_off_reduced_motion_and_still(self):
        # one place decides, asked each time (so the Settings switch works without a reload)
        self.assertIn("window.SETTINGS.motion === false", WEB)
        self.assertIn("prefers-reduced-motion: reduce", WEB)
        self.assertIn("reduce() ? 1 :", WEB)                     # spin draws finished webs when still
        self.assertNotIn("const REDUCE =", WEB)                  # no value frozen at load

    def test_twinkle_stops_when_hidden_and_when_still(self):
        tw = WEB[WEB.index("function twinkle"):]
        self.assertIn("document.hidden", tw)
        self.assertIn("visibilitychange", tw)
        self.assertIn("if (reduce())", tw)


class SpiderTest(unittest.TestCase):
    CRAWL = (ROOT / "dashboard" / "crawler.py").read_text()
    SITE = (ROOT / "dashboard" / "static" / "site.js").read_text()

    def test_starlight_is_the_default_and_the_classic_look_is_a_setting(self):
        self.assertIn("function drawStarlight", self.CRAWL)
        self.assertIn("spiderClassic", self.CRAWL)
        self.assertIn("let C = COLORS.starlight", self.CRAWL)
        from dashboard import themes
        self.assertIn("spiderClassic: false", (ROOT / "dashboard" / "settings.py").read_text())
        self.assertIn("starlight", themes.SPIDERS)

    def test_one_spider_moves_at_a_time(self):
        self.assertIn("const spider = {", WEB)
        self.assertIn('Web.spider.take("crawl")', self.CRAWL)          # Live crawl takes it whenever it's on screen
        for who in ("home", "map"):                                     # the others only walk when they hold it
            self.assertIn(f'Web.spider.take("{who}")', self.SITE)
            self.assertIn(f'Web.spider.give("{who}")', self.SITE)

    def test_crawl_stands_still_when_motion_is_off(self):
        self.assertIn("Web.reduce()", self.CRAWL)
        self.assertIn("if (!isStill()) stepLegs(dt);", self.CRAWL)


class ShellTest(unittest.TestCase):
    def test_one_twinkle_canvas_and_a_spider_wordmark(self):
        from dashboard import site
        self.assertEqual(site.TEMPLATE.count('id="twinkle"'), 1)
        mark = site.TEMPLATE[site.TEMPLATE.index('class="mark"'):site.TEMPLATE.index("</a>", site.TEMPLATE.index('class="mark"'))]
        self.assertIn("<ellipse", mark)                          # the spider's body
        self.assertEqual(mark.count("M12 "), 8)                  # eight legs


if __name__ == "__main__":
    unittest.main()
