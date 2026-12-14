"""
dashboard/workspace.py: the Workspace view, the page's home: one company at a glance.

    ┌ ticker, name, last close and change, spider while a check runs, Own window ─────────┐
    │ watchlist    │ price chart (candles or line), findings flagged on their dates │ findings │
    │ (↑/↓ moves)  │ the company's panels (insider trades, numbers, filings, ...)   │ (rail)   │
    └──────────────┴──────────────────────────────────────────────────────────────┴──────────┘

Python builds one JSON block (payload()) and the empty layout (render()); the JavaScript below draws everything
from that block in the browser. The chart is uPlot (dashboard/vendor/, MIT licence), which page.py inlines.

Rules this keeps (CLAUDE.md): no made-up numbers (a day without a saved price is a gap, never filled in); prices
(Tiingo, Finnhub: personal use only) are left out of the public copy entirely (public=True); the flags say what was
found and when, never why a price moved or what to do. Colours come from the theme (CSS variables), except
up/down (teal/orange) and high findings (amber), which are the same in every theme.
"""
import html
import json
from datetime import date
from pathlib import Path

from dashboard.big_picture import ranked_companies
from dashboard.headlines_view import public_safe, tidy
from dashboard.view import RULE_TITLES

STRENGTHS = ("high", "medium", "low")
# which kind of source each rule reads, as one letter on its flag (the same kinds the convergence finding counts)
KIND = {"large_sale": "I", "planned_sale": "I", "insider_cluster": "I", "first_buy": "I", "8k_near_insider_trades": "I",
        "receivables_vs_revenue": "F", "inventory_vs_revenue": "F", "profit_vs_cash": "F", "debt_vs_cash": "F",
        "margins": "F", "impairment": "F", "revenue_profit_split": "F", "share_count": "F", "sector_outlier": "F",
        "market_extreme": "F", "stake_change": "O", "activist_stake": "O", "fund_count": "O",
        "risk_factor_changes": "T", "red_flag": "T", "news_spike": "N", "8k_no_coverage": "N", "coverage_no_8k": "N", "short_volume": "S", "short_interest": "S",
        "convergence": "L"}
KIND_NAMES = {"I": "Insider trades", "F": "Financials", "O": "Ownership", "T": "Filing text", "N": "News",
              "S": "Short data", "L": "Several sources lined up"}
TITLES = {**RULE_TITLES, "profit_vs_cash": "Profit outgrowing cash from operations"}


VENDOR = Path(__file__).parent / "vendor"


def vendor():
    """Inline uPlot (MIT) and TradingView Lightweight Charts (Apache 2.0) so dashboard.html runs 100% offline."""
    css, scripts = "", []
    try:
        js = (VENDOR / "uPlot.iife.min.js").read_text(encoding="utf-8")
        css = (VENDOR / "uPlot.min.css").read_text(encoding="utf-8")
        scripts.append(f"/* uPlot 1.6.32, (c) 2022 Leon Sorokin, MIT licence: dashboard/vendor/uPlot-LICENSE */\n{js}")
    except OSError as ex:
        print(f"[ARGUS] Couldn't read uPlot: {ex}")
    try:
        lwc = (VENDOR / "lightweight-charts.standalone.production.js").read_text(encoding="utf-8")
        scripts.append(f"/* TradingView Lightweight Charts 4.2.3, Apache 2.0: dashboard/vendor/lightweight-charts-LICENSE */\n{lwc}")
    except OSError as ex:
        print(f"[ARGUS] Couldn't read Lightweight Charts: {ex}")
    if not scripts:
        return ""
    return (f"<style>{css}</style>\n" if css else "") + "<script>\n" + "\n;\n".join(scripts) + "\n</script>\n"


def r4(x):
    return None if x is None else round(float(x), 4)


def pack_px(px):
    """Pack wsData.px for the HTML file: one shared date calendar instead of 61 copies, and OHLC stored as
    integer cents (delta-encoded closes, and O/H/L as cent offsets from each day's close). The UI displays
    prices to 2 decimals via money(), so cent precision changes nothing on screen."""
    if not px:
        return {}
    cal = sorted({d for p in px.values() for d in p.get("d") or ()})
    cal_idx = {d: i for i, d in enumerate(cal)}
    co = {}
    for t, p in px.items():
        ds = p.get("d") or []
        have = set(ds)
        miss = [i for i, d in enumerate(cal) if d not in have]
        prev = 0
        c_cents, c_deltas = [], []
        for x in p.get("c") or ():
            if x is None:
                c_cents.append(None)
                c_deltas.append(None)
            else:
                v = round(x * 100)
                c_cents.append(v)
                c_deltas.append(v - prev)
                prev = v
        def rel(arr):
            if not arr or all(x is None for x in arr):
                return None
            return [None if x is None else round(x * 100) - (c_cents[k] or 0) for k, x in enumerate(arr)]
        row = {"c": c_deltas}
        if miss:
            if len(miss) <= len(ds):
                row["m"] = miss
            else:
                row["i"] = [cal_idx[d] for d in ds]
        for k in ("o", "h", "l"):
            rv = rel(p.get(k))
            if rv is not None:
                row[k] = rv
        vs = p.get("v")
        if vs and any(x is not None for x in vs):
            row["v"] = vs
        if p.get("pc_last") is not None:
            row["pc_last"] = round(p["pc_last"], 2)
        if p.get("split"):
            row["split"] = p["split"]
        co[t] = row
    return {"d": cal, "co": co}


def unpack_px(packed):
    """Reverse of pack_px (mirrors the browser decoder in JS below; used by tests)."""
    if not packed or "co" not in packed or not isinstance(packed.get("d"), list):
        return packed
    cal = packed["d"]
    out = {}
    for t, p in packed["co"].items():
        if "i" in p:
            ds = [cal[k] for k in p["i"]]
        elif "m" in p:
            skip = set(p["m"])
            ds = [d for k, d in enumerate(cal) if k not in skip]
        else:
            ds = list(cal)
        prev = 0
        c_cents = []
        for v in p["c"]:
            if v is None:
                c_cents.append(None)
            else:
                prev += v
                c_cents.append(prev)
        def rel(arr):
            if arr is None:
                return [None] * len(ds)
            return [None if v is None else ((c_cents[k] or 0) + v) / 100 for k, v in enumerate(arr)]
        out[t] = {
            "d": ds,
            "o": rel(p.get("o")),
            "h": rel(p.get("h")),
            "l": rel(p.get("l")),
            "c": [None if v is None else v / 100 for v in c_cents],
            "v": p.get("v") if p.get("v") is not None else [None] * len(ds),
            "pc_last": p.get("pc_last"),
            "split": p.get("split") or {},
        }
    return out


HEADLINES_EACH = 40   # newest headlines kept per company


def payload(found, stats, companies, sector_of, prices, public=False, headlines=None, paper=None):
    """Everything the Workspace draws, as plain lists and dicts (see the plan for the exact keys)."""
    ranked = ranked_companies(found, (stats or {}).get("convergence") or {})
    order = [p["ticker"] for p in ranked if p["ticker"] in companies]
    order += sorted(t for t in companies if t not in order)
    counts = {p["ticker"]: p for p in ranked}
    cos = []
    for t in order:
        p = counts.get(t, {})
        cos.append({"t": t, "name": (companies.get(t) or {}).get("name", t), "sector": sector_of.get(t, "Other"),
                    "high": p.get("high", 0), "medium": p.get("medium", 0), "low": p.get("low", 0),
                    "lined": p.get("lined_up", 0)})
    fd = {}
    for f in found:
        if f["ticker"] not in companies:
            continue
        fd.setdefault(f["ticker"], []).append({
            "d": str(f["date"])[:10], "s": f["strength"], "rule": f["rule"], "k": KIND.get(f["rule"], "F"),
            "title": TITLES.get(f["rule"], f["rule"]), "text": f.get("text", ""),
            "nums": f.get("numbers", [])[:6], "link": f.get("link", ""), "why": f.get("strength_why", "")})
    for t in fd:   # strongest first, then newest
        fd[t].sort(key=lambda x: (STRENGTHS.index(x["s"]), -date.fromisoformat(x["d"]).toordinal()))
    out = {"cos": cos, "fd": fd, "kinds": KIND_NAMES}
    # headlines naming each company: titles and links only (the store never keeps article text); the public copy
    # drops Finnhub's and every company tag (headlines_view.public_safe), so it has none per company
    hl = {}
    for h in ((headlines or {}).get("items") or {}).values():
        if public:
            h = public_safe(h)
            if h is None:
                continue
        for t in h.get("tickers") or []:
            if t in companies:
                hl.setdefault(t, []).append({"d": str(h.get("published", ""))[:10], "title": tidy(h.get("title", "")),
                                             "source": h.get("source", ""), "link": h.get("link", "")})
    for t in hl:
        hl[t] = sorted(hl[t], key=lambda x: x["d"], reverse=True)[:HEADLINES_EACH]
    out["hl"] = hl
    if not public:   # Tiingo and Finnhub prices: personal use only, so never on the public copy
        px = {}
        for t, days in ((prices or {}).get("closes") or {}).items():
            if t not in companies or not days:
                continue
            ds = sorted(days)
            px[t] = {"d": ds, "o": [r4(days[d].get("o")) for d in ds], "h": [r4(days[d].get("h")) for d in ds],
                     "l": [r4(days[d].get("l")) for d in ds], "c": [r4(days[d]["c"]) for d in ds],
                     "v": [round(days[d]["v"]) if days[d].get("v") is not None else None for d in ds],   # shares traded
                     "pc_last": r4(days[ds[-1]].get("pc")),
                     "split": {d: days[d]["split"] for d in ds if days[d].get("split")}}
        out["px"] = px
        # paper predictions (research only, never public): each company's calls, newest first, with the rules behind them
        pp = {}
        for r in paper or []:
            if r.get("ticker") in companies:
                pp.setdefault(r["ticker"], []).append({
                    "made": str(r.get("made_at", ""))[:10], "basis_day": r.get("basis_day"), "close": r.get("basis_close"),
                    "call": r.get("call"), "horizons": r.get("horizons", []),
                    "reasons": [{"title": TITLES.get(x.get("rule"), x.get("rule")), "d": x.get("date"), "way": x.get("way")} for x in r.get("reasons", [])]})
        for t in pp:
            pp[t] = sorted(pp[t], key=lambda x: (x["made"], x["basis_day"] or ""), reverse=True)[:30]
        out["pp"] = pp
    return out


