"""
mcp_server.py: Argus's saved data, read-only, for an AI assistant that speaks MCP (the Model Context Protocol).

How it works, in plain words: the assistant starts this file as a small program and talks to it through its
standard input and output, one JSON message per line. It asks "what tools do you have?" (tools/list), then
calls one (tools/call) with some arguments; this file reads the saved JSON in data/, picks out what was asked,
and writes the answer back as one line of JSON. It never writes a file, never goes online, never reads .env,
and never imports argus_crawler.py (which would load .env).

Add it to Claude Code (one time, from this folder):
    claude mcp add argus -- python3 /full/path/to/mcp_server.py
FINRA short data and daily prices stay out unless you start it with --private (personal use only, never public):
    claude mcp add argus-private -- python3 /full/path/to/mcp_server.py --private

The protocol (checked against the spec on 2026-12-13, https://modelcontextprotocol.io/specification):
  - 2026-07-28, the newest: no handshake; every request names its version in params._meta; the client may ask
    server/discover first. Every result carries "resultType"; a tool list carries "ttlMs" and "cacheScope".
  - 2025-11-25 and before: initialize, then notifications/initialized, then requests; ping answers {}.
  stdout carries only protocol messages; anything else (like a warning) goes to stderr.
"""
import json
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
NAME, VERSION = "argus", "1.0.0"
MODERN = ("2026-07-28",)                                # versions spoken without a handshake
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26")     # versions that start with initialize
META_VERSION, META_CAPS = "io.modelcontextprotocol/protocolVersion", "io.modelcontextprotocol/clientCapabilities"
MAX_ROWS = 200                                          # the most rows one answer carries
PRIVATE_RULES = {"short_volume", "short_interest"}      # findings built on FINRA data (same as notes.PRIVATE_RULES)
INSTRUCTIONS = ("Read-only access to Argus's saved SEC and market data: findings, companies, insider trades and filings "
                "for its watched companies. It says what happened; it gives no advice and claims no causes.")


def is_private(f):
    """A finding built on FINRA data, or on Finnhub headlines: kept out unless --private. The same test as
    notes.is_private (tests/test_mcp_server.py checks they agree); copied so this file never loads .env."""
    nums = f.get("numbers") or []
    if f.get("rule") == "8k_no_coverage" and any("Finnhub" in str(v) for _, v in nums):
        return True
    return f.get("rule") in PRIVATE_RULES or (f.get("rule") == "convergence" and any(str(a).lower().startswith("short") for a, _ in nums))


class Store:
    """The saved JSON files, read when first needed. `folder` is data/ (tests pass a folder of made-up files)."""

    def __init__(self, folder=DATA, private=False):
        self.folder, self.private, self._cache = Path(folder), private, {}

    def load(self, name):
        path = self.folder / name
        try:
            st = path.stat()
            stamp = (st.st_mtime_ns, st.st_size)
        except OSError:
            self._cache.pop(name, None)
            return {}
        cached = self._cache.get(name)
        if cached and cached[0] == stamp:
            return cached[1]
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            print(f"[ARGUS] {name} couldn't be read", file=sys.stderr)
            return cached[1] if cached else {}
        self._cache[name] = (stamp, data)
        return data

    def filings(self):
        return self.load("filings.json").get("filings") or []

    def companies(self):
        return self.load("filings.json").get("companies") or {}

    def findings(self):
        fs = self.load("findings.json").get("findings") or []
        return fs if self.private else [f for f in fs if not is_private(f)]


# ---------------- the tools ----------------

def _limit(args, default=50):
    try:
        return max(1, min(MAX_ROWS, int(args.get("limit", default))))
    except (TypeError, ValueError):
        return default


def _up(x):
    return str(x or "").strip().upper()


def get_findings(store, args):
    t, rule, strength, since = _up(args.get("ticker")), args.get("rule"), args.get("strength"), str(args.get("since") or "")
    rows = [f for f in store.findings()
            if (not t or f.get("ticker") == t) and (not rule or f.get("rule") == rule)
            and (not strength or f.get("strength") == strength) and str(f.get("date", "")) >= since]
    rows.sort(key=lambda f: str(f.get("date", "")), reverse=True)
    keep = ("ticker", "date", "rule", "strength", "text", "numbers", "link", "strength_why")
    return {"count": len(rows), "findings": [{k: f.get(k) for k in keep} for f in rows[:_limit(args)]]}


def get_company(store, args):
    t = _up(args.get("ticker"))
    c = store.companies().get(t)
    if not c:
        raise ToolError(f"{t or 'That company'} isn't on the watchlist (or nothing is saved for it yet).")
    h = c.get("history") or {}
    quarters = {label: [{"end": e, "value": v, "derived": bool(d)} for e, v, d in pts[-4:]] for label, pts in (h.get("series") or {}).items()}
    forms = {}
    for f in store.filings():
        if f.get("ticker") == t:
            forms[f.get("form")] = forms.get(f.get("form"), 0) + 1
    return {"ticker": t, "name": c.get("name"), "cik": c.get("cik"), "state": c.get("state"), "city": c.get("city"),
            "fiscal_year_end": c.get("fye"), "next_deadline": c.get("deadline"),
            "last_four_quarters": quarters, "quarters_source": h.get("link"), "newest_report_filed": h.get("filed"),
            "filings_saved": forms, "findings": sum(1 for f in store.findings() if f.get("ticker") == t)}


