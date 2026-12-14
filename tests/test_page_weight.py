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
from dashboard import crawler, settings as ds, site_data, view, workspace as ws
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


class DeepDiveDeferredTest(unittest.TestCase):
    COMPANIES = {
        "AAA": {"name": "Alpha Inc"},
        "BBB": {"name": "Beta Corp"},
    }
    STATS = {
        "shorts": {"AAA": [[f"2026-12-0{i}", 35 + i] for i in range(1, 8)]},
        "short_interest": {"AAA": [("2026-11-13", 1000, 1.5)]},
    }

    def test_deep_dives_emit_json_map_without_template_elements(self):
        sector_of = {"AAA": "Tech", "BBB": "Energy"}
        out = view.deep_dives([], {**self.STATS, "public": False}, [], self.COMPANIES, {}, sector_of)
        self.assertNotIn('<template id="dd-', out)
        self.assertIn('id="ddData"', out)
        self.assertIn('id="ddPanel"', out)
        blob = out.split('id="ddData">')[1].split("</script>")[0]
        dd_map = json.loads(blob)
        self.assertEqual(set(dd_map.keys()), {"AAA", "BBB"})
        for tk, co in self.COMPANIES.items():
            self.assertEqual(dd_map[tk], view.deep_dive(tk, co, [], {**self.STATS, "public": False}, [], {}, sector_of))
        # Private copy includes FINRA short data; public copy excludes all PUBLIC_NEVER markers
        self.assertIn("Short interest", dd_map["AAA"])
        pub_out = view.deep_dives([], {**self.STATS, "public": True}, [], self.COMPANIES, {}, sector_of)
        self.assertEqual([m for m in argus_crawler.PUBLIC_NEVER if m in pub_out], [])
        # Pop-out window and Workspace both read via window.deepDiveHtml instead of cloning <template>
        self.assertIn("window.deepDiveHtml", ds.JS)
        self.assertNotIn('_byId("dd-"', ds.JS)
        self.assertIn("window.deepDiveHtml", ws.JS)
        self.assertNotIn('getElementById("dd-"', ws.JS)


class FindingsDeferredTest(unittest.TestCase):
    SAMPLE_FINDINGS = [
        {
            "ticker": "AAA", "sector": "Tech", "rule": "large_sale", "strength": "high",
            "date": "2026-12-10", "text": "Pat O'Neil sold $12.0M of stock.",
            "strength_why": "high: 8x the median sale", "rule_text": "Sale >= 5x median",
            "note": "", "link": "https://www.sec.gov/Archives/edgar/data/1/a.xml",
            "docs": ["0001-26-000001"], "numbers": [("Sale", "$12.0M"), ("Median", "$1.5M")],
            "chart": {
                "type": "sales", "this": 12_000_000.0, "median": 1_500_000.0, "label": "this sale",
                "others": [
                    {"owner": "Pat O'Neil", "value": 5_250_000.0, "date": "2025-08-07"},
                    {"owner": "Sam Lee", "value": 593_874.5, "date": "2025-02-06"},
                    {"owner": "Sam Lee", "value": 24_050_000.0, "date": "2026-07-07"},
                ],
            },
        },
        {
            "ticker": "AAA", "sector": "Tech", "rule": "planned_sale", "strength": "medium",
            "date": "2026-12-11", "text": "Planned sale of $8.0M.",
            "strength_why": "medium: 5x median", "rule_text": "Form 144 >= 5x median",
            "note": "", "link": "https://www.sec.gov/Archives/edgar/data/1/b.xml",
            "docs": [], "numbers": [("Planned", "$8.0M")],
            "chart": {
                "type": "sales", "this": 8_000_000.0, "median": 1_500_000.0, "label": "planned sale",
                "others": [
                    {"owner": "Pat O'Neil", "value": 5_250_000.0, "date": "2025-08-07"},
                    {"owner": "Sam Lee", "value": 593_874.5, "date": "2025-02-06"},
                ],
            },
        },
    ]

    def test_findings_cards_deferred_into_json_and_sales_pooled(self):
        rendered = view.render(self.SAMPLE_FINDINGS, {"public": True}, [], {"AAA": "Tech"}, ["Tech"], set())
        self.assertIn('id="findingsData"', rendered)
        # #fgrid starts empty (no pre-rendered <article class="fd"> cards in initial HTML)
        fgrid = rendered.split('id="fgrid">')[1].split("</div>")[0]
        self.assertNotIn('<article class="fd"', fgrid)
        blob = rendered.split('id="findingsData">')[1].split("</script>")[0]
        data = json.loads(blob)
        self.assertEqual(len(data["cards"]), 2)
        # Shared owners and sales are deduplicated in the pool
        self.assertEqual(len(data["so"]), 2)
        self.assertEqual(len(data["ss"]), 3)
        # Card HTML has empty .fd-chart placeholder (no 30KB inline SVG baked into HTML)
        self.assertIn('<div class="fd-chart"></div>', data["cards"][0][4])

    @unittest.skipUnless(shutil.which("node"), "needs Node.js to test browser chart_sales renderer")
    def test_js_render_sales_chart_matches_python_exactly(self):
        m = re.search(r"function renderSalesChart\(spec, owners, sales\) \{.*?\n  \}", view.JS, re.S)
        self.assertIsNotNone(m, "renderSalesChart missing from dashboard/view.py JS")
        payload = view.findings_cards_payload(self.SAMPLE_FINDINGS, set())
        got = _run_node(
            f"{m.group(0)}\n"
            f"const d = {json.dumps(payload)};\n"
            "console.log(JSON.stringify(d.cards.map(c => renderSalesChart(c[5], d.so, d.ss))));"
        )
        for f, svg_js in zip(self.SAMPLE_FINDINGS, got):
            self.assertEqual(svg_js, view.chart_sales(f["chart"]))
        # cardHtmlAt must use a function replacer so $& / $' inside chart labels aren't treated as replace patterns
        self.assertIn("() => '<div class=\"fd-chart\">' + renderSalesChart(", view.JS)