def render(data):
    """The Workspace section: the empty layout plus the data block the JavaScript draws from."""
    wire = {**data, "px": pack_px(data["px"])} if data.get("px") else data
    blob = json.dumps(wire, separators=(",", ":")).replace("</", "<\\/")
    return f'''
  <div class="sec-h ws-h" id="workspace"><h2>Workspace</h2><p>One company at a glance: its price, its findings on the dates
    they happened, and its panels. ↑ and ↓ move through the watchlist.</p></div>
  <script type="application/json" id="wsData">{blob}</script>
  <div class="ws">
    <header class="ws-bar" aria-live="polite">
      <div class="ws-id"><b class="ws-tk" id="wsTk"></b><span class="ws-name" id="wsName"></span><span class="ws-sec" id="wsSec"></span></div>
      <div class="ws-px" id="wsPx"></div>
      <span class="ws-spider" title="A check is running: open Live crawl"><button type="button" class="ws-spider-btn" data-tab-go="crawl">
        <span class="ws-spider-dot" aria-hidden="true"></span>Crawling…</button></span>
      <button type="button" class="ws-own" id="wsOwn" title="Open this company in its own window">Own window</button>
    </header>
    <div class="ws-kpi" id="wsKpi" aria-label="Key metrics"></div>
    <div class="ws-grid" id="wsGrid" data-list="open">
      <div class="ws-left">
        <div class="ws-left-head">
          <span class="ws-left-title">Watchlist</span>
          <button type="button" class="ws-list-toggle" id="wsListToggle" aria-expanded="true" aria-controls="wsList" title="Collapse watchlist" aria-label="Collapse watchlist">‹</button>
        </div>
        <div class="ws-search-wrap">
          <input type="search" id="wsFilter" class="ws-filter" placeholder="Filter 61 tickers…" aria-label="Filter watchlist" autocomplete="off">
          <div class="ws-sort" id="wsSort" role="group" aria-label="Sort watchlist"><button type="button" data-k="rank" aria-pressed="true">Rank</button><button type="button" data-k="az" aria-pressed="false">A–Z</button><button type="button" data-k="chg" aria-pressed="false">1D %</button></div>
        </div>
        <nav class="ws-list" id="wsList" aria-label="Watchlist"></nav>
      </div>
      <section class="ws-main" aria-label="Price and panels">
        <div class="ws-tools">
          <div class="ws-seg" id="wsRange" role="group" aria-label="Range"><button data-r="1M">1M</button><button data-r="3M">3M</button>
            <button data-r="6M">6M</button><button data-r="1Y">1Y</button><button data-r="All">All</button></div>
          <div class="ws-seg" id="wsMode" role="group" aria-label="Chart type"><button data-m="candles">Candles</button><button data-m="line">Line</button></div>
          <div class="ws-seg" id="wsOv" role="group" aria-label="Indicators"><button data-ov="ma20" aria-pressed="true">MA20</button><button data-ov="ma50" aria-pressed="true">MA50</button><button data-ov="ema9" aria-pressed="false">EMA9</button><button data-ov="bb" aria-pressed="false">BB</button><button data-ov="rsi" aria-pressed="false">RSI</button><button data-ov="spy" aria-pressed="false">+SPY</button><button data-ov="log" aria-pressed="false">Log</button></div>
          <div class="ws-read" id="wsRead" aria-live="off"></div>
        </div>
        <div class="ws-chart" id="wsChart"></div>
        <div class="ws-rsi" id="wsRsi" hidden></div>
        <p class="ws-sr" id="wsSum" aria-live="polite"></p>
        <p class="ws-note" id="wsNote"></p>
        <div class="ws-overview" id="wsOverview"></div>
      </section>
      <aside class="ws-rail" aria-label="Findings">
        <div class="ws-rail-top"><h3 class="ws-rail-h" id="wsRailH">Signals</h3><div class="ws-rail-filt" id="wsRailFilt" role="group" aria-label="Filter signals"><button type="button" data-s="all" aria-pressed="true">All</button><button type="button" data-s="high" aria-pressed="false">High</button></div></div>
        <div id="wsRail"></div>
      </aside>
    </div>
  </div>'''


