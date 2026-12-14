"""
dashboard/site_data.py: the numbers the new site's own pages draw (Stage 1 Step C), as one JSON object.

Everything comes from what's already saved. A number that isn't there is left out (or None), never made up.
Private-only parts (Tiingo prices and the stats built on them, the event study, simulated paper trading, FINRA)
are added only when public=False; check_public.py makes sure none of it reaches the public copy.
"""
import json
from datetime import date, timedelta

import quant
from sources import cot, ecb_rates, eia, fx as fx_source, grid as grid_source, pageviews, schedules, treasury
from dashboard.view import RULE_TITLES
from dashboard.workspace import KIND, KIND_NAMES

STRENGTH_ORDER = {"high": 0, "medium": 1, "low": 2}
RETURN_DAYS = 252          # the Lab works on the last year of daily returns
EQUITY_POINTS = 400        # the paper equity curves are thinned to about this many points


def r(x, n=4):
    return None if x is None else round(x, n)


def insider_counts(filings, since):
    """{ticker: [buys, sales]}: open-market Form 4 buys (P) and sales (S) with a trade date since `since`."""
    out = {}
    for f in filings:
        if f.get("form") != "4" or not f.get("insider"):
            continue
        for t in f["insider"].get("txs", []):
            if t.get("code") in ("P", "S") and str(t.get("date", "")) >= since:
                c = out.setdefault(f["ticker"], [0, 0])
                c[0 if t["code"] == "P" else 1] += 1
    return out


def companies(found, companies_saved, sector_of, filings):
    year_ago = (date.today() - timedelta(days=365)).isoformat()
    ins = insider_counts(filings, year_ago)
    n, top = {}, {}
    for f in found:
        n[f["ticker"]] = n.get(f["ticker"], 0) + 1
        if f["ticker"] not in top or STRENGTH_ORDER[f["strength"]] < STRENGTH_ORDER[top[f["ticker"]]]:
            top[f["ticker"]] = f["strength"]
    out = []
    for t, c in companies_saved.items():
        dl = c.get("deadline") or {}
        out.append({"t": t, "name": c.get("name", t), "sector": sector_of.get(t, "Other"), "n": n.get(t, 0),
                    "top": top.get(t), "buys": ins.get(t, [0, 0])[0], "sales": ins.get(t, [0, 0])[1],
                    "due": dl.get("due"), "dueForm": dl.get("form"), "duePeriod": dl.get("period_end"),
                    # the business address the company gives the SEC (a US state, else None): the agents map's beams
                    "st": c.get("state"), "city": (c.get("city") or "").title() or None})
    return out


def quarters(companies_saved):
    """Each company's quarterly numbers from the SEC's XBRL data (sources/xbrl_series.py): {t: {"s": {label:
    [[end, value, derived], ...]}, "link", "filed"}}. "derived" marks a quarter worked out as the year minus the
    first nine months. Public SEC data, so both copies have it."""
    out = {}
    for t, c in companies_saved.items():
        h = c.get("history") or {}
        if h.get("series"):
            out[t] = {"s": {k: [[e, v, 1 if d else 0] for e, v, d in pts[-12:]] for k, pts in h["series"].items() if pts},
                      "link": h.get("link", ""), "filed": h.get("filed", "")}
    return out


def placement(frames_cache, companies_saved):
    """Where each company sits among every large company ($1B+ quarterly revenue) on growth and margins, from the
    SEC's frames (sources/frames.py): {"co": {t: {period, measures: {key: {value, pct, of}}}}, "pools": {...}}.
    The pools (every large company's value, rounded) draw the dot strips."""
    from sources import frames as frames_source
    ciks = {t: c["cik"] for t, c in companies_saved.items() if c.get("cik")}
    if not (frames_cache or {}).get("frames"):
        return None
    co, pools = frames_source.placement(frames_cache, ciks)
    used = {f"{p['period']}|{k}" for p in co.values() for k in p["measures"]}
    return {"co": co, "pools": {k: v for k, v in pools.items() if k in used}}


REPORT_FORMS = ("10-Q", "10-K")   # the quarterly and annual reports; amendments (10-Q/A) correct one, they aren't new


def report_dates(filings):
    """{ticker: [[date, form]]}: the days each company filed a 10-Q or 10-K, oldest first, from the saved filings.
    The "before vs after each report" workflow lines findings up against these days."""
    out = {}
    for f in filings:
        if f.get("form") in REPORT_FORMS and f.get("date"):
            out.setdefault(f.get("ticker"), set()).add((str(f["date"])[:10], f["form"]))
    return {t: [list(x) for x in sorted(v)] for t, v in out.items()}


def _from_report(link, accessions):
    """True when a finding's link points into a 10-Q or 10-K (its accession number, dashes taken out, is in the
    link). Those findings were made FROM the report, so they land on its day by construction."""
    return any(a in link for a in accessions)


def findings_list(found, filings=()):
    reps = {f["accession"].replace("-", "") for f in filings if f.get("form", "").split("/")[0] in REPORT_FORMS and f.get("accession")}
    return [{"rule": f["rule"], "title": RULE_TITLES.get(f["rule"], f["rule"]), "kind": KIND_NAMES.get(KIND.get(f["rule"], "F")),
             "t": f["ticker"], "d": str(f["date"])[:10], "pub": f.get("public_at"), "s": f["strength"],
             "text": f.get("text", ""), "link": f.get("link", ""), "why": f.get("strength_why", ""),
             "nums": f.get("numbers", [])[:5], **({"rep": 1} if _from_report(f.get("link", ""), reps) else {})} for f in found]


PRICE_OFF = 500  # a trade priced over 500 times its company's middle trade price: a slip (or another share class)