def get_insider_trades(store, args):
    t, since, side = _up(args.get("ticker")), str(args.get("since") or ""), args.get("side")
    codes = {"buy": ("P",), "sell": ("S",)}.get(side, ("P", "S"))
    rows = []
    for f in store.filings():
        ins = f.get("insider") or {}
        if f.get("form") != "4" or (t and f.get("ticker") != t):
            continue
        for x in ins.get("txs", []):
            if x.get("code") in codes and str(x.get("date", "")) >= since:
                rows.append({"ticker": f.get("ticker"), "date": x.get("date"), "who": ins.get("owner"), "role": ins.get("role"),
                             "side": "buy" if x["code"] == "P" else "sell", "shares": x.get("shares"), "price": x.get("price"),
                             "value": x.get("value"), "plan_10b5_1": ins.get("plan_10b5_1"), "filed": f.get("date"), "link": f.get("link")})
    rows.sort(key=lambda r: str(r["date"]), reverse=True)
    return {"count": len(rows), "note": "Open-market Form 4 trades saved by the crawler (the newest per company): not every trade.",
            "trades": rows[:_limit(args)]}


def search_filings(store, args):
    t, form, text = _up(args.get("ticker")), str(args.get("form") or "").upper(), str(args.get("text") or "").lower()
    since, until = str(args.get("since") or ""), str(args.get("until") or "9999")
    rows = []
    for f in store.filings():
        if (t and f.get("ticker") != t) or (form and f.get("form", "").upper() != form) or not (since <= str(f.get("date", "")) <= until):
            continue
        who = (f.get("insider") or {}).get("owner") or ((f.get("planned") or {}).get("seller")) or ""
        if text and text not in " ".join([f.get("company", ""), f.get("items", ""), who]).lower():
            continue
        rows.append({"ticker": f.get("ticker"), "company": f.get("company"), "form": f.get("form"), "date": f.get("date"),
                     "period": f.get("period"), "items": f.get("items") or None, "who": who or None, "link": f.get("link")})
    rows.sort(key=lambda r: str(r["date"]), reverse=True)
    return {"count": len(rows), "filings": rows[:_limit(args)]}


def get_prices(store, args):
    t = _up(args.get("ticker"))
    days = ((store.load("prices.json").get("closes") or {}).get(t)) or {}
    if not days:
        raise ToolError(f"No daily prices saved for {t or 'that ticker'}.")
    n = _limit(args, 30)
    return {"ticker": t, "note": "Daily closes (Tiingo history, Finnhub each day): personal use only.",
            "closes": [{"date": d, "close": v.get("c")} for d, v in sorted(days.items())[-n:]]}


def get_short_data(store, args):
    t = _up(args.get("ticker"))
    vol = store.load("shorts.json").get("days") or {}
    si = store.load("short_interest.json").get("dates") or {}
    n = _limit(args, 20)
    return {"ticker": t, "note": "FINRA data, personal use only. Short volume is daily off-exchange volume; short interest is "
                                 "shares sold short on a settlement date. They are different numbers.",
            "short_volume": [{"date": d, **v[t]} for d, v in sorted(vol.items())[-n:] if t in v],
            "short_interest": [{"date": d, **v[t]} for d, v in sorted(si.items())[-n:] if t in v]}


class ToolError(Exception):
    """A problem with what was asked (an unknown ticker): reported inside the result, so the model can try again."""


S = lambda **props: {"type": "object", "properties": props, "additionalProperties": False}
TICKER = {"type": "string", "description": "A watched company's ticker, e.g. NVDA"}
DATE = lambda what: {"type": "string", "description": f"{what} (YYYY-MM-DD)"}
LIMIT = {"type": "integer", "minimum": 1, "maximum": MAX_ROWS, "description": f"The most rows to return (at most {MAX_ROWS})"}
READ_ONLY = {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False}
TOOLS = [
    ("get_findings", "Findings", "What the crawler's rules found: ticker, date, a plain sentence, the numbers, a source link and a "
     "strength (low/medium/high) with the rule that set it. Newest first.",
     S(ticker=TICKER, rule={"type": "string", "description": "A rule name, e.g. large_sale"},
       strength={"type": "string", "enum": ["low", "medium", "high"]}, since=DATE("On or after"), limit=LIMIT), get_findings, False),
    ("get_company", "Company", "One watched company: name, CIK, state, fiscal year end, next filing deadline, its last four quarters "
     "from the SEC's XBRL data, and how many filings and findings are saved.",
     {**S(ticker=TICKER), "required": ["ticker"]}, get_company, False),
    ("get_insider_trades", "Insider trades", "Open-market insider buys and sales from saved Form 4s (not every trade). Newest first.",
     S(ticker=TICKER, side={"type": "string", "enum": ["buy", "sell"]}, since=DATE("Traded on or after"), limit=LIMIT), get_insider_trades, False),
    ("search_filings", "Search filings", "Saved SEC filings by company, form (10-K, 10-Q, 8-K, 4, 144, 13G, 13D), dates, or words in "
     "the company name, 8-K items or the insider's name. Newest first, with links.",
     S(ticker=TICKER, form={"type": "string"}, since=DATE("Filed on or after"), until=DATE("Filed on or before"),
       text={"type": "string"}, limit=LIMIT), search_filings, False),
    ("get_prices", "Daily prices (private)", "Saved daily closes for one ticker. Personal use only.",
     {**S(ticker=TICKER, limit=LIMIT), "required": ["ticker"]}, get_prices, True),
    ("get_short_data", "FINRA short data (private)", "FINRA daily off-exchange short volume and twice-monthly short interest for "
     "one ticker. Personal use only.", {**S(ticker=TICKER, limit=LIMIT), "required": ["ticker"]}, get_short_data, True),
]


