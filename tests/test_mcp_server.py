"""mcp_server.py: the read-only MCP server, on a folder of made-up files. Both protocol eras, the tools, the
private-only parts, and a real run of the program over stdin/stdout."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import mcp_server as m

HERE = Path(__file__).resolve().parent.parent
MODERN_META = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}


def make_folder():
    d = Path(tempfile.mkdtemp())
    (d / "filings.json").write_text(json.dumps({
        "companies": {"AAA": {"name": "Alpha Inc", "cik": "1", "state": "CA", "city": "X", "fye": "1231",
                              "history": {"series": {"Revenue": [["2026-03-31", 10, 0], ["2026-06-30", 12, 1]]}, "link": "x-link", "filed": "2026-08-01"}}},
        "filings": [
            {"ticker": "AAA", "company": "Alpha Inc", "form": "4", "date": "2026-09-05", "link": "f4",
             "insider": {"owner": "Pat Doe", "role": "CFO", "txs": [{"code": "S", "date": "2026-09-04", "shares": 10, "price": 5.0, "value": 50.0},
                                                                    {"code": "A", "date": "2026-09-04", "shares": 99}]}},
            {"ticker": "AAA", "company": "Alpha Inc", "form": "8-K", "date": "2026-08-01", "items": "2.02", "link": "8k"},
            {"ticker": "BBB", "company": "Beta Corp", "form": "10-Q", "date": "2026-08-03", "link": "q"}]}))
    (d / "findings.json").write_text(json.dumps({"findings": [
        {"ticker": "AAA", "date": "2026-09-05", "rule": "large_sale", "strength": "high", "text": "A large sale.", "numbers": [["Value", "$50"]], "link": "f4"},
        {"ticker": "AAA", "date": "2026-09-06", "rule": "short_volume", "strength": "medium", "text": "FINRA.", "numbers": [], "link": "finra"}]}))
    (d / "prices.json").write_text(json.dumps({"closes": {"AAA": {"2026-09-04": {"c": 5.0}, "2026-09-05": {"c": 5.5}}}}))
    (d / "shorts.json").write_text(json.dumps({"days": {"2026-09-04": {"AAA": {"short": 1, "total": 4}}}}))
    (d / ".env").write_text("SECRET=never-read\n")   # a decoy: the server must never read it
    return d


def call(server, name, args=None, meta=None):
    params = {"name": name, "arguments": args or {}, **({"_meta": meta} if meta else {})}
    return server.handle({"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": params})


class Protocol(unittest.TestCase):
    def setUp(self):
        self.s = m.Server(m.Store(make_folder()))

    def test_legacy_initialize_and_notification(self):
        r = self.s.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}}})
        self.assertEqual(r["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", r["result"]["capabilities"])
        self.assertIsNone(self.s.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        r = self.s.handle({"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}})
        self.assertEqual(r["result"]["protocolVersion"], "2025-11-25")   # a version we speak, instead
        self.assertEqual(self.s.handle({"jsonrpc": "2.0", "id": 3, "method": "ping"})["result"], {})

    def test_modern_discover_and_version_check(self):
        r = self.s.handle({"jsonrpc": "2.0", "id": 1, "method": "server/discover", "params": {"_meta": MODERN_META}})
        self.assertIn("2026-07-28", r["result"]["supportedVersions"])
        self.assertEqual(r["result"]["resultType"], "complete")
        bad = {**MODERN_META, "io.modelcontextprotocol/protocolVersion": "1900-01-01"}
        r = self.s.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {"_meta": bad}})
        self.assertEqual(r["error"]["code"], -32022)
        r = self.s.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/list", "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}})
        self.assertEqual(r["error"]["code"], -32602)

    def test_tools_are_read_only_and_public_by_default(self):
        r = self.s.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {"_meta": MODERN_META}})["result"]
        names = [t["name"] for t in r["tools"]]
        self.assertEqual(names, ["get_findings", "get_company", "get_insider_trades", "search_filings"])
        self.assertTrue(all(t["annotations"]["readOnlyHint"] and not t["annotations"]["destructiveHint"] for t in r["tools"]))
        self.assertIn("ttlMs", r)

    def test_unknown_method_and_tool(self):
        self.assertEqual(self.s.handle({"jsonrpc": "2.0", "id": 1, "method": "resources/list"})["error"]["code"], -32601)
        self.assertEqual(call(self.s, "delete_everything")["error"]["code"], -32602)
        self.assertEqual(call(self.s, "get_prices", {"ticker": "AAA"})["error"]["code"], -32602)   # private tool, not offered


class Tools(unittest.TestCase):
    def setUp(self):
        self.folder = make_folder()
        self.s = m.Server(m.Store(self.folder))

    def data(self, r):
        self.assertFalse(r["result"]["isError"])
        return r["result"]["structuredContent"]

    def test_findings_leave_out_finra(self):
        out = self.data(call(self.s, "get_findings"))
        self.assertEqual([f["rule"] for f in out["findings"]], ["large_sale"])
        private = m.Server(m.Store(self.folder, private=True))
        self.assertEqual(self.data(call(private, "get_findings"))["count"], 2)

    def test_company(self):
        out = self.data(call(self.s, "get_company", {"ticker": "aaa"}))
        self.assertEqual(out["name"], "Alpha Inc")
        self.assertEqual(out["last_four_quarters"]["Revenue"][1], {"end": "2026-06-30", "value": 12, "derived": True})
        self.assertEqual(out["filings_saved"], {"4": 1, "8-K": 1})
        r = call(self.s, "get_company", {"ticker": "ZZZ"})
        self.assertTrue(r["result"]["isError"])   # a mistake in what was asked: told inside the result

    def test_insider_trades_open_market_only(self):
        out = self.data(call(self.s, "get_insider_trades", {"side": "sell"}))
        self.assertEqual([(t["who"], t["shares"]) for t in out["trades"]], [("Pat Doe", 10)])
        self.assertEqual(self.data(call(self.s, "get_insider_trades", {"side": "buy"}))["count"], 0)

    def test_search_filings(self):
        self.assertEqual(self.data(call(self.s, "search_filings", {"form": "8-k"}))["filings"][0]["link"], "8k")
        self.assertEqual(self.data(call(self.s, "search_filings", {"text": "beta"}))["count"], 1)
        self.assertEqual(self.data(call(self.s, "search_filings", {"since": "2026-08-02", "until": "2026-08-31"}))["count"], 1)

    def test_private_tools(self):
        private = m.Server(m.Store(self.folder, private=True))
        self.assertEqual(self.data(call(private, "get_prices", {"ticker": "AAA"}))["closes"][-1], {"date": "2026-09-05", "close": 5.5})
        self.assertEqual(self.data(call(private, "get_short_data", {"ticker": "AAA"}))["short_volume"][0]["short"], 1)

    def test_limit_is_capped(self):
        self.assertEqual(m._limit({"limit": 10_000}), m.MAX_ROWS)
        self.assertEqual(m._limit({"limit": "x"}), 50)


class SameAsNotes(unittest.TestCase):
    def test_is_private_agrees_with_notes(self):
        import notes
        cases = [{"rule": "short_volume", "numbers": []}, {"rule": "large_sale", "numbers": []},
                 {"rule": "convergence", "numbers": [["Short selling", "x"]]}, {"rule": "convergence", "numbers": [["Insider trades", "x"]]},
                 {"rule": "8k_no_coverage", "numbers": [["Searched", "GDELT and Finnhub"]]}, {"rule": "8k_no_coverage", "numbers": [["Searched", "GDELT"]]}]
        for c in cases:
            self.assertEqual(m.is_private(c), notes.is_private(c), c)


class RealRun(unittest.TestCase):
    def test_over_stdin_and_stdout(self):
        lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {}}},
                 {"jsonrpc": "2.0", "method": "notifications/initialized"},
                 {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                 {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "get_findings", "arguments": {"limit": 1}}}]
        p = subprocess.run([sys.executable, str(HERE / "mcp_server.py")], input="\n".join(json.dumps(x) for x in lines) + "\nnot json\n",
                           capture_output=True, text=True, timeout=60, cwd=tempfile.mkdtemp())
        out = [json.loads(l) for l in p.stdout.splitlines()]   # every stdout line is one protocol message
        self.assertEqual([o.get("id") for o in out], [1, 2, 3, None])
        self.assertEqual(out[-1]["error"]["code"], -32700)
        self.assertNotIn("\n", out[2]["result"]["content"][0]["text"])


if __name__ == "__main__":
    unittest.main()
