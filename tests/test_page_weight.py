"""
tests/test_page_weight.py: guards for dashboard page-weight reductions and tools/page_weight.py.

Uses made-up data only (no real caches, no network). Runs the real browser decoders from
dashboard/workspace.py and dashboard/static/site.js through Node.js when available, so any
pack/unpack mismatch is caught here before opening a browser.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import argus_crawler  # noqa: F401  (page.py expects argus_crawler loaded first)
import page
from dashboard import site_data, view, workspace as ws
from tools import page_weight


def _run_node(code):
    out = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


class PageWeightToolTest(unittest.TestCase):
    def test_measure_html_reports_scripts_blocks_and_json_keys(self):
        html_doc = (
            '<!doctype html><html><head><style>body{color:#fff}</style></head><body><main>'
            '<div class="blk" data-blk="ws"><script type="application/json" id="wsData">'
            '{"px":{"d":["2026-01-02"],"co":{"AAA":{"c":[1000]}}},"cos":[{"t":"AAA"}]}</script><div>ws</div></div>'
            '<div class="blk" data-blk="filings"><div class="row">r1</div></div>'
            '</main>'
            '<script type="application/json" id="siteData">{"attn":{"d":["2026-01-02"],"cos":{"AAA":{"v":[42]}}},"big":"'
            + ("x" * 1200)
            + '"}</script>'
            '<script>const FDOCS={"a":{"hits":[]}};const STAGE=[];</script>'
            '</body></html>'
        )
        info = page_weight.measure_html(html_doc)
        self.assertEqual(info["total_bytes"], len(html_doc.encode("utf-8")))
        self.assertGreater(info["gzip_bytes"], 0)
        self.assertLess(info["gzip_bytes"], info["total_bytes"])
        labels = [p["label"] for p in info["json_payloads"]]
        self.assertIn("json#wsData", labels)
        self.assertIn("json#siteData", labels)
        sd_payload = next(p for p in info["json_payloads"] if p["label"] == "json#siteData")
        self.assertEqual(sd_payload["keys"][0][0], "big")
        blk_names = [b["name"] for b in info["blocks"]]
        self.assertEqual(blk_names, ["ws", "filings"])


class WorkspacePxPackingTest(unittest.TestCase):
    SAMPLE_PX = {
        "AAA": {
            "d": ["2026-01-02", "2026-01-05", "2026-01-06"],
            "o": [100.1234, None, 102.5],
            "h": [101.9999, None, 103.25],
            "l": [99.5, None, 101.75],
            "c": [101.256, 102.0, 103.0],
            "v": [1500000, None, 2100000],
            "pc_last": 102.004,
            "split": {"2026-01-06": 2.0},
        },
        "BBB": {
            "d": ["2026-01-02", "2026-01-06"],   # missing 2026-01-05
            "o": [50.0, 51.0],
            "h": [51.5, 52.0],
            "l": [49.5, 50.5],
            "c": [50.5, 51.25],
            "v": [None, None],
            "pc_last": 50.5,
            "split": {},
        },
    }

    def test_pack_px_uses_shared_calendar_and_integer_cent_deltas(self):
        packed = ws.pack_px(self.SAMPLE_PX)
        self.assertEqual(packed["d"], ["2026-01-02", "2026-01-05", "2026-01-06"])
        aaa = packed["co"]["AAA"]
        bbb = packed["co"]["BBB"]
        self.assertNotIn("d", aaa)
        self.assertNotIn("m", aaa)        # AAA has every day in the calendar
        self.assertEqual(bbb["m"], [1])   # BBB is missing index 1 (2026-01-05)
        self.assertNotIn("v", bbb)        # all-null volume is omitted
        self.assertNotIn("split", bbb)    # empty split map is omitted
        # All OHLC entries are integer cent deltas / offsets (no multi-decimal floats).
        for tk in ("AAA", "BBB"):
            for k in ("c", "o", "h", "l"):
                for val in packed["co"][tk][k]:
                    self.assertTrue(val is None or isinstance(val, int), (tk, k, val))
        self.assertEqual(aaa["pc_last"], 102.0)

        unpacked = ws.unpack_px(packed)
        self.assertEqual(unpacked["AAA"]["d"], self.SAMPLE_PX["AAA"]["d"])
        self.assertEqual(unpacked["AAA"]["c"], [101.26, 102.0, 103.0])
        self.assertEqual(unpacked["AAA"]["o"], [100.12, None, 102.5])
        self.assertEqual(unpacked["AAA"]["h"], [102.0, None, 103.25])
        self.assertEqual(unpacked["AAA"]["l"], [99.5, None, 101.75])
        self.assertEqual(unpacked["AAA"]["v"], [1500000, None, 2100000])
        self.assertEqual(unpacked["AAA"]["split"], {"2026-01-06": 2.0})
        self.assertEqual(unpacked["BBB"]["d"], ["2026-01-02", "2026-01-06"])
        self.assertEqual(unpacked["BBB"]["c"], [50.5, 51.25])
        self.assertEqual(unpacked["BBB"]["v"], [None, None])
        self.assertEqual(unpacked["BBB"]["split"], {})

    @unittest.skipUnless(shutil.which("node"), "needs Node.js to test browser decoder")
    def test_workspace_js_decoder_matches_python_unpack(self):
        # Extract the exact px-unpack block from workspace.JS and run it in Node.js.
        m = re.search(r"if \(D\.px && D\.px\.co && Array\.isArray\(D\.px\.d\)\) \{.*?\n    \}", ws.JS, re.S)
        self.assertIsNotNone(m, "px unpacker missing from dashboard/workspace.py JS")
        rendered = ws.render({"cos": [{"t": "AAA"}, {"t": "BBB"}], "fd": {}, "kinds": {}, "hl": {}, "px": self.SAMPLE_PX})
        blob = rendered.split('id="wsData">')[1].split("</script>")[0]
        got = _run_node(f"const D = {blob};\n{m.group(0)}\nconsole.log(JSON.stringify(D.px));")
        self.assertEqual(got, ws.unpack_px(ws.pack_px(self.SAMPLE_PX)))


class SiteDataPackingTest(unittest.TestCase):
    SAMPLE_DATA = {
        "public": False,
        "cos": [{"t": "AAA"}],
        "attn": {
            "cos": {
                "AAA": {"article": "Alpha", "s": [["2026-01-01", 100], ["2026-01-02", 120]], "now": {"day": "2026-01-02", "views": 120, "normal": 100, "ratio": 1.2}},
                "BBB": {"article": "Beta", "s": [["2026-01-02", 55]], "now": {"day": "2026-01-02", "views": 55, "normal": 50, "ratio": 1.1}},
            },
            "none": {},
            "status": "ok",
        },
        "pos": {
            "markets": [
                {"key": "wti", "name": "WTI", "nets": [["2026-01-01", 10], ["2026-01-08", -5]]},
                {"key": "gold", "name": "Gold", "nets": [["2026-01-08", 20]]},
            ],
            "status": "ok",
            "weeks": 156,
        },
        "rates": {
            "newest": "2026-01-02",
            "s3m": [["2026-01-01", 0.5], ["2026-01-02", 0.55]],
            "s2y": [["2026-01-01", 0.2], ["2026-01-02", 0.25]],
        },
        "trades": {
            "AAA": [{
                "d": "2026-01-02", "who": "Pat Doe", "role": "CEO", "buy": 0,
                "sh": 10200.0, "px": 345.0312, "v": 3519305.9999999995, "plan": 1,
                "link": "https://www.sec.gov/Archives/edgar/data/12345/doc.xml",
            }],
        },
        "stats": {
            "days": ["2026-01-02", "2026-01-05"],
            "spy": [500.0, 505.0],
            "co": {"AAA": {"ticker": "AAA", "return_1y": 0.12, "rf_year": 0.0, "ret": [0.01], "px": [101.26, 102.0]}},
        },
        "stories": {
            "AAA": [{"title": "Headline", "first": "2026-01-02T10:00:00Z", "last": "2026-01-02T11:00:00Z",
                     "feeds": ["finnhub"], "outlets": ["Wire"], "links": ["https://example.com/1"], "near": []}],
        },
        "owners": {
            "AAA": {"filers": 1, "top": [{"cik": "0001", "name": "Fund", "shares": 100, "value": 1000, "shares_before": 90}]},
        },
        "findings": [
            {"rule": "large_sale", "t": "AAA", "d": "2026-01-02", "pub": "2026-01-02T21:00:00Z", "s": "high", "text": "Sold."},
        ],
    }

    def test_pack_removes_unused_fields_and_redundant_dates(self):
        packed = site_data.pack(self.SAMPLE_DATA)
        # Shared calendars present; per-company date strings gone
        self.assertEqual(packed["attn"]["d"], ["2026-01-01", "2026-01-02"])
        self.assertNotIn("s", packed["attn"]["cos"]["AAA"])
        self.assertEqual(packed["attn"]["cos"]["BBB"]["v"], [None, 55])
        self.assertEqual(packed["pos"]["d"], ["2026-01-01", "2026-01-08"])
        self.assertEqual(packed["pos"]["markets"][1]["nets"], [None, 20])
        self.assertEqual(packed["rates"]["sd"], ["2026-01-01", "2026-01-02"])
        self.assertEqual(packed["rates"]["s3m"], [0.5, 0.55])
        # Trades columnar, rounded (no float noise), short SEC prefix
        row = packed["trades"]["AAA"][0]
        self.assertIsInstance(row, list)
        self.assertEqual(row[4], 10200)          # whole shares as int
        self.assertEqual(row[5], 345.03)         # price to 2 decimals
        self.assertEqual(row[6], 3519306)        # value rounded to integer dollars
        self.assertEqual(row[8], "^12345/doc.xml")
        # Duplicate stats.co.*.px and unused fields stripped
        self.assertNotIn("px", packed["stats"]["co"]["AAA"])
        self.assertNotIn("rf_year", packed["stats"]["co"]["AAA"])
        self.assertNotIn("feeds", packed["stories"]["AAA"][0])
        self.assertNotIn("last", packed["stories"]["AAA"][0])
        self.assertNotIn("cik", packed["owners"]["AAA"]["top"][0])
        self.assertNotIn("pub", packed["findings"][0])
        # Original input dict was not mutated
        self.assertIn("s", self.SAMPLE_DATA["attn"]["cos"]["AAA"])
        self.assertIn("px", self.SAMPLE_DATA["stats"]["co"]["AAA"])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js to test browser decoder")
    def test_site_js_unpacks_back_to_expected_shapes(self):
        site_js = (Path(__file__).resolve().parent.parent / "dashboard" / "static" / "site.js").read_text(encoding="utf-8")
        m = re.search(r"function unpackSiteData\(D\) \{.*?\n  return D;\n\}", site_js, re.S)
        self.assertIsNotNone(m, "unpackSiteData missing from dashboard/static/site.js")
        packed_json = site_data.to_script(self.SAMPLE_DATA).split('id="siteData">')[1].split("</script>")[0]
        ws_px = json.dumps({"AAA": {"d": ["2026-01-02", "2026-01-05"], "c": [101.26, 102.0]}})
        got = _run_node(
            f"global.window = {{ wsD: {{ px: {ws_px} }} }};\n"
            f"{m.group(0)}\n"
            f"console.log(JSON.stringify(unpackSiteData({packed_json})));"
        )
        self.assertEqual(got["attn"]["cos"]["AAA"]["s"], [["2026-01-01", 100], ["2026-01-02", 120]])
        self.assertEqual(got["attn"]["cos"]["BBB"]["s"], [["2026-01-02", 55]])
        self.assertEqual(got["pos"]["markets"][0]["nets"], [["2026-01-01", 10], ["2026-01-08", -5]])
        self.assertEqual(got["pos"]["markets"][1]["nets"], [["2026-01-08", 20]])
        self.assertEqual(got["rates"]["s3m"], [["2026-01-01", 0.5], ["2026-01-02", 0.55]])
        self.assertEqual(got["rates"]["s2y"], [["2026-01-01", 0.2], ["2026-01-02", 0.25]])
        self.assertEqual(got["trades"]["AAA"][0]["link"], "https://www.sec.gov/Archives/edgar/data/12345/doc.xml")
        self.assertEqual(got["trades"]["AAA"][0]["v"], 3519306)
        self.assertEqual(got["stats"]["co"]["AAA"]["px"], [101.26, 102.0])


class SvgAndFdocsWeightTest(unittest.TestCase):
    def test_svg_primitives_use_css_classes_and_trim_trailing_dot_zero(self):
        d = view.dot(10.0, 20.5, 4.5, view.BUY, "tip")
        self.assertIn('class="hit"', d)
        self.assertIn('class="pt"', d)
        self.assertNotIn('fill="transparent"', d)
        self.assertNotIn('stroke="var(--card)"', d)
        self.assertIn('cx="10"', d)
        self.assertIn(f'fill="{view.BUY}"', d)
        t = view.text(12.0, 24.0, "hi")
        self.assertNotIn('text-anchor="start"', t)
        self.assertNotIn('class=""', t)
        self.assertIn('x="12" y="24"', t)

    def test_pack_stage_item_deduplicates_hits_inside_view(self):
        hit = {"k": "q0", "word": "Revenue", "label": "Revenue", "nums": ["$10B"], "line": "Revenue $10B"}
        item = {"kind": "doc", "hits": [hit], "view": [{"type": "page", "page": 1}, {"type": "hit", "h": hit}]}
        packed = page.pack_stage_item(item)
        self.assertEqual(packed["view"][1], {"type": "hit", "k": "q0"})
        self.assertIn("h", item["view"][1])   # original dict is not mutated


if __name__ == "__main__":
    unittest.main()