CSS = r"""
  /* ---- Argus Workspace (dashboard/workspace.py) ---- */
  /* The owner chose Apple's system font (SF Pro on a Mac, the one their chat app uses) for the Workspace, with no
     monospace: both font names point at it inside .ws, and equal-width digits keep number columns lined up. */
  .ws { --ws-font: system-ui, -apple-system, BlinkMacSystemFont, "SF Pro Text", "Helvetica Neue", sans-serif; --font: var(--ws-font); --mono: var(--ws-font); font-family: var(--ws-font);
        font-variant-numeric: tabular-nums; border:1px solid var(--rule); border-radius:10px; background:var(--bg); overflow:hidden; box-shadow:0 12px 40px rgb(0 0 0 / .45); }
  .ws-h p { max-width:70ch; }
  html[data-tab="ws"]:not([data-layout="page"]) .ws-h { display:none; }
  html[data-tab="ws"]:not([data-layout="page"]) .ws { margin-top:8px; }
  .ws-bar { display:flex; align-items:center; gap:16px; flex-wrap:wrap; padding:9px 16px; background:var(--surface); border-bottom:1px solid var(--rule); }
  .ws-id { display:flex; align-items:baseline; gap:10px; min-width:0; }
  .ws-tk { font:700 20px/1 var(--mono); letter-spacing:.02em; color:var(--text); }
  .ws-name { color:var(--silver); font-size:13.5px; font-weight:500; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:34ch; }
  .ws-sec { color:var(--brand2); font:500 11px var(--mono); letter-spacing:.08em; text-transform:uppercase; padding:2px 7px; border-radius:4px; background:rgb(56 189 248 / .1); border:1px solid rgb(56 189 248 / .25); }
  .ws-px { display:flex; align-items:baseline; gap:10px; font-family:var(--mono); font-variant-numeric:tabular-nums; }
  .ws-px b { font-size:17px; color:var(--text); }
  .ws-px small { color:var(--faint); font-size:11.5px; font-family:var(--sans); }
  .ws-up { color:var(--up-text); } .ws-down { color:var(--down-text); }
  .ws-spider { display:none; }
  html[data-running="1"] .ws-spider { display:inline-flex; }
  .ws-spider-btn { display:inline-flex; align-items:center; gap:7px; background:var(--surface2); border:1px solid var(--rule2); color:var(--text);
                   border-radius:999px; padding:3px 11px; font:600 12px var(--mono); cursor:pointer; }
  .ws-spider-dot { width:7px; height:7px; border-radius:50%; background:var(--brand); box-shadow:0 0 8px var(--brand); animation:ws-pulse 1.2s ease-in-out infinite; }
  @keyframes ws-pulse { 50% { opacity:.35; } }
  @media (prefers-reduced-motion:reduce) { .ws-spider-dot { animation:none; } }
  .ws-own { margin-left:auto; background:var(--surface2); border:1px solid var(--rule2); color:var(--muted); border-radius:6px; padding:4px 11px; font:500 12px var(--mono); cursor:pointer; transition:border-color .15s, color .15s; }
  .ws-own:hover, .ws-spider-btn:hover { color:var(--brand); border-color:var(--brand); }
  .ws-kpi { display:grid; grid-template-columns:repeat(6, minmax(0, 1fr)); border-bottom:1px solid var(--rule); background:var(--surface2); }
  .ws-kpi[data-public="1"] { grid-template-columns:minmax(0, 1fr); }
  .ws-px[hidden], .ws-tools[hidden] { display:none; }
  .ws-kpi-cell { padding:7px 14px; border-right:1px solid var(--rule); display:flex; flex-direction:column; gap:2px; min-width:0; }
  .ws-kpi-cell:last-child { border-right:0; }
  .ws-kpi-cell span { font:500 10px var(--mono); letter-spacing:.1em; text-transform:uppercase; color:var(--faint); }
  .ws-kpi-cell b { font:600 13.5px var(--mono); color:var(--text); font-variant-numeric:tabular-nums; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  .ws-kpi-cell b.up { color:var(--up-text); } .ws-kpi-cell b.down { color:var(--down-text); } .ws-kpi-cell b.hi { color:var(--amber); }
  .ws-grid { display:grid; grid-template-columns:168px minmax(0, 1fr) 340px; height:calc(100vh - 200px); min-height:580px; }
  .ws-grid[data-list="closed"] { grid-template-columns:28px minmax(0, 1fr) 340px; }
  .ws-left { display:flex; flex-direction:column; border-right:1px solid var(--rule); background:var(--surface); min-height:0; }
  .ws-left-head { display:flex; align-items:center; justify-content:space-between; padding:6px 8px; border-bottom:1px solid var(--rule); background:var(--surface); }
  .ws-left-title { font:600 11px var(--mono); letter-spacing:.08em; text-transform:uppercase; color:var(--silver); }
  .ws-list-toggle { background:var(--surface2); border:1px solid var(--rule); color:var(--muted); border-radius:4px; width:20px; height:20px; padding:0;
                    font:600 13px/1 var(--mono); cursor:pointer; display:inline-flex; align-items:center; justify-content:center; }
  .ws-list-toggle:hover { color:var(--brand); border-color:var(--brand); }
  .ws-grid[data-list="closed"] .ws-left-title, .ws-grid[data-list="closed"] .ws-search-wrap, .ws-grid[data-list="closed"] .ws-list { display:none; }
  .ws-grid[data-list="closed"] .ws-left-head { justify-content:center; padding:6px 0; border-bottom:0; }
  .ws-search-wrap { padding:8px 8px; border-bottom:1px solid var(--rule); background:var(--surface); display:grid; gap:6px; }
  .ws-sort { display:grid; grid-template-columns:repeat(3, 1fr); border:1px solid var(--rule); border-radius:5px; overflow:hidden; background:var(--bg); }
  .ws-sort[data-public="1"] { grid-template-columns:repeat(2, 1fr); }
  .ws-sort button { background:none; border:0; border-right:1px solid var(--rule); color:var(--muted); padding:3px 0; font:600 10.5px var(--mono); letter-spacing:.04em; cursor:pointer; }
  .ws-sort button:last-child { border-right:0; }
  .ws-sort button[aria-pressed="true"] { background:color-mix(in srgb, var(--brand) 16%, var(--surface2)); color:var(--brand); }
  .ws-list, .ws-main, #wsRail { scrollbar-width:thin; scrollbar-color:#252e3b transparent; }
  .ws-list::-webkit-scrollbar, .ws-main::-webkit-scrollbar, #wsRail::-webkit-scrollbar { width:6px; height:6px; }
  .ws-list::-webkit-scrollbar-thumb, .ws-main::-webkit-scrollbar-thumb, #wsRail::-webkit-scrollbar-thumb { background:#252e3b; border-radius:3px; }
  .ws-list::-webkit-scrollbar-track, .ws-main::-webkit-scrollbar-track, #wsRail::-webkit-scrollbar-track { background:transparent; }
  .ws-filter { width:100%; background:var(--bg); color:var(--text); border:1px solid var(--rule); border-radius:6px; padding:6px 10px; font:12.5px var(--mono); outline:none; }
  .ws-filter:focus { border-color:var(--brand); }
  .ws-filter::placeholder { color:var(--faint); }
  .ws-list { flex:1; overflow:auto; min-height:0; }
  .ws-row { display:grid; grid-template-columns:1fr auto; gap:6px; align-items:center; width:100%; padding:6px 10px; border:0;
            border-bottom:1px solid color-mix(in srgb, var(--rule) 55%, transparent); background:none; color:var(--text); font:12.5px var(--mono); text-align:left; cursor:pointer; font-variant-numeric:tabular-nums; transition:background .1s; }
  .ws-row b { font-weight:700; letter-spacing:.02em; }
  .ws-row:hover { background:var(--surface2); }
  .ws-row[aria-current="true"] { background:color-mix(in srgb, var(--brand) 10%, var(--surface2)); box-shadow:inset 3px 0 0 var(--brand); }
  .ws-row .ws-ch { font-size:11.5px; text-align:right; }
  .ws-row .ws-last { color:var(--muted); font-size:11.5px; text-align:right; }
  .ws-row .ws-n { font-size:10.5px; padding:1px 6px; border-radius:4px; background:var(--surface2); border:1px solid var(--rule); color:var(--muted); }
  .ws-row .ws-n.hi { background:rgb(251 191 36 / .14); border-color:rgb(251 191 36 / .4); color:var(--amber); }
  .ws-row[hidden] { display:none; }
  .ws-row .ws-tm { display:none; }
  .ws-main { min-width:0; padding:10px 16px 16px; overflow:auto; background:var(--bg); }
  .ws-tools { display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:8px; padding-bottom:8px; border-bottom:1px solid color-mix(in srgb, var(--rule) 65%, transparent); }
  .ws-seg { display:inline-flex; border:1px solid var(--rule); border-radius:6px; overflow:hidden; background:var(--surface); }
  .ws-seg button { background:none; border:0; border-right:1px solid var(--rule); color:var(--muted); padding:4px 10px; font:600 11.5px var(--mono); cursor:pointer; transition:background .12s, color .12s; }
  .ws-seg button:last-child { border-right:0; }
  .ws-seg[hidden] { display:none; }
  .ws-seg button[aria-pressed="true"] { background:color-mix(in srgb, var(--brand) 16%, var(--surface2)); color:var(--brand); }
  .ws-read { margin-left:auto; color:var(--muted); font:12px var(--mono); font-variant-numeric:tabular-nums; white-space:nowrap; }
  .ws-read b { color:var(--text); font-weight:600; }
  .ws-chart { position:relative; height:410px; }
  .ws-chart .u-over { cursor:crosshair; }
  .ws-chart.ws-chart-tl { height:140px; }
  .ws-rsi { position:relative; height:110px; margin-top:6px; border-top:1px solid var(--rule); padding-top:4px; }
  .ws-rsi[hidden] { display:none; }
  .ws-none { color:var(--muted); padding:30px 6px; margin:0; }
  .ws-sr { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip:rect(0 0 0 0); white-space:nowrap; border:0; }
  .ws-note { color:var(--faint); font-size:11.5px; margin:6px 0 0; }
  .ws-flag { position:absolute; bottom:4px; transform:translateX(-50%); min-width:18px; height:18px; padding:0 4px; border-radius:4px;
             background:var(--surface2); border:1px solid var(--rule2); color:var(--muted); font:700 10px/16px var(--mono); text-align:center; cursor:pointer; z-index:5; }
  .ws-flag.hi { border-color:var(--amber); color:var(--amber); background:rgb(251 191 36 / .12); }
  .ws-flag:hover, .ws-flag:focus-visible { background:var(--brand); color:var(--bg); border-color:var(--brand); }
  .ws-split { position:absolute; top:2px; transform:translateX(-50%); font:600 10.5px var(--mono); color:var(--brand2); pointer-events:none; white-space:nowrap; }
  .ws-tip { position:absolute; z-index:6; max-width:290px; background:var(--surface); border:1px solid var(--rule2); border-radius:8px; padding:8px 10px;
            font-size:12.5px; color:var(--text); pointer-events:none; box-shadow:0 10px 28px rgb(0 0 0 / .6); }
  .ws-tip small { color:var(--faint); display:block; font-family:var(--mono); font-size:11px; }
  .ws-overview { padding-top:12px; }
  .ws-overview .dd-close, .ws-overview .dd-own, .ws-overview .dd-head { display:none; }
  .ws-overview .dd-grid { grid-template-columns:1fr; }
  .ws-hl { list-style:none; margin:0; padding:0; }
  .ws-hl li { display:grid; grid-template-columns:92px 1fr; gap:10px; padding:7px 2px; border-bottom:1px solid color-mix(in srgb, var(--rule) 65%, transparent); font-size:13px; }
  .ws-hl time, .ws-hl small { color:var(--faint); font:11.5px var(--mono); }
  .ws-hl a { color:var(--text); text-decoration:none; } .ws-hl a:hover { color:var(--brand); }
  .ws-pp { width:100%; border-collapse:collapse; font:12.5px var(--mono); font-variant-numeric:tabular-nums; }
  .ws-pp th { text-align:left; color:var(--faint); font-weight:500; padding:6px 8px; border-bottom:1px solid var(--rule); }
  .ws-pp td { padding:6px 8px; border-bottom:1px solid color-mix(in srgb, var(--rule) 65%, transparent); vertical-align:top; }
  .ws-pp .up { color:var(--up-text); } .ws-pp .down { color:var(--down-text); } .ws-pp .none { color:var(--muted); }
  .ws-muted { color:var(--muted); font-size:13px; }
  .ws-rail { display:flex; flex-direction:column; border-left:1px solid var(--rule); background:var(--surface); min-height:0; }
  .ws-rail-top { display:flex; align-items:center; justify-content:space-between; gap:8px; padding:8px 12px; border-bottom:1px solid var(--rule); background:var(--surface); }
  .ws-rail-h { margin:0; font:600 12px var(--mono); letter-spacing:.1em; text-transform:uppercase; color:var(--silver); }
  .ws-rail-filt { display:inline-flex; border:1px solid var(--rule); border-radius:5px; overflow:hidden; background:var(--bg); }
  .ws-rail-filt button { background:none; border:0; border-right:1px solid var(--rule); color:var(--muted); padding:2px 8px; font:600 11px var(--mono); cursor:pointer; }
  .ws-rail-filt button:last-child { border-right:0; }
  .ws-rail-filt button[aria-pressed="true"] { background:color-mix(in srgb, var(--brand) 16%, var(--surface2)); color:var(--brand); }
  #wsRail { flex:1; overflow:auto; min-height:0; }
  .ws-fd { padding:10px 13px; border-bottom:1px solid color-mix(in srgb, var(--rule) 65%, transparent); cursor:pointer; transition:background .1s; }
  .ws-fd:hover { background:var(--surface2); }
  .ws-fd.lit { background:color-mix(in srgb, var(--brand) 10%, var(--surface2)); box-shadow:inset 3px 0 0 var(--brand); }
  .ws-fd header { display:flex; gap:8px; align-items:baseline; flex-wrap:wrap; font:11.5px var(--mono); color:var(--faint); }
  .ws-s { font:600 10px var(--mono); text-transform:uppercase; letter-spacing:.06em; padding:1px 6px; border-radius:4px; background:var(--surface2); border:1px solid var(--rule); color:var(--muted); }
  .ws-s.high { background:rgb(251 191 36 / .14); border-color:rgb(251 191 36 / .4); color:var(--amber); }
  .ws-fd p { margin:5px 0; font-size:13px; line-height:1.42; color:var(--silver); }
  .ws-fd dl { display:grid; grid-template-columns:auto 1fr; gap:2px 10px; margin:5px 0; font-size:11.5px; }
  .ws-fd dt { color:var(--faint); } .ws-fd dd { margin:0; color:var(--text); font-family:var(--mono); font-variant-numeric:tabular-nums; }
  .ws-fd footer { display:flex; justify-content:space-between; gap:8px; font-size:11.5px; color:var(--faint); margin-top:4px; }
  .ws-fd footer a { color:var(--brand2); text-decoration:none; } .ws-fd footer a:hover { text-decoration:underline; }
  .ws-empty { color:var(--muted); padding:14px; margin:0; font-size:13px; }
  @media (max-width:1160px) { .ws-grid { grid-template-columns:168px minmax(0, 1fr); height:auto; } .ws-grid[data-list="closed"] { grid-template-columns:28px minmax(0, 1fr); } .ws-left { max-height:420px; } .ws-rail { grid-column:1 / -1; border-left:0; border-top:1px solid var(--rule); max-height:420px; } }
  @media (max-width:740px) { .ws-grid, .ws-grid[data-list="closed"] { grid-template-columns:1fr; } .ws-left { display:none; } }
"""