def insider_months(history, filings, today):
    """{"months": [[month, sales $, buys $, sales, buys]], "left_out": [...], "from": month}: open-market insider
    trades (Form 4 codes S and P) at the watched companies, added up by the month they were traded. From the SEC's
    insider data sets (sources/insider_history.py, its last 12 quarters) plus every Form 4 saved since; a filing in
    both is counted once (same accession number). Months start with the data sets' first quarter, and the month
    still running is left out, so every month shown is whole. Never a complete history.
    A trade priced hundreds of times above its company's usual price (one filing lists about $1,000,000 a share
    where the rest say about $1,000) would swamp every other month: it's left out of the sums and listed with its
    link, never "fixed". Low prices aren't checked: splits and other share classes make them real."""
    by_acc = dict((history or {}).get("filings") or {})
    for f in filings:
        if f.get("form") == "4" and f.get("accession"):
            by_acc[f["accession"]] = f
    first_q = ((history or {}).get("quarters") or [None])[0]
    start = f"{first_q[:4]}-{(int(first_q[-1]) - 1) * 3 + 1:02d}" if first_q else "0000-00"
    this_month, trades = today.isoformat()[:7], []
    for f in by_acc.values():
        for x in (f.get("insider") or {}).get("txs", []):
            day = str(x.get("date", ""))[:7]
            if x.get("code") in ("S", "P") and len(day) == 7 and start <= day < this_month and x.get("value"):
                trades.append((f, x, day))
    prices = {}
    for f, x, _ in trades:
        if x.get("price"):
            prices.setdefault(f.get("ticker"), []).append(abs(x["price"]))
    usual = {t: sorted(v)[len(v) // 2] for t, v in prices.items()}
    months, left_out = {}, []
    for f, x, day in trades:
        mid, px = usual.get(f.get("ticker")), abs(x.get("price") or 0)
        if mid and px and px > mid * PRICE_OFF:
            left_out.append({"t": f.get("ticker"), "d": str(x["date"])[:10], "price": px, "usual": mid,
                             "v": round(abs(x["value"])), "link": f.get("link", "")})
            continue
        m = months.setdefault(day, [0.0, 0.0, 0, 0])
        side = 0 if x["code"] == "S" else 1
        m[side] += abs(x["value"])
        m[side + 2] += 1
    return {"months": [[k, round(v[0]), round(v[1]), v[2], v[3]] for k, v in sorted(months.items())],
            "left_out": sorted(left_out, key=lambda r: -r["v"]), "from": start if first_q else None}


def stats(prices, tickers):
    """Per ticker: quant.stats_for, plus the last year of daily returns and closes on SPY's days for the Lab and the
    Price and risk tab. Private only (Tiingo)."""
    spy_rows = quant.closes(prices, quant.BENCHMARK)
    calendar = [d for d, *_ in spy_rows]
    days = calendar[-(RETURN_DAYS + 1):]
    out = {"days": days, "spy": [r(c, 2) for d, c, *_ in spy_rows][-(RETURN_DAYS + 1):], "co": {}}
    for t in tickers:
        s = quant.stats_for(prices, t)
        rows = quant.closes(prices, t)
        rets = quant.daily_returns(rows, calendar=calendar)
        closes = {d: c for d, c, *_ in rows}
        out["co"][t] = {k: (r(v) if isinstance(v, float) else v) for k, v in s.items() if k not in ("drawdown_1y", "drawdown_all")}
        for k in ("drawdown_1y", "drawdown_all"):
            dd = s[k]
            out["co"][t][k] = {"dd": r(dd["drawdown"]), "peak": dd["peak"], "trough": dd["trough"]} if dd else None
        out["co"][t]["ret"] = [r(rets.get(d), 5) for d in days[1:]]
        out["co"][t]["px"] = [r(closes.get(d), 2) for d in days]
    return out


GRID_DAYS = 365     # daily demand shown, with its normal
ATTN_DAYS = 365     # daily Wikipedia views shown per company


FX_NAMES = {"USD": "US dollar", "JPY": "Japanese yen", "GBP": "British pound", "CHF": "Swiss franc", "CNY": "Chinese yuan",
            "CAD": "Canadian dollar", "AUD": "Australian dollar", "MXN": "Mexican peso", "INR": "Indian rupee", "KRW": "South Korean won",
            "BRL": "Brazilian real", "HKD": "Hong Kong dollar", "SGD": "Singapore dollar", "SEK": "Swedish krona", "NOK": "Norwegian krone",
            "DKK": "Danish krone", "NZD": "New Zealand dollar", "ZAR": "South African rand", "TRY": "Turkish lira", "PLN": "Polish zloty",
            "CZK": "Czech koruna", "HUF": "Hungarian forint", "RON": "Romanian leu", "ISK": "Icelandic krona", "ILS": "Israeli shekel",
            "IDR": "Indonesian rupiah", "MYR": "Malaysian ringgit", "PHP": "Philippine peso", "THB": "Thai baht"}


def fx_summary(store):
    """ECB reference rates: euro per currency as published (EUR/USD since 2016 for the chart) and, worked out from
    them, each currency per US dollar with its change over a day, a month and a year and a weekly year for the
    sparkline. None when nothing is saved."""
    days = (store or {}).get("days") or {}
    if not days:
        return None
    ds = sorted(days)
    newest = ds[-1]
    year = [d for d in ds if d >= (date.fromisoformat(newest) - timedelta(days=365)).isoformat()]
    rows = []
    for cur in sorted(days[newest], key=lambda c: (list(FX_NAMES).index(c) if c in FX_NAMES else 99, c)):
        now = fx_source.per_dollar(days[newest], cur)
        if now is None:
            continue
        spark = [round(v, 6) for d in year[::5] if (v := fx_source.per_dollar(days[d], cur)) is not None]
        rows.append({"cur": cur, "name": FX_NAMES.get(cur, cur), "eur": days[newest][cur], "usd": round(now, 6),
                     "d1": fx_source.change(days, cur, 1), "m1": fx_source.change(days, cur, 30), "y1": fx_source.change(days, cur, 365), "s": spark})
    return {"newest": newest, "first": ds[0], "rows": rows, "eurusd": [[d, days[d]["USD"]] for d in ds if "USD" in days[d]],
            "status": store.get("status")}


def central_banks(outside, public, today=None):
    """The three central banks' policy rates and next decisions. ECB: its own data portal (free reuse, cited), both
    copies. Bank of England: copied by hand from its website (personal use), so on the private copy only."""
    today = today or date.today()
    ecb = (outside.get("ecb") or {}).get("rates") or {}
    later = today + timedelta(days=800)
    return {"ecb": {k: {"name": ecb_rates.NAMES[k], "now": ecb_rates.latest(v, today), "s": v} for k, v in ecb.items()} or None,
            "ecbNext": next(iter(schedules.ecb(today, later)), None),
            **({} if public else {"boe": {**schedules.BOE_RATE, "src": schedules.BOE_RATE_URL},
                                  "boeNext": next(iter(schedules.boe(today, later)), None)}),
            "meetings": [e for e in schedules.events(today, today + timedelta(days=400), private=not public)
                         if e["kind"] in ("fed", "ecb", "boe")]}


def positioning_summary(store):
    """CFTC Commitments of Traders (public domain): per market its newest week, each group's net, and the first group's
    net against its last three years, plus the weekly net since 2006 for the charts. None when nothing is saved."""
    weeks = (store or {}).get("weeks") or {}
    rows = []
    for key, name, dataset, code in cot.MARKETS:
        s = cot.market_summary(weeks.get(key) or {}, dataset)
        if s:
            rows.append({"key": key, "name": name, "code": code, "kind": "Disaggregated" if dataset == cot.DISAGG else "Traders in Financial Futures", **s})
    return {"markets": rows, "status": store.get("status"), "weeks": cot.HISTORY_WEEKS} if rows else None


def grid_summary(store):
    """EIA grid monitor (public domain): the last year of daily US lower-48 demand in GWh with each day's normal
    (grid.normal: the same weekday at the same time of year, five years back), the newest day against its normal,
    and the last 72 hours of demand beside EIA's own day-ahead forecast. None when nothing is saved."""
    daily = (store or {}).get("daily") or {}
    if not daily:
        return None
    days = sorted(daily)[-GRID_DAYS:]
    rows = []
    for d in days:
        n = grid_source.normal(daily, d)
        rows.append([d, r(daily[d] / 1000, 1), r(n["normal"] / 1000, 1) if n else None])
    newest = grid_source.normal(daily, days[-1])
    hours = store.get("hourly") or {}
    return {"days": rows, "newest": newest and {**newest, "mwh": r(newest["mwh"], 0), "normal": r(newest["normal"], 0), "ratio": r(newest["ratio"])},
            "first": min(daily), "hour": grid_source.latest_hour(hours),
            "hours": [[h, hours[h].get("D"), hours[h].get("DF")] for h in sorted(hours)],
            "status": store.get("status"), "fetched": store.get("fetched")}


def rates_summary(store, today=None):
    """Treasury par yield curve (public domain): the newest curve beside the curves a month and a year before, every
    maturity's newest rate, and the 10-year minus 3-month and 10-year minus 2-year spreads since 2016 with the
    stretches each was below zero. None when nothing is saved."""
    days = (store or {}).get("days") or {}
    if not days:
        return None
    ds = sorted(days)
    newest = ds[-1]
    def on_or_before(target):
        return next((d for d in reversed(ds) if d <= target), None)
    d_new = date.fromisoformat(newest)
    month = on_or_before((d_new - timedelta(days=30)).isoformat())
    year = on_or_before((d_new - timedelta(days=365)).isoformat())
    curve = lambda d: [[label, yrs, days[d].get(key)] for key, label, yrs in treasury.MATURITIES if days[d].get(key) is not None] if d else None
    s3m, s2y = treasury.spread(days), treasury.spread(days, short="BC_2YEAR")
    return {"newest": newest, "curves": {"now": curve(newest), "month": curve(month), "year": curve(year)},
            "dates": {"now": newest, "month": month, "year": year},
            "s3m": s3m, "s2y": s2y, "runs3m": treasury.inverted_runs(s3m), "runs2y": treasury.inverted_runs(s2y),
            "first": ds[0], "status": store.get("status")}


def attention_summary(store, tickers):
    """Wikipedia views (CC0) per company: the last year by day, the newest day against the median of the 90 before
    (pageviews.attention), and the article it was read from. Companies without an article say why."""
    store = store or {}
    arts, views, out, none = store.get("articles") or {}, store.get("views") or {}, {}, {}
    for t in tickers:
        a = arts.get(t) or {}
        if not a.get("article"):
            none[t] = a.get("none") or "not looked up yet"
            continue
        v = views.get(t) or {}
        if not v:
            none[t] = "views not fetched yet"
            continue
        ds = sorted(v)[-ATTN_DAYS:]
        now = pageviews.attention(v)
        out[t] = {"article": a["article"], "s": [[d, v[d]] for d in ds],
                  "now": now and {**now, "ratio": r(now["ratio"], 3), "normal": r(now["normal"], 1)}}
    return {"cos": out, "none": none, "status": store.get("status")} if (out or none) else None


def thin(rows, n=EQUITY_POINTS):
    step = max(1, len(rows) // n)
    return rows[::step] + ([rows[-1]] if rows and (len(rows) - 1) % step else [])


def paper(folder):
    """Live paper and the backtest, kept apart. Missing files: that part is None."""
    def lines(p):
        return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []
    live_state = json.loads((folder / "state.json").read_text()) if (folder / "state.json").exists() else None
    bt = folder / "backtest"
    bt_sum = json.loads((bt / "summary.json").read_text()) if (bt / "summary.json").exists() else None
    keep = ("kind", "day", "ticker", "rule", "why", "text", "link", "shares", "price", "costs", "pnl", "skip", "source", "decided_at", "public_at")
    return {
        "live": {"state": live_state, "equity": thin(lines(folder / "equity.jsonl")),
                 "trades": [{k: t.get(k) for k in keep} for t in lines(folder / "trades.jsonl")][-200:]} if live_state else None,
        "backtest": {"summary": bt_sum, "equity": thin(lines(bt / "equity.jsonl")),
                     "trades": [{k: t.get(k) for k in keep} for t in lines(bt / "trades.jsonl") if t["kind"] != "skipped"][-300:]} if bt_sum else None,
    }


def stories(news, headlines, filings, tickers, public):
    """Each company's newest news stories (titles and links only), with the filings near each one."""
    from findings import news_flags
    out = {}
    for t in tickers:
        ss = news_flags.stories(t, news, headlines, private=not public)[:12]
        for s in ss:
            s["near"] = news_flags.near_filings(s, filings, t)[:4]
            s["links"] = s["links"][:6]
            s["outlets"] = s["outlets"][:8]
        if ss:
            out[t] = ss
    return out


# ---------------------------------------------------------------------------------------------------------------
# the home page's web: one strand per kind of SEC filing, one node per filing of the last 30 days
WEB_STRANDS = [("4", "Form 4", ("4",)), ("144", "Form 144", ("144",)), ("8-K", "8-K", ("8-K", "8-K/A")),
               ("13", "13D / 13G", ("13D", "13G")), ("rep", "10-Q / 10-K", ("10-Q", "10-K", "10-Q/A", "10-K/A"))]


def web_filings(filings, today, days=30):
    """{"strands": [[id, name, count]], "rows": [[ticker, strand id, date]], "newest": date}: the filings saved for
    the last `days` days, by filing date, newest first. Nothing is made up: a quiet strand just has no nodes."""
    since = (today - timedelta(days=days)).isoformat()
    strand_of = {form: sid for sid, _, forms in WEB_STRANDS for form in forms}
    rows = sorted(([f["ticker"], strand_of[f["form"]], f["date"]] for f in filings
                   if f.get("form") in strand_of and since < f.get("date", "") <= today.isoformat()), key=lambda r: r[2], reverse=True)
    n = {sid: 0 for sid, _, _ in WEB_STRANDS}
    for r in rows:
        n[r[1]] += 1
    return {"strands": [[sid, name, n[sid]] for sid, name, _ in WEB_STRANDS], "rows": rows[:600],
            "newest": rows[0][2] if rows else None, "days": days}


# ---------------------------------------------------------------------------------------------------------------
# the KPI strip: six figures from saved data, each with its last 12 weeks as a sparkline
def _weekly(today, dated, weeks=12):
    """dated: [(date string, amount)]. The sum in each of the last `weeks` 7-day windows, oldest first (the last
    window ends today)."""
    out = []
    for k in range(weeks):
        end = today - timedelta(days=7 * (weeks - 1 - k))
        lo, hi = (end - timedelta(days=7)).isoformat(), end.isoformat()
        out.append(round(sum(v for d, v in dated if lo < d[:10] <= hi), 2))
    return out


def _within(dated, today, days):
    lo, hi = (today - timedelta(days=days)).isoformat(), today.isoformat()
    return round(sum(v for d, v in dated if lo < d[:10] <= hi), 2)


def kpis(filings, found, q, stories_by_co, today):
    """[{id, label, v, unit, cap, spark}]: what the strip on Markets shows. Public sources only (SEC, GDELT)."""
    # open-market insider trades by trade date: sales count up, buys count down (net selling)
    net, f144, d13 = [], [], []
    for f in filings:
        form, day = f.get("form"), f.get("date", "")
        if form == "144":
            f144.append((day, 1))
        elif form == "13D" and not f.get("amend"):
            d13.append((day, 1))
        elif form == "4" and f.get("insider"):
            for x in f["insider"].get("txs", []):
                if x.get("code") in ("S", "P") and x.get("value"):
                    net.append((str(x.get("date", "")), x["value"] if x["code"] == "S" else -x["value"]))
    high = [(x["date"], 1) for x in found if x.get("strength") == "high" and x.get("date")]
    news = [(s.get("first") or "", 1) for ss in (stories_by_co or {}).values() for s in ss if s.get("first")]
    quarters = sum(len({e for pts in c["s"].values() for e, *_ in pts}) for c in (q or {}).values())
    return [
        {"id": "net", "label": "Net insider selling", "v": _within(net, today, 45), "unit": "$",
         "cap": "Open-market Form 4 sales minus buys, last 45 days (by trade date)", "spark": _weekly(today, net)},
        {"id": "144", "label": "Form 144s", "v": _within(f144, today, 7), "unit": "",
         "cap": "Notices of a planned insider sale, filed in the last 7 days", "spark": _weekly(today, f144)},
        {"id": "13d", "label": "New 13D stakes", "v": _within(d13, today, 30), "unit": "",
         "cap": "Someone passed 5% and may act on it, last 30 days (not amendments)", "spark": _weekly(today, d13)},
        {"id": "high", "label": "High findings", "v": _within(high, today, 7), "unit": "",
         "cap": "Findings of high strength dated in the last 7 days", "spark": _weekly(today, high)},
        {"id": "xbrl", "label": "Quarters of XBRL", "v": quarters, "unit": "",
         "cap": f"Quarterly reports read from the SEC's data, {len(q or {})} companies (up to 12 each)", "spark": None,
         "nospark": "not a weekly count"},
        {"id": "news", "label": "News stories", "v": _within(news, today, 7), "unit": "",
         # no weekly chart: only each company's newest 12 stories are kept, so older weeks would look emptier than they were
         "cap": "Stories first seen in the last 7 days (the newest 12 per company are kept)", "spark": None,
         "nospark": "older weeks not fully kept"},
    ]


def fed_news(headlines, n=20):
    """The Fed's newest press releases from its own RSS feeds (titles and links only, as saved): public."""
    items = (headlines or {}).get("items") or {}
    items = items.values() if isinstance(items, dict) else items   # the store keys each headline by an id
    items = [h for h in items if h.get("feed") == "fed_rss" and h.get("title")]
    items.sort(key=lambda h: h.get("published") or h.get("first_seen") or "", reverse=True)
    return [{"title": h["title"], "link": h.get("link", ""), "d": (h.get("published") or h.get("first_seen") or "")[:10],
             "topics": [t for t in h.get("topics", []) if t not in ("Federal Reserve", "Press release")][:2]} for h in items[:n]]


def us_map():
    """The agents map's dot grid (tools/us_dots.py made it from Natural Earth's public-domain outlines), or None."""
    try:
        from pathlib import Path
        return json.loads((Path(__file__).parent / "static" / "us-dots.json").read_text())
    except (OSError, ValueError) as ex:   # a missing map must never stop the page: the Data page says so
        print(f"Site: no US map ({ex})")
        return None


MARKED_FORMS = ("10-K", "10-Q", "8-K")   # the reports and news-type filings; amendments (10-Q/A...) count as the form


def events(filings, since):
    """{ticker: [[date, kind, label]]}: what happened on which day, for the marks under a price chart.
    Filings as filed; open-market insider trades by trade date, one mark per day and kind with the count."""
    out, trades = {}, {}
    for f in filings:
        t, d = f.get("ticker"), str(f.get("date", ""))
        if f.get("form", "").split("/")[0] in MARKED_FORMS and d >= since:
            out.setdefault(t, []).append([d, "filing", f["form"]])
        if f.get("form") == "4" and f.get("insider"):
            for x in f["insider"].get("txs", []):
                if x.get("code") in ("P", "S") and str(x.get("date", "")) >= since:
                    key = (t, str(x["date"]), "buy" if x["code"] == "P" else "sell")
                    trades[key] = trades.get(key, 0) + 1
    for (t, d, kind), n in trades.items():
        word = "buy" if kind == "buy" else "sale"
        out.setdefault(t, []).append([d, kind, f"{n} {word}{'s' if n != 1 else ''}"])
    return {t: sorted(v) for t, v in out.items()}


def trades(filings, since):
    """{ticker: [trade]}: open-market Form 4 buys (P) and sales (S) traded since `since`, newest first.
    Grants, option exercises and gifts are left out: they aren't decisions to buy or sell in the market."""
    out = {}
    for f in filings:
        ins = f.get("insider") if f.get("form") == "4" else None
        if not ins:
            continue
        for x in ins.get("txs", []):
            if x.get("code") in ("P", "S") and str(x.get("date", "")) >= since:
                out.setdefault(f["ticker"], []).append({
                    "d": str(x["date"]), "who": ins.get("owner", ""), "role": ins.get("role", ""), "buy": int(x["code"] == "P"),
                    "sh": x.get("shares"), "px": x.get("price"), "v": x.get("value"), "plan": int(bool(ins.get("plan_10b5_1"))),
                    "link": f.get("link", "")})
    return {t: sorted(v, key=lambda x: x["d"], reverse=True) for t, v in out.items()}


def owners(funds):
    """{ticker: 13F summary}: how many funds reported holding it, their shares, two quarters, and the ten largest."""
    keep = ("period", "before", "filers", "shares", "left_out", "filers_before", "shares_before", "left_out_before", "top")
    return {t: {k: c.get(k) for k in keep} for t, c in ((funds or {}).get("companies") or {}).items()}


def short_data(shorts, short_interest):
    """{ticker: {"vol": [[day, short ÷ total]], "si": [[settlement date, shares short, before, days to cover]]}}.
    Two different FINRA numbers, kept apart: daily off-exchange short VOLUME, and short INTEREST twice a month.
    Private copy only (FINRA's terms: personal use)."""
    out = {}
    for day, rows in sorted(((shorts or {}).get("days") or {}).items()):
        for t, r in (rows or {}).items():   # None: a market holiday, no file
            if r.get("total"):    # no volume that day: left out, never shown as 0%
                out.setdefault(t, {"vol": [], "si": []})["vol"].append([day, round(r["short"] / r["total"], 4)])
    for day, rows in sorted(((short_interest or {}).get("dates") or {}).items()):
        for t, r in (rows or {}).items():
            if r.get("short") is not None:
                out.setdefault(t, {"vol": [], "si": []})["si"].append([day, r["short"], r.get("before"), r.get("days_to_cover")])
    return out


def daily_time():
    """"7:00" when the daily check is installed, else None. Never fails the build (one broken source never crashes)."""
    try:
        import schedule
        st = schedule.state()
        return st["at"] if st.get("on") else None
    except Exception as ex:
        print(f"  couldn't read the daily schedule: {str(ex)[:80]}")
        return None


def _usd(v):
    v = abs(v or 0)
    return f"${v / 1e9:.1f}B" if v >= 1e9 else f"${v / 1e6:.1f}M" if v >= 1e6 else f"${v:,.0f}"


def coverage_cards(filings, companies_saved, outside, public, prices=None):
    """One card per saved dataset for the Coverage page: what it is, how often it's refreshed, the first and last
    date saved, how much, and ONE real row from it (newest first) with its link. A dataset with nothing saved says
    so instead of a sample. FINRA and prices only on the private copy; FRED is never saved, so it has no card."""
    newest = sorted(filings, key=lambda f: (str(f.get("date", "")), str(f.get("accepted", ""))), reverse=True)
    def pick(forms, test=lambda f: True):
        return next((f for f in newest if f.get("form") in forms and test(f)), None)
    today = date.today().isoformat()
    def span(days):
        # a few filings carry a mistyped year (0025, 2027): only days from 1990 to today count for the span
        ds = sorted(d for d in (str(x)[:10] for x in days if x) if "1990-01-01" <= d <= today)
        return (ds[0], ds[-1]) if ds else (None, None)
    def card(name, source, every, days, n, sample=None, link="", private=False):
        first, last = span(days)
        return {"name": name, "source": source, "every": every, "first": first, "last": last, "n": n,
                "sample": sample, "link": link, **({"private": True} if private else {})}
    by = lambda forms: [f["date"] for f in filings if f.get("form") in forms]
    cards = []
    f = pick(("10-Q", "10-K"))
    cards.append(card("Quarterly and yearly reports", "SEC EDGAR, 10-Q and 10-K", "Each check", by(("10-Q", "10-K")), f"{len(by(('10-Q', '10-K')))} reports",
                      f and f"{f['ticker']} {f['form']} for the period to {f.get('period') or '?'}, filed {f['date']}", f and f.get("link", "")))
    f = pick(("8-K",))
    cards.append(card("Event reports", "SEC EDGAR, 8-K", "Each check", by(("8-K",)), f"{len(by(('8-K',)))} reports",
                      f and f"{f['ticker']} 8-K filed {f['date']}, items {f.get('items') or 'not listed'}", f and f.get("link", "")))
    f = pick(("4",), lambda f: any(x.get("code") in ("S", "P") for x in (f.get("insider") or {}).get("txs", [])))
    hist = outside.get("insider_history") or {}
    # the days the filings were made (a late filing can report a trade from years before: those dates would
    # make the span look longer than the data sets' 12 quarters)
    hist_days = [h.get("date") for h in (hist.get("filings") or {}).values()]
    sample = None
    if f:
        x = next(x for x in f["insider"]["txs"] if x.get("code") in ("S", "P"))
        sample = (f"{f['ticker']} · {f['insider'].get('owner', '?')} ({f['insider'].get('role') or 'insider'}) "
                  f"{'sold' if x['code'] == 'S' else 'bought'} {x.get('shares') or 0:,.0f} shares at ${x.get('price') or 0:,.2f} on {x.get('date')}")
    cards.append(card("Insider trades", "SEC Form 4, and the SEC's insider data sets", "Each check (Form 4s), quarterly (data sets)",
                      by(("4",)) + hist_days, f"{len(by(('4',)))} Form 4s saved, plus {len(hist.get('filings') or {}):,} from the data sets",
                      sample, f and f.get("link", "")))
    f = pick(("144",), lambda f: f.get("planned"))
    pl = (f or {}).get("planned") or {}
    cards.append(card("Planned insider sales", "SEC Form 144", "Each check", by(("144",)), f"{len(by(('144',)))} notices",
                      f and f"{f['ticker']} · {pl.get('seller', '?').title()} ({pl.get('relationship') or '?'}) plans to sell {pl.get('shares') or 0:,.0f} shares, about {_usd(pl.get('value'))}, filed {f['date']}",
                      f and f.get("link", "")))
    f = pick(("13G", "13D"), lambda f: isinstance(f.get("stake"), dict) and f["stake"].get("owners"))
    own = ((f or {}).get("stake") or {}).get("owners") or [{}]
    cards.append(card("5%+ owners", "SEC Schedule 13G and 13D", "Each check", by(("13G", "13D")), f"{len(by(('13G', '13D')))} filings",
                      f and f"{f['ticker']} {f['form']} filed {f['date']}: {own[0].get('name', '?')} holds {own[0].get('pct', '?')}%", f and f.get("link", "")))
    ends, best = [], None
    for t, c in companies_saved.items():
        rev = (((c.get("history") or {}).get("series") or {}).get("Revenue") or [])
        ends += [p[0] for s in ((c.get("history") or {}).get("series") or {}).values() for p in s]
        if rev and (best is None or rev[-1][0] > best[1][0]):
            best = (t, rev[-1], (c.get("history") or {}).get("link", ""))
    cards.append(card("Quarterly numbers", "SEC XBRL company facts", "When a new report comes in", ends,
                      f"{sum(1 for c in companies_saved.values() if (c.get('history') or {}).get('series'))} companies",
                      best and f"{best[0]} revenue for the quarter to {best[1][0]}: {_usd(best[1][1])}", best and best[2]))
    fr = outside.get("frames") or {}
    qs = fr.get("quarters") or []
    cards.append(card("All large companies", "SEC XBRL frames", "Once a day", [], f"{len(qs)} quarter{'s' if len(qs) != 1 else ''}: {', '.join(qs) or 'none'}",
                      None, "https://www.sec.gov/edgar/sec-api-documentation"))
    h13 = outside.get("holdings_13f") or {}
    cards.append(card("Fund holdings", "SEC Form 13F data sets", "Quarterly", [], f"{len(h13.get('windows') or [])} quarters: {', '.join(h13.get('windows') or []) or 'none'}",
                      None, "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"))
    news = outside.get("news") or {}
    ok = {t: v for t, v in news.items() if isinstance(v, dict) and v.get("status") == "ok"}
    arts = sorted(((t, a) for t, v in ok.items() for a in (v.get("articles") or []) if a.get("title")), key=lambda x: str(x[1].get("seendate", "")), reverse=True)
    cards.append(card("News counts", "GDELT", "Each check, a few companies at a time", [d for v in ok.values() for d in (v.get("daily") or {})],
                      f"{len(ok)} of {len(companies_saved)} companies", arts and f"{arts[0][0]}: \u201c{arts[0][1]['title'][:110]}\u201d", arts and arts[0][1].get("url", "")))
    gd = (outside.get("grid") or {}).get("daily") or {}
    last = max(gd) if gd else None
    fd = (outside.get("fx") or {}).get("days") or {}
    fday = max(fd) if fd else None
    cards.append(card("Exchange rates", "ECB euro foreign exchange reference rates", "Each check", list(fd), f"{len(fd)} working days",
                      fday and f"On {fday}: one euro = {fd[fday].get('USD', '?')} US dollars, {fd[fday].get('JPY', '?')} yen, {fd[fday].get('GBP', '?')} pounds",
                      "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html"))
    cw = (outside.get("cot") or {}).get("weeks") or {}
    wti = cw.get("wti") or {}
    wk = max(wti) if wti else None
    cards.append(card("Futures positions", "CFTC Commitments of Traders (Disaggregated and TFF, futures only)", "Weekly", sorted({d for w in cw.values() for d in w}),
                      f"{len(cw)} markets, {sum(len(w) for w in cw.values())} market-weeks",
                      wk and f"WTI crude, week of {wk}: Managed Money {wti[wk][1]:,} contracts long, {wti[wk][2]:,} short, of {wti[wk][0]:,} open",
                      "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm"))
    cards.append(card("Electricity demand", "Hourly Electric Grid Monitor (Form EIA-930). " + eia.credit(), "Each check", list(gd), f"{len(gd)} days, plus the last 72 hours",
                      last and f"US lower 48 on {last} (Eastern time): {gd[last] / 1e6:,.2f} TWh used", "https://www.eia.gov/electricity/gridmonitor/"))
    td = (outside.get("treasury") or {}).get("days") or {}
    last = max(td) if td else None
    cards.append(card("Treasury yield curve", "U.S. Treasury, Daily Par Yield Curve Rates (XML feed)", "Each check", list(td), f"{len(td)} trading days",
                      last and f"On {last}: 3 months {td[last].get('BC_3MONTH', '?')}%, 2 years {td[last].get('BC_2YEAR', '?')}%, 10 years {td[last].get('BC_10YEAR', '?')}%",
                      "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve"))
    pv = outside.get("pageviews") or {}
    vs = {t: v for t, v in (pv.get("views") or {}).items() if v}
    best = max(((t, d, n) for t, v in vs.items() for d, n in [(max(v), v[max(v)])]), key=lambda x: (x[1], x[2]), default=None)
    art = best and ((pv.get("articles") or {}).get(best[0]) or {}).get("article")
    cards.append(card("Wikipedia views", "Wikimedia pageviews, via Wikidata's SEC CIK links", "Each check", [d for v in vs.values() for d in v],
                      f"{len(vs)} of {len(companies_saved)} companies",
                      best and f"{best[0]}'s article on {best[1]}: {best[2]:,} views by people (bots left out)",
                      art and f"https://en.wikipedia.org/wiki/{art}"))
    if not public:   # FINRA (personal use) and prices (Tiingo "Internal Use Only", Finnhub personal use): private only
        sh = (outside.get("shorts") or {}).get("days") or {}
        day = max(sh) if sh else None
        row = day and next(iter(sorted(sh[day].items())), None)
        cards.append(card("Short volume", "FINRA, daily", "Daily", list(sh), f"{len(sh)} trading days",
                          row and f"{row[0]} on {day}: {row[1]['short']:,.0f} of {row[1]['total']:,.0f} off-exchange shares sold short",
                          "https://www.finra.org/finra-data/browse-catalog/short-sale-volume-data", private=True))
        si = (outside.get("short_interest") or {}).get("dates") or {}
        day = max(si) if si else None
        row = day and next(iter(sorted(si[day].items())), None)
        cards.append(card("Short interest", "FINRA, twice a month", "Twice a month", list(si), f"{len(si)} settlement dates",
                          row and f"{row[0]} on {day}: {row[1]['short']:,.0f} shares sold short, {row[1].get('days_to_cover', '?')} days to cover",
                          "https://www.finra.org/finra-data/browse-catalog/equity-short-interest", private=True))
        px = (prices or {}).get("closes") or {}
        days = [d for v in px.values() for d in v]
        t = "SPY" if "SPY" in px else next(iter(sorted(px)), None)
        last = t and max(px[t])
        cards.append(card("Daily prices", "Tiingo (history), Finnhub (each day's close)", "Once, then gaps; each close after the session",
                          days, f"{len(px)} tickers", t and f"{t} closed at ${px[t][last]['c']:,.2f} on {last}", "", private=True))
    return cards


GAME_FORMS = {"4": "Form 4", "144": "Form 144", "8-K": "8-K", "13D/G": "Schedule 13D or 13G", "10-Q": "10-Q", "10-K": "10-K"}


def filing_snippets(filings, items=None, per_form=30):
    """For the "Name the filing" game: [{"a": answer, "t", "d", "clues": [...], "link"}], up to `per_form` of each
    kind, newest first, every clue taken from a real saved record with the form's name left out. A kind of filing
    without saved detail (an 8-K with no items, a report without dated revenue) is skipped, never filled in."""
    if items is None:
        from argus_crawler import ITEMS_8K as items
    out, count = [], {}
    for f in sorted(filings, key=lambda f: str(f.get("date", "")), reverse=True):
        form = f.get("form")
        a = "13D/G" if form in ("13D", "13G") else form
        if a not in GAME_FORMS or count.get(a, 0) >= per_form:
            continue
        clues = []
        if a == "4":
            ins = f.get("insider") or {}
            x = next((x for x in ins.get("txs", []) if x.get("shares")), None)
            if x:
                clues = [f"Who: {ins.get('owner') or 'an insider'}{', ' + ins['role'] if ins.get('role') else ''}",
                         f"{x.get('label') or 'Transaction'} of {x['shares']:,.0f} shares on {x.get('date')}"
                         + (f" at ${x['price']:,.2f}" if x.get("price") else ""),
                         *( [f"Shares owned after: {x['owned_after']:,.0f}"] if x.get("owned_after") else [])]
        elif a == "144":
            pl = f.get("planned") or {}
            if pl.get("shares"):
                clues = [f"Who: {str(pl.get('seller') or 'a holder').title()} ({pl.get('relationship') or 'relationship not given'})",
                         f"Plans to sell about {pl['shares']:,.0f} shares, about {_usd(pl.get('value'))}",
                         f"Expected sale date: {pl.get('approx_date') or 'not given'}"]
        elif a == "8-K":
            codes = [c.strip() for c in str(f.get("items") or "").split(",") if c.strip()]
            names = [items[c][0] for c in codes if c in items]
            if names:
                clues = ["Reports: " + "; ".join(names)]
        elif a == "13D/G":
            own = ((f.get("stake") or {}).get("owners") or []) if isinstance(f.get("stake"), dict) else []
            if own and own[0].get("pct") is not None:
                clues = [f"Who: {own[0].get('name', 'a holder')}", f"Says it holds {own[0]['pct']}% of the company's shares"]
        else:   # 10-Q / 10-K: the revenue line, whose period length is the tell
            rev = next((n for n in f.get("numbers") or [] if n.get("label") == "Revenue" and n.get("now_start") and n.get("now")), None)
            if rev:
                clues = [f"Revenue from {rev['now_start']} to {rev['now_end']}: {_usd(rev['now'])}",
                         *( [f"The same period a year before: {_usd(rev['before'])}"] if rev.get("before") else [])]
        if clues:
            count[a] = count.get(a, 0) + 1
            out.append({"a": a, "t": f.get("ticker"), "d": str(f.get("date", ""))[:10], "clues": clues, "link": f.get("link", "")})
    return out


def build(found, fstats, filings, companies_saved, sector_of, sector_order, outside, public, extra):
    """The whole object. extra: {"prices", "study", "paper_folder", "price_coverage", "sources", "checks"}."""
    data = {
        "public": public, "made": date.today().isoformat(), "filingCount": len(filings),
        "sectors": sector_order,
        "cos": companies(found, companies_saved, sector_of, filings),
        "findings": findings_list(found, filings),
        "reports": report_dates(filings),                                               # SEC: public
        "kinds": KIND_NAMES,
        "stories": stories(outside.get("news"), outside.get("headlines"), filings, list(companies_saved), public),
        "q": quarters(companies_saved),
        "place": placement(outside.get("frames"), companies_saved),
        "trades": trades(filings, (date.today() - timedelta(days=365)).isoformat()),   # SEC Form 4: public
        "owners": owners(outside.get("holdings_13f")),                                  # SEC Form 13F: public
        "eiaCredit": eia.credit(),
        "sources": extra.get("sources") or [],
        # official release calendars (Fed, EIA; FINRA on the private copy), the next eight weeks
        "sched": schedules.events(date.today(), date.today() + timedelta(days=56), private=not public),
        "checks": extra.get("checks") or [],
        "web": web_filings(filings, date.today()),
    }
    data["map"] = us_map()
    data["cb"] = central_banks(outside, public)
    data["fed"] = {"news": fed_news(outside.get("headlines")),
                   # every FOMC meeting from a year back to the end of the published schedule (sources/schedules.py)
                   "fomc": [e for e in schedules.events(date.today() - timedelta(days=365), date.today() + timedelta(days=800), private=False)
                            if e.get("kind") == "fed"]}
    data["insiderMonths"] = insider_months(outside.get("insider_history"), filings, date.today())   # SEC Form 4: public
    data["game"] = {"filings": filing_snippets(filings), "forms": GAME_FORMS}   # SEC: public
    data["coverage"] = coverage_cards(filings, companies_saved, outside, public, None if public else extra.get("prices"))
    data["grid"] = grid_summary(outside.get("grid"))                                # EIA: public domain
    data["rates"] = rates_summary(outside.get("treasury"))                         # Treasury: public domain
    data["fx"] = fx_summary(outside.get("fx"))                                       # ECB: free reuse, cited
    data["pos"] = positioning_summary(outside.get("cot"))                         # CFTC: public domain
    # Official keyless US government datasets (public domain, both copies)
    fisc = outside.get("fiscal") or {}
    if fisc.get("debt") or fisc.get("tga"):
        debt_all, tga_all = fisc.get("debt") or [], fisc.get("tga") or []
        data["fiscal"] = {
            "debt": debt_all[-1] if debt_all else None,
            "tga": tga_all[-1] if tga_all else None,
            "debt_s": [p[1] for p in debt_all[::max(1, len(debt_all) // 60)]],
            "tga_s": [p[1] for p in tga_all[::max(1, len(tga_all) // 60)]],
            "fetched": fisc.get("fetched"),
        }
    bls_d = outside.get("bls") or {}
    if bls_d.get("meta"):
        data["bls"] = {
            "meta": bls_d["meta"],
            "series": {k: [p[1] for p in v[-36:]] for k, v in (bls_d.get("series") or {}).items()},
            "fetched": bls_d.get("fetched"),
        }
    ct_d = outside.get("contracts") or {}
    if ct_d.get("by_ticker"):
        data["contracts"] = {"by_ticker": ct_d["by_ticker"], "fetched": ct_d.get("fetched")}
    fda_d = outside.get("fda") or {}
    if fda_d.get("recalls"):
        data["fda"] = {"recalls": fda_d["recalls"][:12], "fetched": fda_d.get("fetched")}
    data["attn"] = attention_summary(outside.get("pageviews"), list(companies_saved))  # Wikimedia: CC0
    data["kpis"] = kpis(filings, found, data["q"], data["stories"], date.today())
    if not public:
        data["names"] = {"px": "Tiingo", "news": "Finnhub",   # the providers' names: private copy only (site.js)
                         # the Short selling tab's words: they name FINRA's two measures, so they live here, private only
                         "shorts": {"cal": ", and FINRA's short interest dates", "vol": "Off-exchange short volume, each day", "si": "Short interest, each settlement date",
                                    "volShare": "Short volume share, latest day", "siLatest": "Short interest, latest",
                                    "volNote": "The share of the day's off-exchange volume (trades not on an exchange) that was marked short. "
                                               "Market makers short to fill buy orders, so this is not a count of bets against the company, "
                                               "and it is not short interest.",
                                    "siNote": "Shares sold short and not yet bought back, as brokers reported them for the settlement date. "
                                              "Days to cover: those shares ÷ average daily volume.",
                                    "none": "No FINRA short data saved for this company yet.",
                                    "noSi": "No short interest saved yet (FINRA publishes it twice a month).",
                                    "src": "FINRA daily short sale volume files and FINRA equity short interest. Personal use only: private copy."}}
        prices = extra.get("prices") or {}
        if (prices.get("closes") or {}).get(quant.BENCHMARK):
            data["stats"] = stats(prices, list(companies_saved))
        data["study"] = extra.get("study")
        if extra.get("pred_log") is not None:   # each written paper-prediction rule and its logged calls: private only
            import predictions
            data["pred"] = {"rules": predictions.by_rule(extra["pred_log"], prices), "version": predictions.RULES_VERSION,
                            "logged": len(extra["pred_log"])}
        data["paper"] = paper(extra["paper_folder"]) if extra.get("paper_folder") else None
        data["arena"] = extra.get("arena")   # the simulated Bot Arena: every bot's saved runs (private only)
        data["priceCoverage"] = extra.get("price_coverage")
        # dated filings and insider trades for the marks under each private price chart (the last year and a bit)
        data["daily"] = daily_time()                       # when the daily check runs (this Mac's schedule): private
        data["shorts"] = short_data(outside.get("shorts"), outside.get("short_interest"))   # FINRA: private only
        data["ev"] = events(filings, (date.today() - timedelta(days=380)).isoformat())
    return data


SEC_EDGAR_PREFIX = "https://www.sec.gov/Archives/edgar/data/"


def _num_trim(x, n=2):
    """Round floats to display precision; whole numbers become ints so JSON drops trailing '.0'."""
    if x is None:
        return None
    v = round(float(x), n)
    return int(v) if v == int(v) else v


def pack(data):
    """Return a wire-packed copy of siteData for to_script(): shared date calendars for attn/pos/rates,
    columnar trades with display-rounded numbers and a short SEC URL prefix, stats.co.*.px omitted
    (reconstructed in site.js from wsData.px, which holds the exact same closes), and proven-unused
    fields stripped. Never mutates `data` in place."""
    out = dict(data)

    # 1. Wikipedia attention: one shared date calendar instead of repeating 365 dates per company.
    attn = out.get("attn")
    if isinstance(attn, dict) and attn.get("cos"):
        cal = sorted({p[0] for v in attn["cos"].values() for p in (v.get("s") or ())})
        idx = {d: i for i, d in enumerate(cal)}
        cos = {}
        for t, v in attn["cos"].items():
            arr = [None] * len(cal)
            for d, cnt in v.get("s") or ():
                arr[idx[d]] = cnt
            cos[t] = {"article": v["article"], "v": arr, "now": v.get("now")}
        out["attn"] = {**attn, "d": cal, "cos": cos}

    # 2. CFTC positioning: all 8 markets share the same weekly calendar.
    pos = out.get("pos")
    if isinstance(pos, dict) and pos.get("markets"):
        cal = sorted({p[0] for m in pos["markets"] for p in (m.get("nets") or ())})
        idx = {d: i for i, d in enumerate(cal)}
        markets = []
        for m in pos["markets"]:
            arr = [None] * len(cal)
            for d, val in m.get("nets") or ():
                arr[idx[d]] = val
            markets.append({**m, "nets": arr})
        out["pos"] = {**pos, "d": cal, "markets": markets}

    # 3. Treasury spreads: s3m and s2y share the exact same trading-day calendar.
    rates = out.get("rates")
    if isinstance(rates, dict) and (rates.get("s3m") or rates.get("s2y")):
        cal = sorted({p[0] for k in ("s3m", "s2y") for p in (rates.get(k) or ())})
        idx = {d: i for i, d in enumerate(cal)}
        nr = {**rates, "sd": cal}
        for k in ("s3m", "s2y"):
            if rates.get(k):
                arr = [None] * len(cal)
                for d, val in rates[k]:
                    arr[idx[d]] = val
                nr[k] = arr
        out["rates"] = nr

    # 4. Insider trades: columnar rows, display-rounded numbers (no float noise), short SEC URL prefix.
    tr = out.get("trades")
    if isinstance(tr, dict) and tr:
        packed_tr = {}
        for t, rows in tr.items():
            packed_tr[t] = [
                [
                    x["d"], x["who"], x["role"], x["buy"],
                    _num_trim(x.get("sh"), 2),
                    None if x.get("px") is None else round(float(x["px"]), 2),
                    None if x.get("v") is None else round(float(x["v"])),
                    x["plan"],
                    ("^" + x["link"][len(SEC_EDGAR_PREFIX):]) if (x.get("link") or "").startswith(SEC_EDGAR_PREFIX) else (x.get("link") or ""),
                ]
                for x in rows
            ]
        out["trades"] = packed_tr

    # 5. Stats: drop co.*.px (identical to wsData.px[t].c, rebuilt in site.js) and unused rf_year.
    st = out.get("stats")
    if isinstance(st, dict) and st.get("co"):
        out["stats"] = {
            **st,
            "co": {t: {k: v for k, v in co.items() if k not in ("px", "rf_year")} for t, co in st["co"].items()},
        }

    # 6. Drop fields no browser script reads: stories.feeds/last, owners.top[].cik, findings[].pub.
    if isinstance(out.get("stories"), dict):
        out["stories"] = {
            t: [{k: v for k, v in s.items() if k not in ("feeds", "last")} for s in ss]
            for t, ss in out["stories"].items()
        }
    if isinstance(out.get("owners"), dict):
        out["owners"] = {
            t: {**o, "top": [{k: v for k, v in h.items() if k != "cik"} for h in o["top"]]} if o.get("top") else o
            for t, o in out["owners"].items()
        }
    if isinstance(out.get("findings"), list):
        out["findings"] = [{k: v for k, v in f.items() if k != "pub"} for f in out["findings"]]

    return out


def to_script(data):
    """The object as a <script type=application/json>, safe inside HTML."""
    return '<script type="application/json" id="siteData">' + json.dumps(pack(data), separators=(",", ":")).replace("</", "<\\/") + "</script>"