# ---------------- the protocol ----------------

class Server:
    def __init__(self, store):
        self.store = store
        self.tools = [t for t in TOOLS if store.private or not t[5]]

    def tool_list(self):
        return [{"name": n, "title": title, "description": desc, "inputSchema": schema, "annotations": {"title": title, **READ_ONLY}}
                for n, title, desc, schema, _, _ in self.tools]

    def handle(self, msg):
        """One message in, one answer out (None for a notification, which never gets an answer)."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
            return err(msg.get("id") if isinstance(msg, dict) else None, -32600, "Invalid request")
        if "id" not in msg:
            return None   # notifications/initialized, notifications/cancelled, ...: nothing to say back
        mid, method, params = msg["id"], msg["method"], msg.get("params") or {}
        if method == "initialize":   # the older handshake: answer with the client's version if we speak it
            asked = params.get("protocolVersion")
            return ok(mid, {"protocolVersion": asked if asked in LEGACY else LEGACY[0], "capabilities": {"tools": {"listChanged": False}},
                            "serverInfo": {"name": NAME, "title": "ARGUS (read-only)", "version": VERSION},
                            "instructions": INSTRUCTIONS})
        if method == "ping":
            return ok(mid, {})
        meta = params.get("_meta") or {}
        if META_VERSION in meta:   # the newest protocol: every request names its version
            if meta[META_VERSION] not in MODERN:
                return err(mid, -32022, "Unsupported protocol version", {"supported": [*MODERN, LEGACY[0]], "requested": meta[META_VERSION]})
            if META_CAPS not in meta:
                return err(mid, -32602, f"_meta is missing {META_CAPS}")
        if method == "server/discover":
            return ok(mid, {"resultType": "complete", "supportedVersions": [*MODERN, *LEGACY], "capabilities": {"tools": {}},
                            "_meta": {"io.modelcontextprotocol/serverInfo": {"name": NAME, "version": VERSION}},
                            "instructions": INSTRUCTIONS, "ttlMs": 3_600_000, "cacheScope": "private"})
        if method == "tools/list":   # every tool fits on one page, so there's never a nextCursor
            return ok(mid, {"resultType": "complete", "tools": self.tool_list(), "ttlMs": 3_600_000, "cacheScope": "private"})
        if method == "tools/call":
            name, args = params.get("name"), params.get("arguments") or {}
            tool = next((t for t in self.tools if t[0] == name), None)
            if not tool:
                return err(mid, -32602, f"Unknown tool: {name}")
            if not isinstance(args, dict):
                return err(mid, -32602, "arguments must be an object")
            try:
                out = tool[4](self.store, args)
            except ToolError as e:
                return ok(mid, {"resultType": "complete", "content": [{"type": "text", "text": str(e)}], "isError": True})
            except Exception as e:   # one broken file never takes the server down
                print(f"{name} failed: {type(e).__name__}", file=sys.stderr)
                return ok(mid, {"resultType": "complete", "content": [{"type": "text", "text": f"{name} couldn't read the saved data."}], "isError": True})
            out = {"made": date.today().isoformat(), **out}
            return ok(mid, {"resultType": "complete", "content": [{"type": "text", "text": json.dumps(out)}], "structuredContent": out, "isError": False})
        return err(mid, -32601, f"Method not found: {method}")


def ok(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def err(mid, code, message, data=None):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message, **({"data": data} if data is not None else {})}}


def serve(server, stdin=sys.stdin, stdout=sys.stdout):
    """Read one JSON message per line until stdin closes; write each answer as one line (json.dumps never puts a
    newline inside, which the stdio transport requires)."""
    for line in stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            answer = err(None, -32700, "Parse error")
        else:
            answer = server.handle(msg)
        if answer is not None:
            stdout.write(json.dumps(answer) + "\n")
            stdout.flush()


if __name__ == "__main__":
    serve(Server(Store(private="--private" in sys.argv[1:])))
