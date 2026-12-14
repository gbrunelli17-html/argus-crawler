"""Offline publishing checks. No real settings, cache or remote."""
from html import unescape
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import publish


class PublishTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.site = self.root / "site"
        self.site.mkdir()
        self.env = self.root / ".env"

    def test_gate_checks_nested_files(self):
        nested = self.site / "more"
        nested.mkdir()
        for text in ("FINRA short", "Tiingo", "Finnhub", "simulated position", "Bot Arena", "predictions_log"):
            with self.subTest(text=text):
                (nested / "extra.js").write_text(text.swapcase())
                with self.assertRaisesRegex(SystemExit, "more/extra.js"):
                    publish.gate(self.site, self.env)

    def test_secret_names_only(self):
        self.env.write_text("TEST_KEY='abc'\nSEC_USER_AGENT=Example test@example.org\nNOTES_FOLDER=/fake/notes")
        for key, value in [("TEST_KEY", "abc"), ("SEC_USER_AGENT", "test@example.org"), ("NOTES_FOLDER", "/fake/notes")]:
            (self.site / "index.html").write_text(value)
            with self.assertRaises(SystemExit) as caught:
                publish.gate(self.site, self.env)
            self.assertIn(key, str(caught.exception))
            self.assertNotIn(value, str(caught.exception))

    def test_placeholder(self):
        with patch.dict(sys.modules, {"dashboard.landing": None}):
            publish.landing(self.site, {}, [], None)
        self.assertIn("Temporary", (self.site / "index.html").read_text())

    def test_licences(self):
        publish.credits(self.site / "credits")
        text = unescape((self.site / "credits/index.html").read_text())
        for name in ("Inter-OFL.txt", "lightweight-charts-LICENSE", "uPlot-LICENSE"):
            self.assertIn((publish.ROOT / "dashboard/vendor" / name).read_text(), text)
        self.assertIn(publish.NOTICE, text)
        self.assertIn('href="https://www.tradingview.com/"', text)
        publish.gate(self.site, self.env)

    def test_examples(self):
        rows = [dict(t="AAA", d="2026-01-01", rule=r, title=r, text="Example", link="https://example.org",
                     nums=[["n", 1]], s=s) for r, s in zip("aabcd", ["high"] * 4 + ["low"])]
        data = dict(public=True, cos=[{}], filingCount=7, findings=rows, made="2026-01-02")
        counts, examples = publish.landing_data('<script id="siteData">' + json.dumps(data) + '</script>')
        self.assertEqual(counts["high"], 4)
        self.assertEqual([f["title"] for f in examples], list("abc"))
        self.assertEqual(examples[0]["numbers"], [["n", 1]])

    def test_examples_prefer_whole_sentences_over_filing_quotes(self):
        rows = [dict(t="AAA", d="2026-01-01", rule=r, title=r, text="Example", link="https://example.org",
                     nums=[], s="high") for r in ["red_flag", "b", "c", "d"]]
        data = dict(public=True, cos=[{}], filingCount=7, findings=rows, made="2026-01-02")
        _, examples = publish.landing_data('<script id="siteData">' + json.dumps(data) + '</script>')
        self.assertEqual([f["title"] for f in examples], ["b", "c", "d"])

    @patch("publish.subprocess.check_output")
    @patch("publish.subprocess.run")
    @patch("publish.build")
    def test_upload_refusals(self, build, run, output):
        with self.assertRaises(SystemExit), patch("sys.stderr"):
            publish.main(["--upload"])
        build.assert_not_called()
        (self.site / "index.html").write_text("Tiingo")
        with patch.object(publish, "SITE", self.site), patch.object(publish, "ROOT", self.root):
            with self.assertRaisesRegex(SystemExit, "Tiingo"):
                publish.main(["--upload", "--yes"])
        build.assert_called_once()
        run.assert_not_called()
        output.assert_not_called()