# the Workspace in the browser. Reads #wsData; uses the page's openDeepWindow, sectorOk and showTab when present.
JS = r"""
  // ---- Workspace: one company at a glance (dashboard/workspace.py) ----
  (() => {
    const dataEl = document.getElementById("wsData");
    if (!dataEl) return;
    const D = JSON.parse(dataEl.textContent);
    // unpack prices packed by pack_px(): shared date calendar + integer cent deltas back into {d,o,h,l,c,v,pc_last,split}
    if (D.px && D.px.co && Array.isArray(D.px.d)) {
      const cal = D.px.d, out = {};
      for (const [t, p] of Object.entries(D.px.co)) {
        const d = p.i ? p.i.map(k => cal[k]) : p.m ? (() => { const skip = new Set(p.m); return cal.filter((_, k) => !skip.has(k)); })() : cal;
        let prev = 0;
        const cc = p.c.map(v => v == null ? null : (prev += v));
        const rel = a => a ? a.map((v, k) => v == null ? null : ((cc[k] ?? 0) + v) / 100) : d.map(() => null);
        out[t] = { d, c: cc.map(v => v == null ? null : v / 100), o: rel(p.o), h: rel(p.h), l: rel(p.l),
                   v: p.v || d.map(() => null), pc_last: p.pc_last ?? null, split: p.split || {} };
      }
      D.px = out;
    }
    window.wsD = D;   // the Pixel terminal's chart (dashboard/terminal.py) reads the same data instead of parsing it again
    const upCol = () => cssVar("--up") || "#2bb3a3", downCol = () => cssVar("--down") || "#f0703c";   // from the theme
    const $ = id => document.getElementById(id);
    const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
    const cssVar = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
    // The charts draw text on a canvas, so they get the Workspace's font by name (see .ws in the styles).
    const WS_FONT = 'system-ui, -apple-system, BlinkMacSystemFont, "SF Pro Text", "Helvetica Neue", sans-serif';
    const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
    const nice = d => { const [y, m, dd] = d.split("-"); return `${MONTHS[+m - 1]} ${+dd}, ${y}`; };
    const tsOf = d => Date.parse(d + "T00:00:00Z") / 1000;   // a day as uPlot time (seconds, UTC midnight)
    const dayOf = ts => new Date(ts * 1000).toISOString().slice(0, 10);
    const money = v => v == null ? "–" : v.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });

    // what you chose last time (this browser only)
    const SAVE = "crawler.workspace";
    const st = Object.assign({ t: null, range: "6M", mode: "candles", list: "open", ma20: true, ma50: true, ema9: false, bb: false, rsi: false, spy: false, log: false }, (() => { try { return JSON.parse(localStorage.getItem(SAVE) || "{}"); } catch (e) { return {}; } })());
    const save = () => { try { localStorage.setItem(SAVE, JSON.stringify(st)); } catch (e) {} };
    const byT = Object.fromEntries(D.cos.map(c => [c.t, c]));
    const fromHash = () => { const m = location.hash.match(/^#(?:ws|company)\/([^/]+)/); return m && byT[decodeURIComponent(m[1])] ? decodeURIComponent(m[1]) : null; };
    st.t = fromHash() || st.t;   // a link like #ws/NVDA opens that company
    if (!byT[st.t]) st.t = D.cos.length ? D.cos[0].t : null;
    addEventListener("hashchange", () => { const t = fromHash(); if (t && t !== st.t) select(t, true); });

    // ---- the daily change: the last saved close against the close the day before it ----
    function change(t) {
      const p = D.px && D.px[t]; if (!p || !p.c.length) return null;
      const n = p.c.length, last = p.c[n - 1], prev = p.pc_last != null ? p.pc_last : (n > 1 ? p.c[n - 2] : null);
      if (prev == null || !prev) return { last, day: p.d[n - 1] };
      return { last, day: p.d[n - 1], diff: last - prev, pct: (last - prev) / prev * 100 };
    }
    const chText = ch => ch && ch.diff != null ? `<span class="${ch.diff >= 0 ? "ws-up" : "ws-down"}">${ch.diff >= 0 ? "▲" : "▼"} ${Math.abs(ch.pct).toFixed(1)}%</span>` : "";

    // ---- watchlist ----
    const list = $("wsList");
    list.innerHTML = D.cos.map((c, i) => {
      const ch = change(c.t), n = c.high + c.medium + c.low, top = c.high ? "high" : c.medium ? "medium" : c.low ? "low" : "";
      // Slim rail row: ticker and day's change only; full company name stays in title for hover/screen readers.
      return `<button type="button" class="ws-row" tabindex="-1" data-t="${esc(c.t)}" data-s="${esc(c.sector)}" data-i="${i}" data-n="${n}" data-pct="${ch && ch.pct != null ? ch.pct : -9999}" title="${esc(c.name)}${top ? ` · strongest finding: ${top}` : ""}">
        <i class="ws-tm ws-dot ${top}" aria-hidden="true"></i><b>${esc(c.t)}</b><span class="ws-tm ws-sec2">${esc(c.sector)}</span><span class="ws-ch">${chText(ch)}</span><span class="ws-tm ws-tot">${n || ""}</span></button>`;
    }).join("");
    const rows = () => [...list.querySelectorAll(".ws-row")];
    const shownRows = () => rows().filter(r => !r.hidden);
    list.addEventListener("click", ev => { const r = ev.target.closest(".ws-row"); if (r) select(r.dataset.t, true); });
    const flt = $("wsFilter");
    if (flt) flt.addEventListener("input", () => {
      const q = flt.value.trim().toLowerCase();
      rows().forEach(r => { r.hidden = q && !r.dataset.t.toLowerCase().includes(q) && !r.title.toLowerCase().includes(q) && !r.dataset.s.toLowerCase().includes(q); });
    });
    const sortEl = $("wsSort");
    // Public copy has no prices: hide price-only sort/header/chart controls so nothing empty shows.
    const hasPx = Boolean(D.px);
    if (!hasPx) {
      if ($("wsPx")) $("wsPx").hidden = true;
      if (sortEl) {
        sortEl.dataset.public = "1";
        const chgBtn = sortEl.querySelector('button[data-k="chg"]');
        if (chgBtn) chgBtn.hidden = true;
      }
      ["wsRange", "wsMode", "wsOv"].forEach(id => { if ($(id)) $(id).hidden = true; });
      const toolsEl = document.querySelector(".ws-tools");
      if (toolsEl) toolsEl.hidden = true;
    }
    if (sortEl) sortEl.addEventListener("click", ev => {
      const b = ev.target.closest("button"); if (!b) return;
      const k = b.dataset.k;
      sortEl.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b));
      const rs = rows().sort((a, b) => k === "az" ? a.dataset.t.localeCompare(b.dataset.t) : k === "chg" ? (+b.dataset.pct) - (+a.dataset.pct) : (+a.dataset.i) - (+b.dataset.i));
      rs.forEach(r => list.appendChild(r));
    });
    const ovEl = $("wsOv");
    if (ovEl) ovEl.addEventListener("click", ev => {
      const b = ev.target.closest("button"); if (!b) return;
      const k = b.dataset.ov;
      st[k] = !st[k]; save();
      b.setAttribute("aria-pressed", st[k]);
      chart(st.t);
    });
    const railFilt = $("wsRailFilt");
    if (railFilt) railFilt.addEventListener("click", ev => {
      const b = ev.target.closest("button"); if (!b) return;
      const mode = b.dataset.s;
      railFilt.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b));
      $("wsRail").querySelectorAll(".ws-fd").forEach(el => { el.hidden = mode === "high" && !el.querySelector(".ws-s.high"); });
    });
    // Fold/unfold the watchlist rail; state is saved in st.list so it persists across reloads.
    const wsGrid = $("wsGrid"), listToggle = $("wsListToggle");
    function applyList() {
      const open = st.list !== "closed";
      if (wsGrid) wsGrid.dataset.list = open ? "open" : "closed";
      if (listToggle) {
        listToggle.setAttribute("aria-expanded", String(open));
        listToggle.textContent = open ? "‹" : "›";
        const lbl = open ? "Collapse watchlist" : "Expand watchlist";
        listToggle.title = lbl;
        listToggle.setAttribute("aria-label", lbl);
      }
      dispatchEvent(new Event("resize"));
    }
    if (listToggle) listToggle.addEventListener("click", () => { st.list = st.list === "closed" ? "open" : "closed"; save(); applyList(); });
    applyList();
    function step(dir) {
      const s = shownRows(), cur = fromHash() || st.t, i = s.findIndex(r => r.dataset.t === cur);
      const next = s[Math.max(0, Math.min(s.length - 1, (i < 0 ? 0 : i + dir)))];
      if (!next) return;
      select(next.dataset.t, true);
      // Only move keyboard focus to the watchlist row when Overview is visible and the rail is open and on-screen.
      if (document.querySelector('.blk[data-blk="ws"].cur') && st.list !== "closed" && list.offsetParent !== null) next.focus();
    }
    // the page's sector filter (and "pinned") applies to the watchlist too
    window.wsFilter = () => {
      rows().forEach(r => r.hidden = typeof sectorOk === "function" && !sectorOk(r.dataset.s, r.dataset.t));
      const s = shownRows();
      if (s.length && !s.some(r => r.dataset.t === st.t)) select(s[0].dataset.t, false);
    };
    // Single owner for ↑/↓ and j/k on any company page (Overview or deep tab), so stepping works with the rail
    // open, collapsed, or hidden on phones, and a key press never moves two companies.
    document.addEventListener("keydown", ev => {
      if (!/^#(?:ws|company)(?:\/|$)/.test(location.hash)) return;
      if (ev.metaKey || ev.ctrlKey || ev.altKey) return;
      const pal = $("pal"), ddp = $("ddPanel");
      if ((pal && !pal.hidden) || (ddp && !ddp.hidden)) return;
      if (ev.target.closest && ev.target.closest("input, textarea, select, [contenteditable]")) return;
      if (!["ArrowDown", "ArrowUp", "j", "k"].includes(ev.key)) return;
      ev.preventDefault();
      step(ev.key === "ArrowDown" || ev.key === "j" ? 1 : -1);
    });

    // ---- one company ----
    window.wsSelect = t => { if (byT[t] && t !== st.t) select(t, false); };   // the company page (dashboard/static/site.js) picks the company
    function select(t, user) {
      if (!byT[t]) return;
      st.t = t; save();
      rows().forEach(r => { const on = r.dataset.t === t; r.setAttribute("aria-current", on ? "true" : "false"); r.tabIndex = on ? 0 : -1; });   // Tab lands on the chosen row; arrows move
      const c = byT[t], ch = change(t);
      $("wsTk").textContent = t; $("wsName").textContent = c.name; $("wsSec").textContent = c.sector;
      $("wsPx").innerHTML = ch ? `<b>${money(ch.last)}</b>${ch.diff != null ? `<span class="${ch.diff >= 0 ? "ws-up" : "ws-down"}">${ch.diff >= 0 ? "▲ +" : "▼ −"}${money(Math.abs(ch.diff))} (${Math.abs(ch.pct).toFixed(1)}%)</span>` : ""}<small>close ${nice(ch.day)}</small>`
                               : `<small>${D.px ? "No prices saved yet" : ""}</small>`;
      renderKpi(t, c, ch);
      rail(t); overviewBlocks(t); chart(t);
      dispatchEvent(new CustomEvent("ws:select", { detail: t }));   // the Pixel terminal's chart follows
      // keep the chosen row in view inside the watchlist (without scrolling the page itself)
      const r = list.querySelector(`.ws-row[data-t="${CSS.escape(t)}"]`);
      if (r && (r.offsetTop < list.scrollTop || r.offsetTop + r.offsetHeight > list.scrollTop + list.clientHeight)) list.scrollTop = r.offsetTop - list.clientHeight / 3;
      // Preserve any deep tab (e.g. /owners) when stepping companies, so ↑/↓ and j/k stay on the same tab.
      const parts = location.hash.slice(1).split("/");
      const tabSuffix = parts[0] === "company" && parts[2] ? "/" + parts.slice(2).join("/") : "";
      const want = "#company/" + encodeURIComponent(t) + tabSuffix;
      if (user && (location.hash.startsWith("#company/") || location.hash === "#ws") && location.hash !== want) location.hash = want;
      else if (location.hash.startsWith("#ws")) history.replaceState(null, "", want);
    }
    $("wsOwn").addEventListener("click", () => { if (window.openDeepWindow) openDeepWindow(st.t); });
    document.querySelectorAll("[data-tab-go]").forEach(b => b.addEventListener("click", () => window.showTab && showTab(b.dataset.tabGo)));

    let _sdCache = null;
    function getSiteData() {
      if (_sdCache) return _sdCache;
      const el = document.getElementById("siteData");
      if (!el) return null;
      try { _sdCache = JSON.parse(el.textContent); } catch { return null; }
      return _sdCache;
    }
    function renderKpi(t, c, ch) {
      const el = $("wsKpi"); if (!el) return;
      const sd = getSiteData();
      const stCo = sd?.stats?.co?.[t], fs = D.fd[t] || [], hi = c.high || 0;
      const sig = ["Argus Signals", `${fs.length} total${hi ? ` · ${hi} high` : ""}`, hi ? "hi" : ""];
      if (!hasPx) {
        el.dataset.public = "1";
        el.innerHTML = `<div class="ws-kpi-cell"><span>${sig[0]}</span><b class="${sig[2]}">${sig[1]}</b></div>`;
        return;
      }
      const fmtPct = v => v == null ? "—" : `${v >= 0 ? "+" : "−"}${Math.abs(v * 100).toFixed(1)}%`;
      const cls = v => v == null ? "" : v >= 0 ? "up" : "down";
      const dd = stCo?.drawdown_1y?.dd ?? stCo?.drawdown_1y?.drawdown ?? stCo?.dd_1y;
      el.innerHTML = [
        ["1D Change", ch && ch.pct != null ? `${ch.diff >= 0 ? "+" : "−"}${Math.abs(ch.pct).toFixed(2)}%` : "—", ch && ch.diff != null ? (ch.diff >= 0 ? "up" : "down") : ""],
        ["1Y Return", fmtPct(stCo?.return_1y), cls(stCo?.return_1y)],
        ["30D Vol", stCo?.vol_30 != null ? `${(stCo.vol_30 * 100).toFixed(1)}%` : "—", ""],
        ["Beta vs SPY", stCo?.beta != null ? stCo.beta.toFixed(2) : "—", ""],
        ["1Y Max DD", dd != null ? `${(dd * 100).toFixed(1)}%` : "—", dd != null ? "down" : ""],
        sig,
      ].map(([k, v, cl]) => `<div class="ws-kpi-cell"><span>${k}</span><b class="${cl}">${v}</b></div>`).join("");
    }
    addEventListener("DOMContentLoaded", () => { if (st.t && byT[st.t]) renderKpi(st.t, byT[st.t], change(st.t)); });

    // ---- findings rail ----
    function rail(t) {
      const fs = D.fd[t] || [];
      $("wsRailH").textContent = fs.length ? `Findings ${fs.length}` : "Findings";
      $("wsRail").innerHTML = fs.length ? fs.map((f, i) => `<article class="ws-fd" data-i="${i}" data-d="${f.d}" tabindex="0">
          <header><span class="ws-s ${f.s}">${f.s}</span><time>${nice(f.d)}</time><span>${esc(f.title)}</span></header>
          <p>${esc(f.text)}</p>
          ${f.nums.length ? `<dl>${f.nums.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("")}</dl>` : ""}
          <footer>${f.link ? `<a href="${esc(f.link)}" target="_blank" rel="noopener">Source</a>` : "<span></span>"}<small title="${esc(f.why)}">${esc(D.kinds[f.k] || "")}</small></footer>
        </article>`).join("") : `<p class="ws-empty">No findings for ${esc(t)} yet.</p>`;
    }
    $("wsRail").addEventListener("click", ev => {
      if (ev.target.closest("a")) return;
      const card = ev.target.closest(".ws-fd"); if (card) light(card.dataset.d, true);
    });
    function light(d, fromRail) {   // a finding's date: highlight its cards, and point the chart at it
      document.querySelectorAll("#wsRail .ws-fd").forEach(c => c.classList.toggle("lit", c.dataset.d === d));
      const first = document.querySelector(`#wsRail .ws-fd[data-d="${d}"]`);
      if (first && !fromRail) first.scrollIntoView({ block: "nearest", behavior: "smooth" });
      if (fromRail && tvChart && px) {
        const idx = px.d.indexOf(d);
        if (idx >= 0) {
          const lo = Math.max(0, idx - 30), hi = Math.min(px.d.length - 1, idx + 30);
          try { tvChart.timeScale().setVisibleRange({ from: px.d[lo], to: px.d[hi] }); } catch {}
        }
      } else if (fromRail && plot) {
        const ts = tsOf(d), [x0, x1] = [plot.scales.x.min, plot.scales.x.max];
        if (ts < x0 || ts > x1) {
          if (hasPx) { st.range = "All"; save(); setRange(); }
          else if (xs.length) plot.setScale("x", { min: xs[0], max: xs[xs.length - 1] });
        }
        plot.setCursor({ left: plot.valToPos(ts, "x"), top: plot.bbox.height / devicePixelRatio / 2 });
      }
    }

    // ---- Overview blocks under the chart: only the deep-dive blocks tagged "overview" (e.g. Signal timeline).
    // Every other block folds into the matching outer company tab in site.js; "Own window" still shows them all.
    function overviewBlocks(t) {
      const box = $("wsOverview"); if (!box) return;
      const html = window.deepDiveHtml ? window.deepDiveHtml(t) : "";
      if (!html) { box.innerHTML = ""; return; }
      const tpl = document.createElement("template");
      tpl.innerHTML = html;
      const keep = [...tpl.content.querySelectorAll('[data-ws="overview"]')].map(b => b.outerHTML).join("");
      box.innerHTML = keep ? `<div class="dd-grid">${keep}</div>` : "";
    }
    // Headlines box for a company, exposed for the News outer tab in site.js (titles and links only, never article text).
    window.wsHeadlinesHtml = t => {
      const hl = (D.hl || {})[t] || [];
      if (!hasPx && !hl.length) return "";
      const body = hl.length
        ? `<h4>Headlines <small>titles and links only, newest first</small></h4><ul class="ws-hl">${hl.map(h =>
            `<li><time>${h.d ? nice(h.d) : ""}</time><span><a href="${esc(h.link)}" target="_blank" rel="noopener">${esc(h.title)}</a> <small>${esc(h.source)}</small></span></li>`).join("")}</ul>`
        : `<h4>Headlines</h4><p class="ws-muted">No headlines naming ${esc(t)} saved${D.px ? "" : " on this copy of the page"}.</p>`;
      return `<div class="dd-b">${body}</div>`;
    };

    // ---- the price chart (TradingView Lightweight Charts, with uPlot fallback) ----
    let plot = null, tvChart = null, tvRsi = null, px = null, xs = [], flagEls = [], tip = null, sumTimer = null;
    const RANGE_DAYS = { "1M": 31, "3M": 92, "6M": 183, "1Y": 366 };
    function setTvRange() {
      document.querySelectorAll("#wsRange button").forEach(b => b.setAttribute("aria-pressed", b.dataset.r === st.range));
      if (!tvChart || !px || !px.d.length) return;
      const span = RANGE_DAYS[st.range];
      if (!span) { tvChart.timeScale().fitContent(); if (tvRsi) tvRsi.timeScale().fitContent(); return; }
      const endTs = tsOf(px.d[px.d.length - 1]), startDay = dayOf(endTs - span * 86400);
      const from = px.d.find(d => d >= startDay) || px.d[0];
      const rng = { from, to: px.d[px.d.length - 1] };
      try { tvChart.timeScale().setVisibleRange(rng); if (tvRsi) tvRsi.timeScale().setVisibleRange(rng); } catch { tvChart.timeScale().fitContent(); }
    }
    // the chart in words, for screen readers: the visible days' first and last close, change, low, high, flags
    function summarize() {
      const el = $("wsSum"); if (!el) return;
      if (!plot || !px) { el.textContent = ""; return; }
      const [a, b] = [plot.scales.x.min, plot.scales.x.max];
      const idx = xs.map((x, i) => i).filter(i => xs[i] >= a && xs[i] <= b);
      if (!idx.length) { el.textContent = ""; return; }
      const i0 = idx[0], i1 = idx[idx.length - 1], first = px.c[i0], last = px.c[i1];
      const lows = idx.map(i => px.l[i] != null ? px.l[i] : px.c[i]), highs = idx.map(i => px.h[i] != null ? px.h[i] : px.c[i]);
      const flagged = new Set((D.fd[st.t] || []).map(f => f.d).filter(d => d >= px.d[i0] && d <= px.d[i1])).size;
      const pct = first ? (last - first) / first * 100 : 0;
      el.textContent = `${st.t} daily prices, ${nice(px.d[i0])} to ${nice(px.d[i1])}: from ${money(first)} to ${money(last)} `
        + `(${pct >= 0 ? "+" : "−"}${Math.abs(pct).toFixed(1)}%); low ${money(Math.min(...lows))}, high ${money(Math.max(...highs))}; `
        + `${flagged} date${flagged === 1 ? "" : "s"} with findings (listed under Findings).`;
    }

    function setRange() {
      if (tvChart) return setTvRange();
      document.querySelectorAll("#wsRange button").forEach(b => b.setAttribute("aria-pressed", b.dataset.r === st.range));
      if (!plot || !xs.length) return;
      const max = xs[xs.length - 1], days = RANGE_DAYS[st.range];
      plot.setScale("x", { min: days ? Math.max(xs[0], max - days * 86400) : xs[0], max: max + 86400 / 2 });   // the setScale hook updates the summary once the chart has settled
    }
    document.querySelectorAll("#wsRange button").forEach(b => b.addEventListener("click", () => { st.range = b.dataset.r; save(); setRange(); }));
    document.querySelectorAll("#wsMode button").forEach(b => b.addEventListener("click", () => { st.mode = b.dataset.m; save(); chart(st.t); }));

    // the price scale follows what's on screen: uPlot gives the lowest and highest value of the visible days across
    // the series, and two invisible series (each day's low and high) make that the candles' range, not just the closes
    const yRange = (u, lo, hi) => {
      if (lo == null || hi == null) return [0, 1];
      const pad = (hi - lo) * 0.08 || hi * 0.02 || 1;
      return [lo - (hi - lo) * 0.3 - pad, hi + pad];   // the bottom fifth or so: the volume bars and the flags
    };

    // volume: thin bars along the bottom fifth of the chart, faint, teal on an up day and orange on a down one.
    // Their own scale (the most traded day on screen fills the band); a day with no saved volume has no bar.
    function drawVolume(u) {
      if (!px.v) return;
      const ctx = u.ctx, dpr = devicePixelRatio, [a, b] = [u.scales.x.min, u.scales.x.max];
      let top = 0;
      for (let i = 0; i < xs.length; i++) if (xs[i] >= a && xs[i] <= b && px.v[i] != null) top = Math.max(top, px.v[i]);
      if (!top) return;
      const vis = xs.filter(x => x >= a && x <= b).length || 1, w = Math.max(1 * dpr, Math.min(11 * dpr, u.bbox.width / vis * 0.62));
      const band = u.bbox.height * 0.18, base = u.bbox.top + u.bbox.height, UP = upCol(), DOWN = downCol();
      ctx.save(); ctx.globalAlpha = 0.32;
      ctx.beginPath(); ctx.rect(u.bbox.left, u.bbox.top, u.bbox.width, u.bbox.height); ctx.clip();
      for (let i = 0; i < xs.length; i++) {
        if (px.v[i] == null || xs[i] < a - 86400 || xs[i] > b + 86400) continue;
        const o = px.o[i] != null ? px.o[i] : px.c[i], hgt = Math.max(dpr, px.v[i] / top * band);
        ctx.fillStyle = px.c[i] >= o ? UP : DOWN;
        ctx.fillRect(u.valToPos(xs[i], "x", true) - w / 2, base - hgt, w, hgt);
      }
      ctx.restore();
    }

    function drawCandles(u) {
      if (st.mode !== "candles") return;
      const ctx = u.ctx, dpr = devicePixelRatio;
      const [a, b] = [u.scales.x.min, u.scales.x.max];
      const vis = xs.filter(x => x >= a && x <= b).length || 1;
      const w = Math.max(1 * dpr, Math.min(11 * dpr, u.bbox.width / vis * 0.62));
      const UP = upCol(), DOWN = downCol();
      ctx.save();
      ctx.beginPath(); ctx.rect(u.bbox.left, u.bbox.top, u.bbox.width, u.bbox.height); ctx.clip();
      for (let i = 0; i < xs.length; i++) {
        if (xs[i] < a - 86400 || xs[i] > b + 86400) continue;
        const c = px.c[i], o = px.o[i] != null ? px.o[i] : c, h = px.h[i] != null ? px.h[i] : Math.max(o, c), l = px.l[i] != null ? px.l[i] : Math.min(o, c);
        const x = u.valToPos(xs[i], "x", true), col = c >= o ? UP : DOWN;
        ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = Math.max(1, dpr);
        ctx.beginPath(); ctx.moveTo(Math.round(x) + .5, u.valToPos(h, "y", true)); ctx.lineTo(Math.round(x) + .5, u.valToPos(l, "y", true)); ctx.stroke();
        const yo = u.valToPos(o, "y", true), yc = u.valToPos(c, "y", true);
        ctx.fillRect(x - w / 2, Math.min(yo, yc), w, Math.max(Math.abs(yc - yo), dpr));
      }
      ctx.restore();
    }

    // flags: one per finding date, as small buttons laid over the chart (so they can be hovered, clicked and tabbed to)
    function placeFlags(u) {
      const [a, b] = [u.scales.x.min, u.scales.x.max];
      const rowEnd = [];   // flags too close to the one before go up a row, so none hides another
      flagEls.slice().sort((p, q) => p.dataset.ts - q.dataset.ts).forEach(f => {
        const ts = +f.dataset.ts, on = ts >= a && ts <= b;
        f.style.display = on ? "" : "none";
        if (!on) return;
        const x = u.valToPos(ts, "x");
        f.style.left = x + "px";
        if (f.classList.contains("ws-split")) return;
        let row = 0;
        while (row < 2 && rowEnd[row] != null && x - rowEnd[row] < 22) row++;   // at most three rows
        rowEnd[row] = x;
        f.style.bottom = (4 + row * 21) + "px";
      });
    }
    function makeFlags(u, t) {
      const fs = D.fd[t] || [], days = {};
      fs.forEach(f => (days[f.d] = days[f.d] || []).push(f));
      flagEls = Object.entries(days).map(([d, items]) => {
        const el = document.createElement("button");
        el.type = "button"; el.tabIndex = -1;   // mouse only: the same findings are in the rail, which the keyboard reaches
        el.className = "ws-flag" + (items.some(f => f.s === "high") ? " hi" : "");
        el.dataset.ts = tsOf(d); el.dataset.d = d;
        el.textContent = items.length > 1 ? items.length : items[0].k;
        el.setAttribute("aria-label", `${nice(d)}: ${items.map(f => f.s + " " + f.title).join("; ")}`);
        el.addEventListener("mouseenter", () => showTip(el, d, items));
        el.addEventListener("focus", () => showTip(el, d, items));
        el.addEventListener("mouseleave", hideTip); el.addEventListener("blur", hideTip);
        el.addEventListener("click", ev => { ev.stopPropagation(); light(d, false); });
        u.over.appendChild(el);
        return el;
      });
      // split days: a label so the jump isn't read as a move
      Object.entries((px && px.split) || {}).forEach(([d, f]) => {
        const el = document.createElement("span");
        el.className = "ws-flag-split ws-split"; el.dataset.ts = tsOf(d);
        el.textContent = `${f >= 1 ? `${+f}-for-1` : `1-for-${+(1 / f).toFixed(2)}`} split`;
        u.over.appendChild(el); flagEls.push(el);
      });
    }
    function showTip(el, d, items) {
      hideTip();
      tip = document.createElement("div"); tip.className = "ws-tip";
      tip.innerHTML = `<small>${nice(d)}</small>` + items.map(f => `<div><b>${esc(f.s)}</b> · ${esc(f.text)}</div>`).join("");
      $("wsChart").appendChild(tip);
      const box = $("wsChart").getBoundingClientRect(), r = el.getBoundingClientRect();
      tip.style.left = Math.min(box.width - 290, Math.max(0, r.left - box.left - 20)) + "px";
      tip.style.bottom = (box.bottom - r.top + 6) + "px";
    }
    function hideTip() { if (tip) { tip.remove(); tip = null; } }

    function readout(u) {
      const i = u.cursor.idx, el = $("wsRead");
      if (i == null || !px) { el.innerHTML = ""; return; }
      const prev = i > 0 ? px.c[i - 1] : null, c = px.c[i];
      const ch = prev ? `<span class="${c >= prev ? "ws-up" : "ws-down"}">${c >= prev ? "+" : "−"}${Math.abs((c - prev) / prev * 100).toFixed(2)}%</span>` : "";
      const vol = px.v && px.v[i] != null ? ` &nbsp;Vol <b>${px.v[i] >= 1e6 ? (px.v[i] / 1e6).toFixed(1) + "M" : px.v[i].toLocaleString("en-US")}</b>` : "";
      el.innerHTML = `${nice(px.d[i])} &nbsp;O <b>${money(px.o[i])}</b> H <b>${money(px.h[i])}</b> L <b>${money(px.l[i])}</b> C <b>${money(c)}</b>${vol} ${ch}`;
    }

    // a split (marked on the first day at the new price) makes every earlier price look N times higher. For the
    // chart only, days before a split are divided by its factor, so the line compares like with like; the saved
    // prices never change, and the note under the chart says which split was adjusted for.
    function splitAdjusted(p) {
      const splits = Object.entries(p.split || {}).filter(([, f]) => f && f !== 1);
      if (!splits.length) return { ...p, adjusted: [] };
      const div = p.d.map(d => splits.reduce((m, [day, f]) => d < day ? m * f : m, 1));
      const by = arr => arr.map((v, i) => v == null ? null : v / div[i]);
      return { ...p, o: by(p.o), h: by(p.h), l: by(p.l), c: by(p.c), v: p.v && p.v.map((v, i) => v == null ? null : v * div[i]), adjusted: splits };
    }

    // no prices (the public copy, or none saved yet): the findings alone, flagged on a time axis from a month before
    // the first to today, so when things happened is still visible. Nothing is drawn where a price would be.
    function timeline(t, box, note) {
      const fs = D.fd[t], days = fs.map(f => tsOf(f.d));
      const end = Math.floor(Date.now() / 86400000) * 86400, start = Math.min(...days) - 31 * 86400;
      xs = []; for (let x = start; x <= end; x += 86400) xs.push(x);
      const axis = cssVar("--dim") || "#93a4b3", grid = cssVar("--line") || "#2a3a4a";
      box.classList.add("ws-chart-tl");
      $("wsMode").hidden = true;   // candles or a line mean nothing without prices
      plot = new uPlot({
        width: Math.max(300, box.clientWidth), height: 130,
        scales: { x: { time: true }, y: { range: [0, 1] } },
        series: [{}, { stroke: "transparent", points: { show: false } }],
        axes: [{ stroke: axis, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid, width: 1 }, font: `11px ${cssVar("--sans") || "system-ui"}` }, { show: false }],
        cursor: { drag: { x: true, y: false, setScale: true }, points: { show: false }, y: false }, legend: { show: false },
        hooks: { draw: [placeFlags], setScale: [placeFlags] },
      }, [xs, xs.map(() => null)], box);
      makeFlags(plot, t); placeFlags(plot); requestAnimationFrame(() => plot && placeFlags(plot));
      plot.over.addEventListener("dblclick", () => setTimeout(() => plot && plot.setScale("x", { min: xs[0], max: xs[xs.length - 1] }), 0));
      $("wsRead").innerHTML = "";
      $("wsSum").textContent = `${t}: ${fs.length} finding${fs.length === 1 ? "" : "s"} between ${nice(dayOf(Math.min(...days)))} and ${nice(dayOf(Math.max(...days)))}, listed under Findings.`;
      note.textContent = (D.px ? `No prices saved for ${t} yet: they fill in from the next check. ` : "No prices on this copy of the page. ")
        + "Each flag is a finding on the day it's dated; hover to read it, click to find it on the right.";
    }

    function chart(t) {
      const box = $("wsChart"), rsiBox = $("wsRsi"), note = $("wsNote");
      if (tvRsi) { tvRsi.remove(); tvRsi = null; }
      if (rsiBox) { rsiBox.innerHTML = ""; rsiBox.hidden = true; }
      if (tvChart) { tvChart.remove(); tvChart = null; }
      if (plot) { plot.destroy(); plot = null; }
      box.innerHTML = ""; hideTip(); flagEls = []; box.classList.remove("ws-chart-tl"); $("wsMode").hidden = !hasPx;
      box.removeAttribute("aria-hidden");
      document.querySelectorAll("#wsMode button").forEach(b => b.setAttribute("aria-pressed", b.dataset.m === st.mode));
      document.querySelectorAll("#wsOv button").forEach(b => b.setAttribute("aria-pressed", !!st[b.dataset.ov]));
      px = D.px && D.px[t] ? splitAdjusted(D.px[t]) : null;
      if ((!px || px.d.length < 2) && typeof uPlot !== "undefined" && (D.fd[t] || []).length) return timeline(t, box, note);
      if (!px || px.d.length < 2 || (typeof LightweightCharts === "undefined" && typeof uPlot === "undefined")) {
        const fs = D.fd[t] || [];
        box.innerHTML = `<p class="ws-none">${!D.px ? "No prices on this copy of the page." : `No prices saved for ${esc(t)} yet: they fill in from the next check.`}</p>`;
        note.textContent = fs.length ? `Findings, newest first: ${[...fs].sort((a, b) => b.d.localeCompare(a.d)).map(f => nice(f.d)).join(" · ")}` : "";
        $("wsRead").innerHTML = ""; summarize();
        return;
      }
      xs = px.d.map(tsOf);
      const sma = (arr, n) => arr.map((_, i) => {
        if (i < n - 1) return null;
        let s = 0, cnt = 0;
        for (let j = i - n + 1; j <= i; j++) if (arr[j] != null) { s += arr[j]; cnt++; }
        return cnt === n ? s / n : null;
      });
      const ema = (arr, n) => {
        const k = 2 / (n + 1), out = []; let prev = null;
        for (let i = 0; i < arr.length; i++) {
          const v = arr[i];
          if (v == null) { out.push(null); continue; }
          prev = prev == null ? v : v * k + prev * (1 - k);
          out.push(i >= n - 1 ? prev : null);
        }
        return out;
      };
      const bb20 = arr => {
        const up = [], lo = [];
        for (let i = 0; i < arr.length; i++) {
          if (i < 19) { up.push(null); lo.push(null); continue; }
          const sl = arr.slice(i - 19, i + 1).filter(v => v != null);
          if (sl.length < 20) { up.push(null); lo.push(null); continue; }
          const m = sl.reduce((a, b) => a + b, 0) / 20;
          const sd = Math.sqrt(sl.reduce((a, b) => a + (b - m) ** 2, 0) / 20);
          up.push(m + 2 * sd); lo.push(m - 2 * sd);
        }
        return [up, lo];
      };
      const rsi14 = arr => {
        const out = arr.map(() => null); let ag = 0, al = 0;
        for (let i = 1; i < arr.length; i++) {
          if (arr[i] == null || arr[i - 1] == null) continue;
          const diff = arr[i] - arr[i - 1], g = diff > 0 ? diff : 0, l = diff < 0 ? -diff : 0;
          if (i <= 14) { ag += g / 14; al += l / 14; if (i === 14) out[i] = al === 0 ? 100 : 100 - 100 / (1 + ag / al); }
          else { ag = (ag * 13 + g) / 14; al = (al * 13 + l) / 14; out[i] = al === 0 ? 100 : 100 - 100 / (1 + ag / al); }
        }
        return out;
      };
      const ma20 = st.ma20 ? sma(px.c, 20) : px.c.map(() => null);
      const ma50 = st.ma50 ? sma(px.c, 50) : px.c.map(() => null);

      if (typeof LightweightCharts !== "undefined") {
        const UP = upCol(), DOWN = downCol();
        const scaleMode = st.spy ? 2 : (st.log ? 1 : 0);   // 2 = Percentage when +SPY is on, 1 = Log, 0 = Normal
        tvChart = LightweightCharts.createChart(box, {
          width: Math.max(300, box.clientWidth), height: box.clientHeight || 410,
          layout: { background: { type: "solid", color: cssVar("--bg") || "#080b10" }, textColor: cssVar("--muted") || "#94a3b8", fontFamily: WS_FONT, fontSize: 11 },
          grid: { vertLines: { color: "#131922" }, horzLines: { color: "#131922" } },
          crosshair: { mode: 0, vertLine: { color: "#38bdf8", width: 1, style: 2, labelBackgroundColor: "#161d27" }, horzLine: { color: "#38bdf8", width: 1, style: 2, labelBackgroundColor: "#161d27" } },
          rightPriceScale: { borderColor: "#252e3b", mode: scaleMode, scaleMargins: { top: 0.08, bottom: 0.22 } },
          timeScale: { borderColor: "#252e3b", rightOffset: 6, barSpacing: 7 },
        });
        let mainSeries;
        const byDay = {};
        if (st.mode === "candles" && !st.spy) {
          mainSeries = tvChart.addCandlestickSeries({ upColor: UP, downColor: DOWN, borderUpColor: UP, borderDownColor: DOWN, wickUpColor: UP, wickDownColor: DOWN });
          const cData = px.d.map((d, i) => {
            const c = px.c[i], o = px.o[i] != null ? px.o[i] : c, h = px.h[i] != null ? px.h[i] : Math.max(o, c), l = px.l[i] != null ? px.l[i] : Math.min(o, c);
            byDay[d] = { i, o, h, l, c, v: px.v?.[i] };
            return { time: d, open: o, high: h, low: l, close: c };
          });
          mainSeries.setData(cData);
        } else {
          mainSeries = tvChart.addAreaSeries({ lineColor: "#00e5b0", topColor: "rgba(0, 229, 176, 0.20)", bottomColor: "rgba(0, 229, 176, 0.0)", lineWidth: 2 });
          const lData = px.d.map((d, i) => { byDay[d] = { i, o: px.o[i], h: px.h[i], l: px.l[i], c: px.c[i], v: px.v?.[i] }; return { time: d, value: px.c[i] }; });
          mainSeries.setData(lData);
        }
        // Volume histogram at bottom 18%
        if (px.v && px.v.some(v => v != null)) {
          const volSeries = tvChart.addHistogramSeries({ priceFormat: { type: "volume" }, priceScaleId: "" });
          volSeries.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
          volSeries.setData(px.d.map((d, i) => {
            const v = px.v[i]; if (v == null) return null;
            const up = px.c[i] >= (px.o[i] != null ? px.o[i] : px.c[i]);
            return { time: d, value: v, color: up ? "rgba(43, 179, 163, 0.28)" : "rgba(240, 112, 60, 0.28)" };
          }).filter(Boolean));
        }
        // Technical Overlays
        const addOv = (vals, color, width = 1.4, lineStyle = 0) => {
          const sr = tvChart.addLineSeries({ color, lineWidth: width, lineStyle, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
          sr.setData(px.d.map((d, i) => vals[i] != null ? { time: d, value: vals[i] } : null).filter(Boolean));
        };
        if (st.ma20 && !st.spy) addOv(ma20, "#38bdf8", 1.4);
        if (st.ma50 && !st.spy) addOv(ma50, "#fbbf24", 1.4);
        if (st.ema9 && !st.spy) addOv(ema(px.c, 9), "#a78bfa", 1.3);
        if (st.bb && !st.spy) { const [upB, loB] = bb20(px.c); addOv(upB, "#64748b", 1, 2); addOv(loB, "#64748b", 1, 2); }
        if (st.spy) {
          const sd = getSiteData();
          if (sd?.stats?.days && sd?.stats?.spy) {
            const spySr = tvChart.addLineSeries({ color: "#94a3b8", lineWidth: 1.6, lineStyle: 2, priceLineVisible: false, lastValueVisible: true });
            spySr.setData(sd.stats.days.map((d, i) => sd.stats.spy[i] != null ? { time: d, value: sd.stats.spy[i] } : null).filter(Boolean));
          }
        }
        // Argus Finding markers on exact trading dates
        const fs = D.fd[t] || [], daySet = new Set(px.d), fByDay = {};
        fs.forEach(f => { if (daySet.has(f.d)) (fByDay[f.d] = fByDay[f.d] || []).push(f); });
        const markers = Object.entries(fByDay).sort(([a], [b]) => a.localeCompare(b)).map(([d, items]) => {
          const hi = items.some(f => f.s === "high");
          return { time: d, position: "belowBar", color: hi ? "#fbbf24" : "#38bdf8", shape: hi ? "arrowUp" : "circle", text: items.length > 1 ? `${items.length}` : items[0].k };
        });
        if (markers.length) mainSeries.setMarkers(markers);

        // Optional RSI (14) synchronized sub-pane
        if (st.rsi && rsiBox) {
          rsiBox.hidden = false;
          const rVals = rsi14(px.c);
          tvRsi = LightweightCharts.createChart(rsiBox, {
            width: Math.max(300, rsiBox.clientWidth), height: 104,
            layout: { background: { type: "solid", color: cssVar("--bg") || "#080b10" }, textColor: cssVar("--muted") || "#94a3b8", fontFamily: WS_FONT, fontSize: 10 },
            grid: { vertLines: { color: "#131922" }, horzLines: { color: "#131922" } },
            rightPriceScale: { borderColor: "#252e3b", scaleMargins: { top: 0.1, bottom: 0.1 } },
            timeScale: { borderColor: "#252e3b", visible: false, rightOffset: 6, barSpacing: 7 },
          });
          const rSr = tvRsi.addLineSeries({ color: "#00e5b0", lineWidth: 1.5, priceLineVisible: false });
          rSr.setData(px.d.map((d, i) => rVals[i] != null ? { time: d, value: rVals[i] } : null).filter(Boolean));
          rSr.createPriceLine({ price: 70, color: "rgba(240,112,60,0.45)", lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: "70" });
          rSr.createPriceLine({ price: 30, color: "rgba(43,179,163,0.45)", lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: "30" });
          tvChart.timeScale().subscribeVisibleLogicalRangeChange(r => { if (r && tvRsi) tvRsi.timeScale().setVisibleLogicalRange(r); });
        }

        tvChart.subscribeCrosshairMove(param => {
          const el = $("wsRead"); if (!el) return;
          if (!param || !param.time || !byDay[param.time]) { el.innerHTML = ""; return; }
          const row = byDay[param.time], prev = row.i > 0 ? px.c[row.i - 1] : null;
          const pct = prev ? (row.c - prev) / prev * 100 : null;
          const vol = row.v != null ? ` · Vol ${(row.v >= 1e6 ? (row.v / 1e6).toFixed(1) + "M" : Math.round(row.v / 1e3) + "K")}` : "";
          el.innerHTML = `<b>${nice(param.time)}</b> · O ${money(row.o)} H ${money(row.h)} L ${money(row.l)} C <b>${money(row.c)}</b>`
            + (pct != null ? ` <span class="${pct >= 0 ? "ws-up" : "ws-down"}">${pct >= 0 ? "▲ +" : "▼ −"}${Math.abs(pct).toFixed(1)}%</span>` : "") + vol;
        });
        tvChart.subscribeClick(param => { if (param?.time && fByDay[param.time]) light(param.time, false); });
        box.addEventListener("dblclick", () => setTvRange());
        setTvRange();
        const adj = px.adjusted.map(([d, f]) => `split-adjusted prior to ${nice(d)} (${+f >= 1 ? `${+f}:1` : `1:${+(1 / f).toFixed(2)}`})`).join("; ");
        const activeOv = [st.ma20 && "MA20", st.ma50 && "MA50", st.ema9 && "EMA9", st.bb && "BB(20,2)", st.rsi && "RSI(14)", st.spy && "+SPY (%)", st.log && "Log"].filter(Boolean).join(" · ");
        note.textContent = (adj ? `${adj} · ` : "") + `TradingView Lightweight Charts${activeOv ? ` · ${activeOv}` : ""} · Scroll to zoom, drag to pan, double-click to reset`;
        return;
      }
      const grid = "#161d27", axis = cssVar("--muted") || "#94a3b8", mono = WS_FONT;
      const opts = {
        width: Math.max(300, box.clientWidth), height: box.clientHeight || 420,
        scales: { x: { time: true }, y: { auto: true, range: yRange } },
        series: [{},
                 { label: "Close", stroke: st.mode === "line" ? "#00e5b0" : "transparent",
                   fill: st.mode === "line" ? "rgba(0,229,176,0.08)" : undefined, width: 2, points: { show: false }, spanGaps: false },
                 { label: "Low", stroke: "transparent", points: { show: false } },
                 { label: "High", stroke: "transparent", points: { show: false } },
                 { label: "MA20", stroke: "#38bdf8", width: 1.3, points: { show: false }, spanGaps: true },
                 { label: "MA50", stroke: "#fbbf24", width: 1.3, points: { show: false }, spanGaps: true }],
        axes: [
          { stroke: axis, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid, width: 1 }, font: `11px ${mono}` },
          { stroke: axis, grid: { stroke: grid, width: 1 }, ticks: { stroke: grid, width: 1 }, size: 62, side: 1,
            values: (u, v) => v.map(x => money(x)), font: `11px ${mono}` },
        ],
        cursor: { drag: { x: true, y: false, setScale: true }, points: { show: false }, y: false },
        legend: { show: false },
        hooks: { draw: [drawVolume, drawCandles, placeFlags], setCursor: [readout], setScale: [placeFlags, () => { clearTimeout(sumTimer); sumTimer = setTimeout(summarize, 300); }] },
      };
      // for the scale only: a day with no saved low/high uses its close (nothing is drawn from these two)
      const lows = st.mode === "candles" ? px.l.map((v, i) => v != null ? v : px.c[i]) : px.c;
      const highs = st.mode === "candles" ? px.h.map((v, i) => v != null ? v : px.c[i]) : px.c;
      plot = new uPlot(opts, [xs, px.c, lows, highs, ma20, ma50], box);
      box.setAttribute("aria-hidden", "true");   // a picture to a screen reader; #wsSum says it in words
      makeFlags(plot, t);   // right away, so the first draw already places them
      setRange(); placeFlags(plot);
      requestAnimationFrame(() => plot && placeFlags(plot));
      plot.over.addEventListener("dblclick", () => setTimeout(setRange, 0));   // double-click: back to the chosen range
      const adj = px.adjusted.map(([d, f]) => `split-adjusted prior to ${nice(d)} (${+f >= 1 ? `${+f}:1` : `1:${+(1 / f).toFixed(2)}`})`).join("; ");
      note.textContent = (adj ? `${adj} · ` : "") + "MA20 (sky) · MA50 (amber) · Drag to zoom, double-click to reset · Flags mark dated findings";
    }
    // the chart follows the box's size, and redraws in a new theme's colours
    new ResizeObserver(() => {
      const w = Math.max(300, $("wsChart").clientWidth), h = $("wsChart").clientHeight || 410;
      if (tvChart) tvChart.applyOptions({ width: w, height: h });
      if (tvRsi) tvRsi.applyOptions({ width: w, height: 104 });
      if (plot) plot.setSize({ width: w, height: h });
    }).observe($("wsChart"));
    let themeTimer = null;
    new MutationObserver(() => { clearTimeout(themeTimer); themeTimer = setTimeout(() => st.t && chart(st.t), 120); })
      .observe(document.documentElement, { attributes: true, attributeFilter: ["style", "data-theme", "class"] });

    if (st.t) select(st.t, false);
    window.wsFilter();
  })();
"""

