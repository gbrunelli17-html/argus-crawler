"""Tests for dashboard/landing.py: self-contained public landing page with made-up inputs."""
import pathlib
import re
import tempfile
import unittest

from dashboard.landing import write_landing

SAMPLE_COUNTS = {
    "companies": 61,
    "filings": 2762,
    "findings": 148,
    "high": 19,
    "sources": 18,
    "updated": "2026-12-14",
}

SAMPLE_FINDINGS = [
    {
        "ticker": "AAA",
        "date": "2026-12-10",
        "title": "Inventory outgrowing revenue",
        "text": "Inventory rose faster than revenue in the latest quarter.",
        "numbers": [["Revenue YoY", "+4.2%"], ["Inventory YoY", "+28.5%"]],
        "link": "https://www.sec.gov/Archives/edgar/data/0000001/filing1.htm",
        "strength": "high",
    },
    {
        "ticker": "BBB",
        "date": "2026-12-09",
        "title": "Large open-market insider sale",
        "text": "An officer reported an open-market sale on Form 4.",
        "numbers": [["Shares sold", "50,000"], ["Value", "$4.5M"]],
        "link": "https://www.sec.gov/Archives/edgar/data/0000002/filing2.xml",
        "strength": "medium",
    },
    {
        "ticker": "CCC",
        "date": "2026-12-08",
        "title": "Debt grew faster than cash",
        "text": "Long-term debt rose while cash declined over four quarters.",
        "numbers": [["Cash", "$1.2B"], ["Long-term debt", "$6.4B"]],
        "link": "https://www.sec.gov/Archives/edgar/data/0000003/filing3.htm",
        "strength": "low",
    },
]

SAMPLE_SOURCES = [
    {
        "name": "SEC EDGAR",
        "what": "Company filings, XBRL facts and insider forms",
        "credit": "U.S. Securities and Exchange Commission",
        "url": "https://www.sec.gov/edgar/searchedgar/companysearch",
        "licence": "Public domain",
    },
    {
        "name": "U.S. Treasury",
        "what": "Daily par yield curve rates",
        "credit": "U.S. Department of the Treasury",
        "url": "https://home.treasury.gov/resource-center/data-chart-center/interest-rates",
        "licence": "Public domain",
    },
]

XML_NS = {"http://www.w3.org/2000/svg"}


class LandingTests(unittest.TestCase):
    def _build(self, **overrides):
        params = dict(
            counts=SAMPLE_COUNTS,
            findings=SAMPLE_FINDINGS,
            sources=SAMPLE_SOURCES,
            video="media/argus-promo.mp4",
        )
        params.update(overrides)
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = pathlib.Path(tmp) / "site"
            path = write_landing(out_dir, **params)
            self.assertEqual(path, out_dir / "index.html")
            self.assertTrue(path.is_file())
            return path.read_text(encoding="utf-8")

    def test_writes_self_contained_page_with_counts_findings_sources_and_links(self):
        html = self._build()
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertIn("data:font/woff2;base64,", html)
        self.assertIn("SIL Open Font License", html)
        self.assertIn("prefers-reduced-motion: reduce", html)
        # Hero, counts, findings, sources, boundaries, CTAs, footer
        self.assertIn("ARGUS", html)
        self.assertIn("61", html)
        self.assertIn("2,762", html)
        self.assertIn("148", html)
        self.assertIn("19", html)
        self.assertIn("18", html)
        self.assertIn("2026-12-14", html)
        self.assertIn('href="app/"', html)
        self.assertIn('href="credits/"', html)
        self.assertIn("Public data · not advice", html)
        for item in SAMPLE_FINDINGS:
            self.assertIn(item["ticker"], html)
            self.assertIn(item["text"], html)
            self.assertIn(item["link"], html)
        for src in SAMPLE_SOURCES:
            self.assertIn(src["name"], html)
            self.assertIn(src["credit"], html)
            self.assertIn(src["url"], html)
        # Video present with required attributes and no autoplay
        self.assertIn("<video", html)
        self.assertIn('controls playsinline preload="metadata"', html)
        self.assertIn('src="media/argus-promo.mp4"', html)
        self.assertNotIn("autoplay", html.lower())

    def test_poster_shows_before_the_video_plays(self):
        html = self._build(poster="media/argus-promo.jpg")
        self.assertIn('poster="media/argus-promo.jpg"', html)
        self.assertNotIn("poster=", self._build())                                  # no poster given
        self.assertNotIn("poster=", self._build(video=None, poster="media/x.jpg"))  # no video, no poster

    def test_omits_video_block_when_none(self):
        html = self._build(video=None)
        self.assertNotIn("<video", html)
        self.assertNotIn("argus-promo", html)

    def test_escapes_html_in_all_inputs(self):
        xss = '<script>alert("x")</script>&<b>'
        html = self._build(
            counts={**SAMPLE_COUNTS, "updated": xss},
            findings=[{
                "ticker": 'A<img src=x onerror=1>',
                "date": "2026-12-01<bad>",
                "title": xss,
                "text": f"Sentence with {xss}",
                "numbers": [[xss, '100% "quoted" <tag>']],
                "link": 'https://www.sec.gov/test?a=1&b="x"',
                "strength": "high",
            }],
            sources=[{
                "name": xss,
                "what": f"What {xss}",
                "credit": f"Credit {xss}",
                "url": "javascript:alert(1)",
                "licence": xss,
            }],
            video='media/promo"onmouseover="alert(1).mp4',
        )
        self.assertNotIn('<script>alert("x")</script>', html)
        self.assertNotIn("<img src=x onerror=1>", html)
        self.assertNotIn("javascript:alert(1)", html)
        self.assertIn("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;&amp;&lt;b&gt;", html)
        self.assertIn('src="media/promo&quot;onmouseover=&quot;alert(1).mp4"', html)

    def test_no_external_http_requests_except_source_and_finding_links(self):
        html = self._build()
        allowed = {f["link"] for f in SAMPLE_FINDINGS} | {s["url"] for s in SAMPLE_SOURCES} | XML_NS
        found_urls = set(re.findall(r"https?://[^\s\"'<>)]+", html))
        self.assertEqual(found_urls - allowed, set())
        self.assertNotIn("@import", html)

    def test_uses_input_counts_with_no_hardcoded_61(self):
        html = self._build(counts={
            "companies": 7,
            "filings": 42,
            "findings": 9,
            "high": 2,
            "sources": 3,
            "updated": "2026-11-01",
        })
        self.assertIn("for 7 companies", html)
        self.assertNotIn("for 61 companies", html)


if __name__ == "__main__":
    unittest.main()