class FilingsDeferredTest(unittest.TestCase):
    SEC = "https://www.sec.gov/Archives/edgar/data/"
    COMPANIES = {"AAA": {"name": "Alpha O'Neil Inc"}}

    def _sample_filings(self):
        return [
            # 10-Q with before (up & down) and without before
            {
                "ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "10-Q", "accession": "acc-10q",
                "date": "2026-11-05", "new": True, "read": True, "link": self.SEC + "100/10q.htm",
                "numbers": [
                    {"label": "Revenue", "unit": "USD", "kind": "flow", "now": 5_000_000_000, "before": 4_000_000_000,
                     "pct": 25.0, "now_start": "2026-07-01", "now_end": "2026-09-30",
                     "before_start": "2025-07-01", "before_end": "2025-09-30",
                     "before_link": self.SEC + "100/10q-old.htm"},
                    {"label": "Cash", "unit": "USD", "kind": "instant", "now": 1_200_000_000,
                     "now_end": "2026-09-30"},
                ],
            },
            # 10-K unread, and 10-K read with no numbers
            {"ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "10-K", "accession": "acc-10k-nr",
             "date": "2026-10-01", "new": False, "read": False, "link": self.SEC + "100/10k-nr.htm", "numbers": []},
            {"ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "10-K", "accession": "acc-10k-nn",
             "date": "2026-09-15", "new": False, "read": True, "link": self.SEC + "100/10k-nn.htm", "numbers": []},
            # Amendment
            {"ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "10-K/A", "accession": "acc-10ka",
             "date": "2026-09-10", "new": False, "read": True, "period": "2025-12-31", "amends": "acc-10k-nn",
             "link": self.SEC + "100/10ka.htm"},
            # Form 4 with trades (including apostrophe), options-only, and unread
            {
                "ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "4", "accession": "acc-f4",
                "date": "2026-11-04", "new": True, "read": True, "link": self.SEC + "100/f4.xml",
                "insider": {
                    "owner": "Pat O'Neil", "role": "CEO & Director",
                    "txs": [
                        {"date": "2026-11-02", "kind": "sale", "label": "Sold", "shares": 10_000, "price": 123.45, "value": 1_234_500},
                        {"date": "2026-11-01", "kind": "other", "label": "Grant", "shares": 5_000, "price": 0, "value": 0},
                    ],
                },
            },
            {"ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "4", "accession": "acc-f4-opt",
             "date": "2026-11-03", "new": False, "read": True, "link": self.SEC + "100/f4opt.xml",
             "insider": {"owner": "Sam Lee", "role": "", "txs": []}},
            {"ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "4", "accession": "acc-f4-nr",
             "date": "2026-11-02", "new": False, "read": False, "link": self.SEC + "100/f4nr.xml"},
            # 13G normal, 13D amended, 13G unreadable, 13G other_issuer (excluded)
            {
                "ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "13G", "accession": "acc-13g",
                "date": "2026-10-20", "new": False, "read": True, "link": self.SEC + "100/13g.xml",
                "stake": {"amend": False, "class": "Common Stock", "event_date": "2026-09-30",
                          "owners": [{"name": "Big Fund LLC", "shares": 2_500_000, "pct": 7.5}]},
            },
            {
                "ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "13D", "accession": "acc-13d",
                "date": "2026-10-18", "new": False, "read": True, "link": self.SEC + "100/13d.xml",
                "stake": {"amend": True, "class": "", "event_date": "2026-10-15",
                          "owners": [{"name": "Activist LP", "shares": 4_000_000, "pct": 11.2}]},
            },
            {"ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "13G", "accession": "acc-13g-old",
             "date": "2026-10-12", "new": False, "read": True, "link": self.SEC + "100/13gold.htm",
             "stake": {"unreadable": True}},
            {"ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "13G", "accession": "acc-13g-other",
             "date": "2026-10-11", "new": False, "read": True, "link": self.SEC + "100/13gother.xml",
             "stake": {"other_issuer": "OTHER CO"}},
            # Form 144 with sold_3m and plan_dates, and unread
            {
                "ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "144", "accession": "acc-144",
                "date": "2026-10-25", "new": False, "read": True, "link": self.SEC + "100/144.xml",
                "planned": {
                    "seller": "PAT O'NEIL", "relationship": "Officer", "approx_date": "2026-10-28",
                    "shares": 20_000, "value": 2_400_000,
                    "sold_3m": [{"date": "2026-08-15", "shares": 5_000, "proceeds": 600_000}],
                    "plan_dates": ["2026-03-01"],
                },
            },
            {"ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "144", "accession": "acc-144-nr",
             "date": "2026-10-24", "new": False, "read": False, "link": self.SEC + "100/144nr.xml"},
            # 8-K with flagged & unflagged items, and empty items
            {"ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "8-K", "accession": "acc-8k",
             "date": "2026-10-15", "new": False, "read": True, "items": "2.02, 4.02, 9.01",
             "link": self.SEC + "100/8k.htm"},
            {"ticker": "AAA", "company": "Alpha O'Neil Inc", "form": "8-K", "accession": "acc-8k-empty",
             "date": "2026-10-14", "new": False, "read": True, "items": "",
             "link": self.SEC + "100/8k-empty.htm"},
        ]

    def test_filings_html_and_payload_structure(self):
        self.assertIn('id="filingsData"', crawler.FILINGS_HTML)
        self.assertNotIn("__ROWS__", crawler.FILINGS_HTML)
        self.assertNotIn('<template class="dt"', crawler.FILINGS_HTML)
        filings = self._sample_filings()
        payload = page.filings_payload(filings, self.COMPANIES)
        # other_issuer filing is filtered out (15 -> 14)
        self.assertEqual(len(payload["rows"]), len(filings) - 1)
        self.assertTrue(all(r[2] != "acc-13g-other" for r in payload["rows"]))
        # SEC archive prefix is shortened to "^"
        self.assertTrue(payload["rows"][0][7].startswith("^100/"))

    @unittest.skipUnless(shutil.which("node"), "needs Node.js to test browser filings row renderer")
    def test_js_filings_row_and_detail_match_python_markup(self):
        filings = self._sample_filings()
        listed = [f for f in filings if not (f.get("stake") or {}).get("other_issuer")]
        payload = page.filings_payload(filings, self.COMPANIES)
        esc_m = re.search(r"const esc = [^\n]+", crawler.JS)
        mon3_m = re.search(r"const MON3 = [^\n]+\n  const niceIso = [^\n]+\n  const fullSecUrl = [^\n]+", crawler.JS)
        fn_m = re.search(
            r"function renderFilingDetailInner\(r, items8k\) \{.*?\n  \}\n  function renderFilingDetail\(r\) \{.*?\n  \}\n  function renderFilingRow\(r, forms, opts\) \{.*?\n  \}",
            crawler.JS, re.S,
        )
        self.assertTrue(esc_m and mon3_m and fn_m, "filings JS renderers missing from dashboard/crawler.py")
        node_code = (
            f"{esc_m.group(0)}\n{mon3_m.group(0)}\n"
            f"const data = {json.dumps(payload)};\n"
            "const FILINGS_8K = data.items8k, FILINGS_FORMS = data.forms, FILINGS_SECTORS = data.sectors;\n"
            f"{fn_m.group(0)}\n"
            "const out = data.rows.map(row => {\n"
            "  const [tk, frm, acc, dt, sum, tn, nw, lnk, det] = row;\n"
            "  const r = { t: tk, s: FILINGS_SECTORS[tk] || 'Other', f: frm, acc, d: dt, ym: dt.slice(0, 7), nd: niceIso(dt), sum, tone: tn, isNew: !!nw, link: fullSecUrl(lnk), det };\n"
            "  return [renderFilingRow(r, FILINGS_FORMS), renderFilingDetailInner(r, FILINGS_8K)];\n"
            "});\n"
            "console.log(JSON.stringify(out));\n"
        )
        got = _run_node(node_code)
        self.assertEqual(len(got), len(listed))
        for f, (js_row, js_det) in zip(listed, got):
            with self.subTest(acc=f["accession"], form=f["form"]):
                self.assertEqual(js_row, page.filing_row_html(f))
                self.assertEqual(js_det, page.detail_html(f))


if __name__ == "__main__":
    unittest.main()
