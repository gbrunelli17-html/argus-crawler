"""Independent numerical regression tests for financial and infrastructure review fixes."""
import json
import os
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "research"))

import event_study as es
import mcp_server
import quant
import timing
from paper import engine, strategy as S
from sources import tiingo_prices as tp

DAYS = [f"2026-03-{d:02d}" for d in (2, 3, 4, 5, 6, 9, 10, 11, 12, 13, 16, 17, 18, 19, 20, 23, 24, 25, 26, 27, 30, 31)]


def _finding(day="2026-03-02", ticker="X"):
    return {"rule": "insider_cluster", "strength": "high", "ticker": ticker, "sector": "Tech",
            "docs": [f"{ticker}{day}"], "public_at": timing.end_of_day(day).isoformat(), "text": "test", "link": ""}


class PaperCorporateActionTests(unittest.TestCase):
    def test_reverse_split_does_not_trigger_false_stop(self):
        # Neutral 1-for-10 reverse split on DAYS[5]: price goes 10 -> 100, splitFactor = 0.1
        st = {"closes": {
            "SPY": {d: {"o": 500.0, "c": 500.0} for d in DAYS},
            "X": {d: {"o": 10.0, "c": 10.0} for d in DAYS},
        }}
        for d in DAYS[5:]:
            st["closes"]["X"][d] = {"o": 100.0, "c": 100.0}
        st["closes"]["X"][DAYS[5]]["split"] = 0.1
        r = engine.simulate(engine.plan_orders([_finding()], DAYS), st, DAYS)
        stops = [t for t in r["trades"] if t["kind"] == "close" and "stop" in t.get("why", "")]
        self.assertEqual(stops, [])
        self.assertAlmostEqual(r["equity"][5]["equity"], r["equity"][4]["equity"], places=0)

    def test_ex_dividend_entitlement_excludes_entry_day_and_includes_held_exit_day(self):
        # Finding on DAYS[0] -> opens at DAYS[1] open.
        # Dividend on DAYS[1] (entry day): buyer at open is NOT entitled.
        # Dividend on DAYS[2] (held into open): holder IS entitled.
        st = {"closes": {
            "SPY": {d: {"o": 500.0, "c": 500.0} for d in DAYS},
            "X": {d: {"o": 100.0, "c": 100.0} for d in DAYS},
        }}
        st["closes"]["X"][DAYS[1]]["div"] = 5.0
        st["closes"]["X"][DAYS[2]]["div"] = 2.0
        r = engine.simulate(engine.plan_orders([_finding()], DAYS), st, DAYS)
        opened = [t for t in r["trades"] if t["kind"] == "open"][0]
        closed = [t for t in r["trades"] if t["kind"] == "close"][0]
        expected_div = round(opened["shares"] * 2.0, 2)
        self.assertEqual(closed["dividends"], expected_div)
        self.assertAlmostEqual(closed["pnl"], round(closed["price_pnl"] + expected_div, 2), places=2)

    def test_summary_uses_spy_total_return_with_dividends(self):
        st = {"closes": {
            "SPY": {d: {"o": 100.0, "c": 100.0} for d in DAYS},
            "X": {d: {"o": 100.0, "c": 100.0} for d in DAYS},
        }}
        st["closes"]["SPY"][DAYS[3]]["div"] = 2.0  # 2% dividend on flat price -> +2% total return
        r = engine.simulate([], st, DAYS)
        s = engine.summary(r)
        self.assertAlmostEqual(s["spy_return"], 0.02, places=4)


class EventStudyDividendTests(unittest.TestCase):
    def test_entry_day_ex_dividend_not_credited_but_next_day_is(self):
        # rows: (day, open, close, div, split)
        rows = [
            ("2026-03-02", 100.0, 100.0, 5.0, 1.0),  # entry day ex-div: not entitled
            ("2026-03-03", 100.0, 100.0, 2.0, 1.0),  # held into ex-div: entitled (+2%)
        ]
        self.assertAlmostEqual(es.window_return(rows, 0, 1), 0.0)
        self.assertAlmostEqual(es.window_return(rows, 0, 2), 0.02)


class QuantAndTiingoAndMcpTests(unittest.TestCase):
    def test_daily_returns_rejects_missing_trading_day_gap_with_calendar(self):
        cal = ["2026-03-02", "2026-03-03", "2026-03-04"]
        rows = [("2026-03-02", 100.0, 0.0, 1.0), ("2026-03-04", 121.0, 0.0, 1.0)]  # missing 2026-03-03
        self.assertEqual(quant.daily_returns(rows, calendar=cal), {})

    def test_tiingo_wanted_enriches_full_finnhub_week(self):
        week = ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-07"]
        st = {
            "tiingo_full": {"AAPL": tp.PAST_DAYS},
            "closes": {"AAPL": {d: {"c": 100.0, "pc": 100.0, "src": "finnhub"} for d in week}},
        }
        self.assertEqual(tp.wanted(st, ["AAPL"], date(2026, 12, 8)), [("AAPL", "2026-12-01", "2026-12-07")])

    def test_mcp_store_reloads_when_file_changes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "findings.json"
            p.write_text(json.dumps({"findings": [{"rule": "large_sale", "ticker": "AAA", "date": "2026-12-01"}]}))
            store = mcp_server.Store(d)
            self.assertEqual(len(store.findings()), 1)
            p.write_text(json.dumps({"findings": [
                {"rule": "large_sale", "ticker": "AAA", "date": "2026-12-01"},
                {"rule": "large_sale", "ticker": "BBB", "date": "2026-12-02"},
            ]}))
            st = p.stat()
            os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
            self.assertEqual(len(store.findings()), 2)

    def test_dcf_withholds_equity_when_cash_or_debt_is_missing(self):
        out = quant.dcf(100.0, 0.05, 5, 0.02, 0.10, cash=None, debt=50.0, shares=10.0)
        self.assertIsNotNone(out["enterprise"])
        self.assertIsNone(out["equity"])
        self.assertIsNone(out["per_share"])

    def test_atomic_save_json_replaces_cleanly(self):
        import argus_crawler
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "cache.json"
            argus_crawler.save_json(p, {"ok": True, "n": 42})
            self.assertEqual(json.loads(p.read_text()), {"ok": True, "n": 42})
            self.assertEqual(list(Path(d).glob("*.tmp")), [])

    def test_cache_files_are_saved_atomically(self):
        # Every data/ cache (prices, findings, filings, news, ...) must go through save_json: it writes a temporary
        # file and swaps it in, so the page, paper and MCP readers never catch a half-written file.
        # save_json's own temporary write is the one allowed plain write.
        root = Path(__file__).resolve().parent.parent
        for name in ("argus_crawler.py", "research/event_study.py", "research/replay.py",
                     "research/rule_test.py", "paper/__main__.py"):
            src = (root / name).read_text()
            plain = [l.strip() for l in src.splitlines()
                     if "write_text(json.dumps(" in l and not l.strip().startswith("tmp.write_text")]
            self.assertEqual(plain, [], f"{name} writes JSON without save_json")
        self.assertIn("save_json(PRICES_FILE, prices)", (root / "argus_crawler.py").read_text())


if __name__ == "__main__":
    unittest.main()