# the Paper tab: paper predictions are research only and never on the public copy, so this part of the Workspace's
# JavaScript is added by page.py to the private page only (check_public.py looks for it). It runs before JS.
PAPER_JS = r"""
  // ---- Workspace: the Paper tab (paper predictions, private page only) ----
  window.wsPaperBox = (t, D, { esc, nice, money }) => {
        const pp = D.pp[t] || [];
        const ppBox = document.createElement("div"); ppBox.dataset.ws = "paper"; ppBox.className = "dd-b";
        const way = c => c === "up" ? `<span class="up">▲ up</span>` : c === "down" ? `<span class="down">▼ down</span>` : `<span class="none">no clear signal</span>`;
        ppBox.innerHTML = `<h4>Paper calls <small>research only: written rules, logged before the result; scores are on Big picture</small></h4>` + (pp.length
          ? `<table class="ws-pp"><thead><tr><th>Logged</th><th>From the close of</th><th>Call (1 and 5 trading days)</th><th>Rules behind it</th></tr></thead><tbody>${pp.map(r =>
              `<tr><td>${nice(r.made)}</td><td>${r.basis_day ? nice(r.basis_day) : "–"} · ${money(r.close)}</td><td>${way(r.call)}</td><td>${r.reasons.length ? r.reasons.map(x => `${esc(x.title)} (${nice(x.d)}, ${esc(x.way)})`).join("<br>") : '<span class="none">none in the last 7 days</span>'}</td></tr>`).join("")}</tbody></table>`
          : `<p class="ws-muted">No paper calls logged for ${esc(t)} yet.</p>`);
        return ppBox;
  };
"""
