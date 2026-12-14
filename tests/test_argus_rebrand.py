"""Regression tests for the Argus rebrand and backward-compatibility guarantees."""
import os
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import argus_crawler
import mcp_server
import schedule
import sec_crawler
from dashboard import site, themes
from findings import alerts


class ArgusRebrandTest(unittest.TestCase):
    def test_legacy_module_alias_points_to_argus_crawler(self):
        """Legacy `import sec_crawler` resolves to the exact same module object as `argus_crawler`."""
        self.assertIs(sec_crawler, argus_crawler)
        self.assertEqual(argus_crawler.LOG_PREFIX, "[ARGUS]")

    def test_mcp_and_schedule_identifiers(self):
        self.assertEqual(mcp_server.NAME, "argus")
        self.assertEqual(schedule.LABEL, "com.argus.daily")
        self.assertEqual(schedule.LEGACY_LABEL, "com.sec-crawler.daily")
        self.assertTrue(schedule.settings(7, 0)["ProgramArguments"][1].endswith("argus_crawler.py"))

    def test_alerts_brand_and_env_compat(self):
        title, _ = alerts.message([{"ticker": "NVDA", "text": "Test finding."}])
        self.assertTrue(title.startswith("ARGUS:"))
        run = mock.Mock()
        with mock.patch.object(alerts.sys, "platform", "darwin"), \
             mock.patch.dict(os.environ, {"ARGUS_ALERTS": "off"}, clear=False):
            self.assertFalse(alerts.notify("t", "x", run=run))
        run.assert_not_called()

    def test_argus_theme_and_header_mark(self):
        self.assertIn("argus", themes.THEMES)
        self.assertIn('aria-label="ARGUS, home"', site.TEMPLATE)
        self.assertIn("argus.mode", site.TEMPLATE)
        self.assertIn("crawler.mode", site.TEMPLATE)  # backward-compatible localStorage read

    def test_brand_svg_assets_exist_and_parse(self):
        assets = [
            ROOT / "docs" / "brand" / "argus-logo.svg",
            ROOT / "docs" / "brand" / "argus-logo-mono.svg",
            ROOT / "docs" / "brand" / "argus-icon.svg",
            ROOT / "docs" / "brand" / "argus-favicon.svg",
            ROOT / "docs" / "brand" / "argus-wordmark.svg",
            ROOT / "docs" / "images" / "icon.svg",
        ]
        for path in assets:
            with self.subTest(asset=path.name):
                self.assertTrue(path.exists(), f"Missing brand asset: {path}")
                root = ET.fromstring(path.read_text(encoding="utf-8"))
                self.assertTrue(root.tag.endswith("svg"))


if __name__ == "__main__":
    unittest.main()
