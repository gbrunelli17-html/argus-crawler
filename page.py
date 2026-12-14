"""
page.py: turns the saved filings into dashboard.html (and the public copy). Moved out of argus_crawler.py, unchanged,
so that file is about fetching and checking and this one is about the page.

How the two files share things: this file borrows settings and helpers from argus_crawler.py, and argus_crawler.py hands
these functions back out under their old names (its last import), so `argus_crawler.write_dashboard` and the rest still
work. Load it through argus_crawler (`import argus_crawler`), never on its own first.
A few names are read as `sc.NAME` at the moment they're used, instead of copied in here at the start: those are
the ones the tests swap out on argus_crawler (file paths, load_cache), and a copy here wouldn't see the swap.
"""

import html
import json
import sys
import time
from datetime import date, datetime, timedelta

import argus_crawler as sc   # the one copy already loaded (argus_crawler.py registers itself under this name)
from argus_crawler import (CHECK_EVERY_MINUTES, FAVICON, FLAGGED_8K, FORMS, FORM_NAMES, ITEMS_8K, KEEP_13, KEEP_144,
                         KEEP_PER_COMPANY, PUBLIC_NEVER, REPORT_AMENDMENTS, SECTORS, SECTOR_OF, days_between,
                         main_owner, shares_text)
from dashboard import workspace as workspace_view
from dashboard import (big_picture, compare as compare_view, controls, coverage as coverage_view, crawler as crawler_view,
                       headlines_view, heatmap as heatmap_view, predictions_view, settings as dashboard_settings, site, site_data,
                       tape as tape_view, themes, view as findings_view)
from findings import log as findings_log, rules as findings


# ---------------- formatting ----------------

def money(v, unit="USD"):
    if unit == "USD/shares":
        return f"${v:,.2f}"
    a = abs(v)
    s = f"${a / 1e12:.2f}T" if a >= 1e12 else f"${a / 1e9:.1f}B" if a >= 1e9 else f"${a / 1e6:.1f}M" if a >= 1e6 else f"${a:,.0f}"
    return "-" + s if v < 0 else s


def nice_date(d):
    try:
        return datetime.strptime(d, "%Y-%m-%d").strftime("%b %-d, %Y")
    except ValueError:
        return datetime.strptime(d, "%Y-%m-%d").strftime("%b %d, %Y")  # Windows has no %-d


def period_text(start, end, kind):
    if kind == "instant":
        return f"as of {nice_date(end)}"
    return f"{'quarter' if days_between(start, end) < 200 else 'year'} ended {nice_date(end)}"


def insider_totals(ins):
    buys = sum(t["value"] for t in ins["txs"] if t["kind"] == "buy")
    sales = sum(t["value"] for t in ins["txs"] if t["kind"] == "sale")
    bsh = sum(t["shares"] for t in ins["txs"] if t["kind"] == "buy")
    ssh = sum(t["shares"] for t in ins["txs"] if t["kind"] == "sale")
    return buys, sales, bsh, ssh


def amendment_note(f):
    """One plain line about an amendment or a replaced Form 4, or "" if it's neither."""
    if f.get("superseded_by"):
        return "Corrected by a later amendment (4/A); only the corrected trades are counted"
    if f["form"] in REPORT_AMENDMENTS:
        what = f"{f['form'][:-2]} for the period ending {f['period']}" if f.get("period") else f"earlier {f['form'][:-2]}"
        return f"Amends the {what}" if f.get("amends") else f"Amends an {what} that isn't saved here"
    return ""


def summary(f):
    if amendment_note(f):
        return amendment_note(f)
    if not f.get("read") and f["form"] in ("10-Q", "10-K", "4", "144", "13G", "13D"):
        return "Not read yet"
    if f["form"] in ("10-Q", "10-K"):
        nums = f.get("numbers") or []
        if not nums:
            return "No tagged numbers found"
        n = nums[0]
        s = f"{n['label']} {money(n['now'], n['unit'])}"
        if "pct" in n:
            s += f", {'up' if n['pct'] >= 0 else 'down'} {abs(n['pct']):.0f}% from a year ago"
        return s
    if f["form"] == "4":
        ins = f["insider"]
        if ins.get("other_issuer"):
            return f"Not a {f['ticker']} insider trade: {f['ticker']} reporting its stake in {ins['other_issuer'].title()}"
        who = ("Corrected (4/A): " if f.get("amend") else "") + ins["owner"] + (f" ({ins['role']})" if ins["role"] else "")
        buys, sales, bsh, ssh = insider_totals(ins)
        if sales and sales >= buys:
            return f"{who} sold {ssh:,.0f} shares for {money(sales)}"
        if buys:
            return f"{who} bought {bsh:,.0f} shares for {money(buys)}"
        kinds = sorted({t["label"] for t in ins["txs"]}) or ["No stock traded (options only)"]
        return f"{who}: {', '.join(kinds).lower()}"
    if f["form"] in ("13G", "13D") and f.get("stake"):
        st = f["stake"]
        if st.get("other_issuer"):
            return f"Not about {f['ticker']}: {f['ticker']} reporting its stake in {st['other_issuer'].title()}"
        if st.get("unreadable"):
            return "Older format, not read"
        top = main_owner(st)
        if not top:
            return "No owner listed"
        when = f" as of {nice_date(st['event_date'])}" if st["event_date"] else ""
        return (f"{findings.plain_name(top['name'])} {'reports' if st['amend'] else 'newly reports'} {top['pct']:g}% "
                f"of the {findings.share_class(st['class'])}{when}")
    if f["form"] == "144" and f.get("planned"):
        p = f["planned"]
        who = p["seller"].title() + (f" ({p['relationship']})" if p["relationship"] else "")
        when = f" around {nice_date(p['approx_date'])}" if p["approx_date"] else ""
        return f"{who} plans to sell {p['shares']:,.0f} shares, about {money(p['value'])}{when}"
    if f["form"] == "8-K":
        codes = [c.strip() for c in (f.get("items") or "").split(",") if c.strip()]
        names = [ITEMS_8K.get(c, (f"Item {c}", False))[0] for c in codes if c != "9.01"] or \
                [ITEMS_8K.get(c, (f"Item {c}", False))[0] for c in codes]
        return " · ".join(names) or "No item list"
    return ""


def tone(f):
    """green / red / flag / '' for the row's summary color."""
    if f["form"] == "4" and f.get("insider"):
        buys, sales, _, _ = insider_totals(f["insider"])
        return "red" if sales and sales >= buys else "green" if buys else ""
    if f["form"] == "144" and f.get("planned"):
        return "red"   # a sale, even if it hasn't happened yet
    if f["form"] == "8-K":
        codes = [c.strip() for c in (f.get("items") or "").split(",")]
        return "flag" if any(ITEMS_8K.get(c, ("", False))[1] for c in codes) else ""
    if f["form"] in ("10-Q", "10-K") and f.get("numbers") and "pct" in f["numbers"][0]:
        return "green" if f["numbers"][0]["pct"] >= 0 else "red"
    return ""


# ---------------- dashboard ----------------

SEC_EDGAR_PREFIX = "https://www.sec.gov/Archives/edgar/data/"


def short_sec_url(url):
    """Trim the repeated SEC EDGAR archive prefix inside JSON payloads; JS restores it on decode."""
    return "^" + url[len(SEC_EDGAR_PREFIX):] if url and url.startswith(SEC_EDGAR_PREFIX) else (url or "")


def filing_detail_data(f):
    """Compact structured representation of detail_html(f) so 2,600+ filing details stay out of initial HTML
    and render on demand when a row is opened. Matches detail_html(f) branch-for-branch."""
    frm = f["form"]
    if frm in ("10-Q", "10-K"):
        nums = f.get("numbers") or []
        if not f.get("read"):
            return ["nr"]
        if not nums:
            return ["nn"]
        cards = []
        for n in nums:
            u = n["unit"]
            now_m = money(n["now"], u)
            now_p = period_text(n.get("now_start"), n["now_end"], n["kind"])
            if "before" in n:
                up = n.get("pct", 0) >= 0
                pct_s = f"{'+' if up else ''}{n['pct']:.1f}%" if "pct" in n else ""
                cards.append([n["label"], now_m, now_p, money(n["before"], u),
                              period_text(n.get("before_start"), n["before_end"], n["kind"]),
                              short_sec_url(n["before_link"]), pct_s, 1 if up else 0])
            else:
                cards.append([n["label"], now_m, now_p])
        return ["fin", cards]
    if amendment_note(f):
        return ["m", f"{amendment_note(f)}."]
    if frm == "4":
        if not f.get("read"):
            return ["nr"]
        ins = f["insider"]
        txs = [[t["date"], t["kind"], t["label"], f"{t['shares']:,.0f}",
                ("$%.2f" % t["price"]) if t["price"] else "",
                money(t["value"]) if t["value"] else ""] for t in ins["txs"]]
        return ["f4", ins["owner"], ins["role"] or "", txs]
    if frm in ("13G", "13D"):
        st = f.get("stake") or {}
        if not f.get("read"):
            return ["nr"]
        if st.get("other_issuer") or st.get("unreadable") or not st.get("owners"):
            return ["m", f"{summary(f)}."]
        owns = [[p["name"], shares_text(p), f"{p['pct']:g}%"] for p in st["owners"]]
        ev_d = nice_date(st["event_date"]) if st.get("event_date") else ""
        return ["13", owns, 1 if st["amend"] else 0, st["class"] or "", ev_d]
    if frm == "144":
        if not f.get("planned"):
            return ["nr"]
        p = f["planned"]
        approx = nice_date(p["approx_date"]) if p.get("approx_date") else ""
        s3 = [[nice_date(s["date"]), f"{s['shares']:,.0f}", money(s["proceeds"]) if s["proceeds"] else ""] for s in p["sold_3m"]]
        plans = [nice_date(d) for d in p["plan_dates"]]
        return ["144", p["seller"].title(), p["relationship"] or "", approx,
                f"{p['shares']:,.0f}", money(p["value"]) if p["value"] else "", s3, plans]
    if frm == "8-K":
        codes = [c.strip() for c in (f.get("items") or "").split(",") if c.strip()]
        return ["8k", codes]
    return None


def filing_row_data(f):
    """Columnar tuple for one filing row in #filingsData: [ticker, form, acc, date, summary, tone, is_new, short_link, detail]."""
    return [f["ticker"], f["form"], f["accession"], f["date"], summary(f), tone(f),
            1 if f["new"] else 0, short_sec_url(f["link"]), filing_detail_data(f)]


def filing_row_html(f):
    """Exact HTML for one closed filing row (single reference tested against dashboard/crawler.py's JS renderer)."""
    e = html.escape
    cls = "f" + f["form"].replace("-", "")
    new_badge = '<span class="new">NEW</span>' if f["new"] else ""
    return (f'<div class="row" data-t="{e(f["ticker"])}" data-s="{e(SECTOR_OF.get(f["ticker"], "Other"))}" '
            f'data-f="{e(f["form"])}" data-acc="{e(f["accession"])}" data-d="{e(f["date"][:7])}">'
            f'<button class="line">'
            f'<span class="tick">{e(f["ticker"])}</span>'
            f'<span class="badge {cls}">{e(f["form"])}</span>'
            f'<span class="what">{e(FORM_NAMES.get(f["form"], "Filing"))}<small class="{tone(f)}">{e(summary(f))}</small></span>'
            f'{new_badge}'
            f'<span class="date">{e(nice_date(f["date"]))}</span>'
            f'<span class="chev">›</span>'
            f'</button></div>')


def filings_payload(filings, companies):
    """Build the compact JSON object for #filingsData so rows render one page at a time in the browser."""
    rows = [filing_row_data(f) for f in filings
            if f["ticker"] in companies and not (f.get("stake") or {}).get("other_issuer")]
    return {
        "forms": dict(FORM_NAMES),
        "items8k": {k: [v[0], 1 if v[1] else 0] for k, v in ITEMS_8K.items()},
        "sectors": {t: SECTOR_OF.get(t, "Other") for t in companies},
        "rows": rows,
    }


def detail_html(f):
    e = html.escape
    if f["form"] in ("10-Q", "10-K"):
        nums = f.get("numbers") or []
        if not f.get("read"):
            return '<p class="muted">Not read yet. It\'ll try again next check.</p>'
        if not nums:
            return '<p class="muted">This filing has no tagged numbers the crawler knows how to read.</p>'
        cards = []
        for n in nums:
            u = n["unit"]
            if "before" in n:
                up = n.get("pct", 0) >= 0
                head = (f"{e(n['label'])} {'rose' if up else 'fell'} from <b>{money(n['before'], u)}</b> to "
                        f"<b>{money(n['now'], u)}</b>")
                pct = f'<span class="pct {"up" if up else "down"}">{"+" if up else ""}{n["pct"]:.1f}%</span>' if "pct" in n else ""
                before = (f'<div class="bn"><span>Before</span><b>{money(n["before"], u)}</b>'
                          f'<small>{e(period_text(n.get("before_start"), n["before_end"], n["kind"]))}</small>'
                          f'<a href="{e(n["before_link"])}" target="_blank" rel="noopener">source</a></div>')
            else:
                head, pct, before = f"{e(n['label'])}: <b>{money(n['now'], u)}</b>", "", \
                    '<div class="bn"><span>Before</span><b>—</b><small>no year-ago number found</small></div>'
            now = (f'<div class="bn"><span>Now</span><b>{money(n["now"], u)}</b>'
                   f'<small>{e(period_text(n.get("now_start"), n["now_end"], n["kind"]))}</small>'
                   f'<a href="{e(f["link"])}" target="_blank" rel="noopener">source</a></div>')
            tag = '<span class="tag">Changed</span>' if "before" in n else '<span class="tag plain">Reported</span>'
            cards.append(f'<div class="change"><div class="ch-head">{tag}{pct}</div>'
                         f'<p>{head}</p><div class="bns">{before}{now}</div></div>')
        return ('<div class="changes">' + "".join(cards) + '</div>'
                '<p class="muted small">Numbers come from the data the company tagged in its filing. Tap "source" to check them on SEC.gov.</p>')
    if amendment_note(f):
        return f'<p class="muted">{e(amendment_note(f))}.</p>'
    if f["form"] == "4":
        if not f.get("read"):
            return '<p class="muted">Not read yet. It\'ll try again next check.</p>'
        ins = f["insider"]
        rows = "".join(
            f'<tr class="{t["kind"]}"><td>{e(t["date"])}</td><td><span class="dot"></span>{e(t["label"])}</td>'
            f'<td>{t["shares"]:,.0f}</td><td>{"$%.2f" % t["price"] if t["price"] else "—"}</td>'
            f'<td>{money(t["value"]) if t["value"] else "—"}</td></tr>' for t in ins["txs"])
        who = e(ins["owner"]) + (f' · <span class="muted">{e(ins["role"])}</span>' if ins["role"] else "")
        table = (f'<table><thead><tr><th>Date</th><th>Type</th><th>Shares</th><th>Price</th><th>Value</th></tr></thead>'
                 f'<tbody>{rows}</tbody></table>') if rows else '<p class="muted">No common stock traded (options or derivatives only).</p>'
        return f'<p class="who">{who}</p>{table}'
    if f["form"] in ("13G", "13D"):
        st = f.get("stake") or {}
        if not f.get("read"):
            return '<p class="muted">Not read yet. It\'ll try again next check.</p>'
        if st.get("other_issuer") or st.get("unreadable") or not st.get("owners"):
            return f'<p class="muted">{e(summary(f))}.</p>'
        rows = "".join(f'<tr><td>{e(p["name"])}</td><td>{shares_text(p)}</td>'
                       f'<td>{p["pct"]:g}%</td></tr>' for p in st["owners"])
        what = ("A 13D is the longer form, for 5%+ owners who don't certify that they are passive investors."
                if f["form"] == "13D" else "A 13G is the short form for 5%+ owners who certify that they are passive investors.")
        return (f'<table><thead><tr><th>Owner</th><th>Shares</th><th>Of the class</th></tr></thead><tbody>{rows}</tbody></table>'
                f'<p class="muted small">{e(what)} {"This one updates an earlier filing." if st["amend"] else "This is the first filing, not an update."} '
                f'Class: {e(st["class"] or "not given")}. As of {e(nice_date(st["event_date"]) or "a date not given")}.</p>')
    if f["form"] == "144":
        if not f.get("planned"):
            return '<p class="muted">Not read yet. It\'ll try again next check.</p>'
        p = f["planned"]
        who = e(p["seller"].title()) + (f' · <span class="muted">{e(p["relationship"])}</span>' if p["relationship"] else "")
        rows = (f'<tr class="sale"><td>{e(nice_date(p["approx_date"]) or "not given")}</td><td><span class="dot"></span>Planned sale</td>'
                f'<td>{p["shares"]:,.0f}</td><td>—</td><td>{money(p["value"]) if p["value"] else "—"}</td></tr>')
        rows += "".join(f'<tr><td>{e(nice_date(s["date"]))}</td><td>Sold in the 3 months before</td><td>{s["shares"]:,.0f}</td>'
                        f'<td>—</td><td>{money(s["proceeds"]) if s["proceeds"] else "—"}</td></tr>' for s in p["sold_3m"])
        plan = (f'<p class="muted small">Says it is under a trading plan adopted {e(", ".join(nice_date(d) for d in p["plan_dates"]))}.</p>'
                if p["plan_dates"] else "")
        return (f'<p class="who">{who}</p><table><thead><tr><th>Date</th><th>Type</th><th>Shares</th><th>Price</th><th>Value</th>'
                f'</tr></thead><tbody>{rows}</tbody></table>{plan}'
                '<p class="muted small">A Form 144 is a notice of a planned sale. The value is the seller\'s estimate on the notice day. '
                'The Form 4 filed after the sale says what actually happened.</p>')
    if f["form"] == "8-K":
        codes = [c.strip() for c in (f.get("items") or "").split(",") if c.strip()]
        if not codes:
            return '<p class="muted">The SEC didn\'t list items for this one. Open it to see what it\'s about.</p>'
        lis = "".join(
            f'<li class="{"flag" if ITEMS_8K.get(c, ("", False))[1] else ""}"><code>{e(c)}</code>'
            f'{e(ITEMS_8K.get(c, (f"Item {c}", False))[0])}'
            f'{" <em>worth a closer look</em>" if ITEMS_8K.get(c, ("", False))[1] else ""}</li>' for c in codes)
        return f'<ul class="items">{lis}</ul>'
    return ""


def timeline_svg(ticker, filings):
    """Insider buys (teal, above) and sales (orange, below) over the last 12 months."""
    today = date.today()
    start = today - timedelta(days=365)
    pts = []
    for f in filings:
        if f["ticker"] != ticker or f["form"] != "4" or not f.get("insider"):
            continue
        for t in f["insider"]["txs"]:
            if t["kind"] not in ("buy", "sale") or not t["date"]:
                continue
            try:
                d = date.fromisoformat(t["date"][:10])
            except ValueError:
                continue
            if d >= start:
                pts.append((d, t, f["insider"]["owner"]))
    w, h = 300, 54
    mid = h / 2
    out = [f'<svg viewBox="0 0 {w} {h}" class="tl">',
           f'<line x1="0" y1="{mid}" x2="{w}" y2="{mid}" class="axis"/>']
    top = max([p[1]["value"] for p in pts] or [1])
    for d, t, who in pts:
        x = (d - start).days / 365 * (w - 8) + 4
        r = 2.5 + 6 * (t["value"] / top) ** 0.5 if top else 3
        y = mid - 8 - r if t["kind"] == "buy" else mid + 8 + r
        y = max(r, min(h - r, y))
        tip = html.escape(f"{who}: {t['label'].lower()} {t['shares']:,.0f} shares, {money(t['value'])} on {t['date']}")
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" class="{t["kind"]}"><title>{tip}</title></circle>')
    out.append("</svg>")
    buys = sum(1 for p in pts if p[1]["kind"] == "buy")
    sales = sum(1 for p in pts if p[1]["kind"] == "sale")
    return "".join(out), buys, sales


def quote_hit(k, word, text, page):
    """A spider stop for a sentence (not a number), in the same shape find_hits makes."""
    return {"k": k, "word": word, "page": page, "label": word, "nums": [], "snippet": text[:400],
            "line": text[:220], "verified": False, "checkable": False}


def add_text_scan_parts(f, hits, view, asked, missing, obs):
    """Add the press release (8-K), new risk factors and red-flag phrases (10-Q/10-K) to what the spider reads.
    Each gets its own labelled part after the filing's main text. Changes the lists in place."""
    press = f.get("press") or {}
    pd = press.get("doc")
    if f["form"] == "8-K" and pd:
        view.append({"type": "part", "label": f"Press release ({press.get('exhibit', 'EX-99')})"})
        for h in pd["hits"]:
            hits.append({**h, "k": "p" + h["k"]})
        for v in pd["view"]:
            view.append({**v, "k": "p" + v["k"]} if v["type"] == "hit" else v)
        asked += [f"{w} (press release)" for w in pd["asked"]]
        missing += [f"{w} (press release)" for w in pd["missing"]]
    flags = (f.get("text_scan") or {}).get("flags", []) + press.get("flags", [])
    rf = (f.get("text_scan") or {}).get("rf") or {}
    if rf.get("status") == "ok" and rf.get("added"):
        view.append({"type": "part", "label": f"New risk-factor passages (vs the {f['form']} filed {nice_date(rf['against_date'])})"})
        for i, p in enumerate(rf["added"][:4]):
            k = f"rf{i}"
            hits.append(quote_hit(k, "New risk factor", p["text"], p["page"]))
            view += [{"type": "page", "page": p["page"]}, {"type": "hit", "k": k}]
        obs.append({"key": "rf0", "text": f"{rf['n_added']} new risk-factor sentence{'s' if rf['n_added'] != 1 else ''}, {rf['n_removed']} dropped",
                    "detail": f"Compared with the previous {f['form']}; {rf['kept']} sentences carried over"})
    if flags:
        view.append({"type": "part", "label": "Red-flag phrases"})
        for i, x in enumerate(flags[:4]):
            k = f"rx{i}"
            hits.append(quote_hit(k, x["label"], x["quote"], x["page"]))
            view += [{"type": "page", "page": x["page"]}, {"type": "hit", "k": k}]
            obs.append({"key": k, "text": "Worth a closer look", "detail": x["label"]})


def stage_item(f):
    """What the crawler animation reads from one filing. Real values only."""
    base = {"acc": f["accession"], "ticker": f["ticker"], "company": f["company"], "form": f["form"],
            "date": nice_date(f["date"]), "new": f["new"]}
    d = f.get("doc_read")
    if d and f["form"] == "4" and f.get("insider"):
        # the real Form 4: the same reading as below, with what the trades add up to as the observation
        ins = f["insider"]
        buys, sales, bsh, ssh = insider_totals(ins)
        first_tx = next((h["k"] for h in d["hits"] if h["checkable"]), None)
        obs = []
        if (sales or buys) and first_tx:
            sold = sales >= buys
            obs.append({"key": first_tx, "text": f"{'Sold' if sold else 'Bought'} {money(sales if sold else buys)} of stock",
                        "detail": f"{(ssh if sold else bsh):,.0f} shares by {ins['owner']}" + (f", {ins['role']}" if ins.get("role") else "")})
        hits = {h["k"]: h for h in d["hits"]}
        view = [{"type": "hit", "h": hits[v["k"]]} if v["type"] == "hit" else v for v in d["view"]]
        return {**base, "kind": "doc", "sec": True, "pages": d["pages"], "asked": d["asked"], "words": d["asked"],
                "hits": d["hits"], "missing": d["missing"], "observations": obs, "view": view, "owner": ins["owner"]}
    if d and f["form"] in ("144", "13G", "13D"):
        # the real Form 144 / Schedule 13: what it says, checked against the saved numbers
        obs, first = [], next((h["k"] for h in d["hits"] if h["checkable"]), None)
        if f["form"] == "144" and f.get("planned") and first:
            pl = f["planned"]
            obs.append({"key": first, "text": f"Plans to sell {money(pl['value'])} of stock",
                        "detail": f"{pl['shares']:,.0f} shares" + (f", around {pl['approx_date']}" if pl.get("approx_date") else "")})
        elif f.get("stake") and first:
            top = main_owner(f["stake"])
            if top:
                obs.append({"key": first, "text": f"{top['pct']:g}% of the class", "detail": f"{top['name']}"})
        hits = {h["k"]: h for h in d["hits"]}
        view = [{"type": "hit", "h": hits[v["k"]]} if v["type"] == "hit" else v for v in d["view"]]
        return {**base, "kind": "doc", "sec": True, "pages": d["pages"], "asked": d["asked"], "words": d["asked"],
                "hits": d["hits"], "missing": d["missing"], "observations": obs, "view": view}
    if d and f["form"] in ("10-Q", "10-K", "8-K"):
        # crawl the real filing text
        hit_for = {h["word"]: h["k"] for h in d["hits"]}
        obs = []
        if f["form"] in ("10-Q", "10-K"):
            nums = {n["label"]: n for n in f.get("numbers") or []}
            for n in sorted([n for n in nums.values() if "pct" in n], key=lambda n: -abs(n["pct"]))[:2]:
                if n["label"] in hit_for:
                    obs.append({"key": hit_for[n["label"]], "text": f"{n['label']} {'up' if n['pct'] >= 0 else 'down'} {abs(n['pct']):.1f}% vs a year ago",
                                "detail": f"{money(n['before'], n['unit'])} then, {money(n['now'], n['unit'])} now"})
            rev, ni = nums.get("Revenue"), nums.get("Net income")
            if rev and ni and rev["now"] and rev["now_end"] == ni["now_end"] and "Net income" in hit_for:
                obs.append({"key": hit_for["Net income"], "text": f"Net margin {ni['now'] / rev['now'] * 100:.1f}%",
                            "detail": f"Net income {money(ni['now'])} on revenue {money(rev['now'])}"})
        else:
            for h in d["hits"]:
                code = h["word"].replace("Item ", "")
                name, flag = ITEMS_8K.get(code, (h["word"], False))
                if flag:
                    obs.append({"key": h["k"], "text": "Worth a closer look", "detail": name})
        hits_list, view_raw = list(d["hits"]), list(d["view"])
        asked, missing = list(d["asked"]), list(d["missing"])
        add_text_scan_parts(f, hits_list, view_raw, asked, missing, obs)
        hits = {h["k"]: h for h in hits_list}
        view = [{"type": "hit", "h": hits[v["k"]]} if v["type"] == "hit" else v for v in view_raw]
        return {**base, "kind": "doc", "sec": True, "pages": d["pages"], "asked": asked, "words": asked,
                "hits": hits_list, "missing": missing, "observations": obs, "view": view}
    if f["form"] in ("10-Q", "10-K") and f.get("numbers"):
        flows, instants, obs = [], [], []
        for n in f["numbers"]:
            r = {"label": n["label"], "now": money(n["now"], n["unit"]),
                 "before": money(n["before"], n["unit"]) if "before" in n else "",
                 "instant": n["kind"] == "instant"}
            if "pct" in n:
                r["pct"] = f"{'+' if n['pct'] >= 0 else ''}{n['pct']:.1f}%"
                r["up"] = n["pct"] >= 0
            (instants if r["instant"] else flows).append(r)
        nums = {n["label"]: n for n in f["numbers"]}
        for n in sorted([n for n in f["numbers"] if "pct" in n], key=lambda n: -abs(n["pct"]))[:2]:
            obs.append({"key": n["label"], "text": f"{n['label']} {'up' if n['pct'] >= 0 else 'down'} {abs(n['pct']):.1f}% vs a year ago",
                        "detail": f"{money(n['before'], n['unit'])} then, {money(n['now'], n['unit'])} now"})
        rev, ni = nums.get("Revenue"), nums.get("Net income")
        if rev and ni and rev["now"] and rev["now_end"] == ni["now_end"]:
            obs.append({"key": "Net income", "text": f"Net margin {ni['now'] / rev['now'] * 100:.1f}%",
                        "detail": f"Net income {money(ni['now'])} on revenue {money(rev['now'])}"})
        first_flow = next((n for n in f["numbers"] if n["kind"] == "flow"), None)
        first_inst = next((n for n in f["numbers"] if n["kind"] == "instant"), None)
        return {**base, "kind": "fin", "flows": flows, "instants": instants, "observations": obs,
                "periodNow": nice_date(first_flow["now_end"]) if first_flow else "",
                "periodBefore": nice_date(first_flow["before_end"]) if first_flow and "before_end" in first_flow else "",
                "instNow": nice_date(first_inst["now_end"]) if first_inst else "",
                "instBefore": nice_date(first_inst["before_end"]) if first_inst and "before_end" in first_inst else ""}
    if f["form"] == "4" and f.get("insider") and f["insider"]["txs"]:
        ins = f["insider"]
        txs = [{"date": t["date"], "label": t["label"], "kind": t["kind"], "shares": f"{t['shares']:,.0f}",
                "price": f"${t['price']:,.2f}" if t["price"] else "", "value": money(t["value"]) if t["value"] else ""}
               for t in ins["txs"][:4]]
        buys, sales, bsh, ssh = insider_totals(ins)
        obs = []
        if sales or buys:
            sold = sales >= buys
            obs.append({"key": "tx0", "text": f"{'Sold' if sold else 'Bought'} {money(sales if sold else buys)} of stock",
                        "detail": f"{(ssh if sold else bsh):,.0f} shares by {ins['owner']}"})
        return {**base, "kind": "f4", "owner": ins["owner"], "role": ins["role"], "txs": txs, "observations": obs}
    if f["form"] == "8-K" and f.get("items"):
        items = []
        for c in [c.strip() for c in f["items"].split(",") if c.strip()][:6]:
            name, flag = ITEMS_8K.get(c, (f"Item {c}", False))
            items.append({"code": c, "name": name, "flag": flag})
        obs = [{"key": f"it{i}", "text": "Worth a closer look", "detail": x["name"]} for i, x in enumerate(items) if x["flag"]]
        return {**base, "kind": "8k", "items": items, "observations": obs}
    return None


def source_rows(public):
    """Each outside source for the Sources and Data pages: what it gives, how the last fetch went, what's saved,
    and its terms. Only statuses and counts: no FINRA, Tiingo or Finnhub numbers, and no FRED at all."""
    rows = []
    every = {"SEC EDGAR filings": "Each check", "SEC insider data sets": "Quarterly (data sets), each check (Form 4s)",
             "SEC XBRL frames": "Once a day", "SEC Form 13F data sets": "Quarterly", "GDELT company news": "Each check, a few companies at a time",
             "Fed RSS": "Each check", "GDELT topics": "Each check", "Finnhub": "Each check", "EIA": "Each check (EIA updates weekly)",
             "EIA grid monitor": "Each check (EIA updates hourly)", "Treasury yield curve": "Each check (Treasury publishes by 6 PM ET)", "ECB key interest rates": "Each check (changes after Governing Council decisions)", "ECB reference rates": "Each check (the ECB publishes around 16:00 CET)", "CFTC Commitments of Traders": "Weekly (Tuesday's positions, out Friday 3:30 PM ET)", "Wikimedia pageviews": "Each check (a day behind)",
             "FINRA short volume": "Daily", "FINRA short interest": "Twice a month", "Tiingo prices": "Once, then gaps",
             "Finnhub quotes": "After each session ends", "FRED": "Each time the page is viewed (with --serve)"}
    def add(name, what, status, detail="", saved="", terms="", private=False):
        if private and public:
            return
        rows.append({"name": name, "what": what, "status": status, "detail": str(detail)[:160], "saved": saved, "terms": terms,
                     "private": private, "every": every.get(name, ""),
                     "id": "".join(ch if ch.isalnum() else "-" for ch in name.lower()).strip("-")})
    saved = sc.load_cache(sc.DATA_FILE)
    fl = saved.get("filings", [])
    add("SEC EDGAR filings", "10-K, 10-Q, 8-K, Form 4, 144, 13G/13D for each watched company", "ok" if fl else "not fetched", "",
        f"{len(fl)} filings, newest {max((f['date'] for f in fl), default='none')}", "Public data; under 10 requests a second")
    ih = sc.load_cache(sc.INSIDER_HISTORY_FILE)
    add("SEC insider data sets", "Every Form 4 for the last 12 quarters", "ok" if ih.get("quarters") else "not fetched", "",
        f"{len(ih.get('quarters', []))} quarters, through {ih.get('through', '?')}", "Public data")
    fr = sc.load_cache(sc.FRAMES_FILE)
    add("SEC XBRL frames", "Every large company's revenue and margins, to place the watched ones", "ok" if fr.get("quarters") else "not fetched", "",
        ", ".join(fr.get("quarters", [])), "Public data")
    h13 = sc.load_cache(sc.HOLDINGS_13F_FILE)
    add("SEC Form 13F data sets", "Big funds' holdings, newest two quarters", "ok" if h13.get("windows") else "not fetched", "",
        ", ".join(h13.get("windows", [])), "Public data")
    news = sc.load_news()
    okn = sum(1 for v in news.values() if isinstance(v, dict) and v.get("status") == "ok")
    add("GDELT company news", "Headline counts and titles for each company", "ok" if okn else "not fetched",
        f"{okn} of {len(news)} companies fetched" if news else "", "last 14 days", "Titles and links only; often refuses requests (HTTP 429)")
    hl = sc.load_cache(sc.HEADLINES_FILE)
    for name, st in (hl.get("sources") or {}).items():
        add(name, {"Fed RSS": "Federal Reserve press releases", "GDELT topics": "Oil, gas, economy and world headlines",
                   "Finnhub": "Company headlines"}.get(name, "Headlines"), st.get("status", "?"), st.get("detail", ""),
            "", "Personal use only" if name == "Finnhub" else "Titles and links only", private=name == "Finnhub")
    en = sc.load_cache(sc.ENERGY_FILE)
    add("EIA", "Oil and gas prices and stocks", (en.get("status") or {}).get("status", "not fetched"), (en.get("status") or {}).get("detail", ""),
        "", "Public domain; the key is scrubbed from errors")
    gr = sc.load_cache(sc.GRID_FILE)
    add("EIA grid monitor", "How much electricity the lower 48 states use, daily and hourly", (gr.get("status") or {}).get("status", "not fetched"),
        (gr.get("status") or {}).get("detail", ""), f"{len(gr.get('daily') or {})} days" if gr.get("daily") else "", "Public domain; the key is scrubbed from errors")
    ek = sc.load_cache(sc.ECB_FILE)
    add("ECB key interest rates", "The ECB's deposit facility, main refinancing and marginal lending rates, every change since 1999",
        (ek.get("status") or {}).get("status", "not fetched"), (ek.get("status") or {}).get("detail", ""),
        f"{sum(len(v) for v in (ek.get('rates') or {}).values())} changes" if ek.get("rates") else "", "Free reuse with the ECB cited as the source")
    fr = sc.load_cache(sc.FX_FILE)
    add("ECB reference rates", "How much of 29 currencies one euro bought, each working day since 2016",
        (fr.get("status") or {}).get("status", "not fetched"), (fr.get("status") or {}).get("detail", ""),
        f"{len(fr.get('days') or {})} days" if fr.get("days") else "", "Free reuse with the ECB cited as the source; for information purposes only")
    ct = sc.load_cache(sc.COT_FILE)
    add("CFTC Commitments of Traders", "Who holds futures in oil, gas, gold, copper, Treasuries and stock indexes, each week since 2006",
        (ct.get("status") or {}).get("status", "not fetched"), (ct.get("status") or {}).get("detail", ""),
        f"{sum(len(w) for w in (ct.get('weeks') or {}).values())} market-weeks" if ct.get("weeks") else "", "Public domain; credit the CFTC")
    fd_st = sc.load_cache(sc.FISCAL_FILE)
    add("Treasury Fiscal Data", "Daily US public debt and Treasury General Account (TGA) operating cash balance",
        "ok" if fd_st.get("debt") else "not fetched", f"Fetched {fd_st.get('fetched', '')}" if fd_st.get("debt") else "",
        f"{len(fd_st.get('debt') or [])} debt days, {len(fd_st.get('tga') or [])} TGA days" if fd_st.get("debt") else "", "US government public domain")
    bls_st = sc.load_cache(sc.BLS_FILE)
    add("BLS Public Data", "Monthly US CPI-U inflation, unemployment rate, nonfarm payrolls, and PPI",
        "ok" if bls_st.get("series") else "not fetched", f"Fetched {bls_st.get('fetched', '')}" if bls_st.get("series") else "",
        f"{len(bls_st.get('series') or {})} macro series" if bls_st.get("series") else "", "US government public domain")
    usa_st = sc.load_cache(sc.USASPENDING_FILE)
    add("USAspending Contracts", "Annual federal contract obligations by verified parent UEI (obligations != revenue)",
        "ok" if usa_st.get("by_ticker") else "not fetched", f"Fetched {usa_st.get('fetched', '')}" if usa_st.get("by_ticker") else "",
        f"{len(usa_st.get('by_ticker') or {})} companies" if usa_st.get("by_ticker") else "", "US government public domain")
    fda_st = sc.load_cache(sc.OPENFDA_FILE)
    add("OpenFDA Enforcement", "Recent US FDA drug recall and enforcement reports",
        "ok" if fda_st.get("recalls") else "not fetched", f"Fetched {fda_st.get('fetched', '')}" if fda_st.get("recalls") else "",
        f"{len(fda_st.get('recalls') or [])} reports" if fda_st.get("recalls") else "", "US government public domain")
    tr = sc.load_cache(sc.TREASURY_FILE)
    add("Treasury yield curve", "What the U.S. government pays to borrow, 1 month to 30 years, each trading day since 2016",
        (tr.get("status") or {}).get("status", "not fetched"), (tr.get("status") or {}).get("detail", ""),
        f"{len(tr.get('days') or {})} days" if tr.get("days") else "", "U.S. government work: not subject to copyright")
    pv = sc.load_cache(sc.PAGEVIEWS_FILE)
    add("Wikimedia pageviews", "Daily views of each company's English Wikipedia article (articles found by SEC CIK on Wikidata)",
        (pv.get("status") or {}).get("status", "not fetched"), (pv.get("status") or {}).get("detail", ""),
        f"{sum(1 for v in (pv.get('views') or {}).values() if v)} companies" if pv.get("views") else "", "CC0: free to save and show; one request at a time")
    add("FINRA short volume", "Daily off-exchange short volume", "ok" if sc.load_cache(sc.SHORTS_FILE).get("days") else "not fetched", "",
        f"{len(sc.load_cache(sc.SHORTS_FILE).get('days', {}))} days", "Personal use only", private=True)
    add("FINRA short interest", "Shares sold short, twice a month", "ok" if sc.load_cache(sc.SHORT_INTEREST_FILE).get("dates") else "not fetched", "",
        f"{len(sc.load_cache(sc.SHORT_INTEREST_FILE).get('dates', {}))} settlement dates", "Personal use only", private=True)
    px = sc.load_cache(sc.PRICES_FILE)
    add("Tiingo prices", "Five years of daily prices, volume, dividends, splits", (px.get("tiingo_status") or {}).get("status", "not fetched"),
        (px.get("tiingo_status") or {}).get("detail", ""), f"{len(px.get('closes', {}))} tickers", "Internal Use Only", private=True)
    add("Finnhub quotes", "Each day's close after the market ends", (px.get("status") or {}).get("status", "not fetched"),
        (px.get("status") or {}).get("detail", ""), "", "Personal use only", private=True)
    add("FRED", "Economy numbers on Big picture", "live", "Fetched fresh by --serve each time the page is viewed", "never saved",
        "Shown with FRED's notice; numbers are never saved", private=True)
    return rows


def check_rows(log_rows, keep=60):
    """The Daily note: each check day's newly seen findings (the findings log), newest day first."""
    by_day = {}
    for r in log_rows or []:
        if r.get("type") == "finding" and r.get("why_logged") == findings_log.NEW:
            by_day.setdefault(r["first_seen"], []).append({
                "t": r["ticker"], "rule": r["rule"], "title": findings_view.RULE_TITLES.get(r["rule"], r["rule"]),
                "s": r.get("strength"), "d": str(r.get("date") or r["first_seen"])[:10], "text": r.get("sentence", ""),
                "link": r.get("link", ""), "why": ""})
        elif r.get("type") == "check":
            by_day.setdefault(r["date"], [])
    return [{"day": d, "new": by_day[d]} for d in sorted(by_day, reverse=True)[:keep]]


def refresh_tag(seconds):
    """How often the open page reloads to pick up new data. The page's script does the reloading, so it can wait
    while you're using a pop-out window or have a document loaded; the <noscript> tag is the fallback."""
    return (f'<meta name="crawler-refresh" content="{seconds}">'
            f'<noscript><meta http-equiv="refresh" content="{seconds}"></noscript>')


def pack_stage_item(item):
    """Avoid repeating each hit object inside `view`: keep only its key `k` when `item['hits']` already has it.
    Both dashboard/crawler.py and dashboard/view.py resolve `v.h || hitByK[v.k]`."""
    if not item or not item.get("view") or not item.get("hits"):
        return item
    keys = {h["k"] for h in item["hits"] if isinstance(h, dict) and "k" in h}
    view = [{"type": "hit", "k": v["h"]["k"]}
            if v.get("type") == "hit" and isinstance(v.get("h"), dict) and v["h"].get("k") in keys else v
            for v in item["view"]]
    return {**item, "view": view}


def write_dashboard(filings, companies, updating=False, public=False):
    """public=True: the copy for a public website, in public/index.html. It leaves out FINRA data and the FRED
    slot, never refreshes itself, and refuses to save if FINRA content got in anyway."""
    e = html.escape
    looping = "--loop" in sys.argv and not public
    updating = updating and not public
    tickers = list(companies)
    by_acc = {f["accession"]: f for f in filings}

    # findings: worked out fresh from the saved filings every time (it takes a few milliseconds)
    try:
        found, fstats = findings.build_findings(filings, {t: SECTOR_OF.get(t, "Other") for t in companies}, FLAGGED_8K, companies, **sc.outside_data(public))
        fstats["public"] = public
        fstats["holdings_13f"] = sc.load_cache(sc.HOLDINGS_13F_FILE).get("companies", {})   # public SEC data, fine in both copies
    except Exception as ex:   # never let findings stop the dashboard
        print(f"Couldn't build findings for the dashboard: {ex}")
        found, fstats = [], {"public": public}
    # which findings each filing is behind, so the crawler can say so when it reads that filing
    finding_notes = {}
    for x in found:
        for acc in x["docs"]:
            finding_notes.setdefault(acc, []).append({"text": x["text"], "strength": x["strength"],
                                                      "why": x["strength_why"], "rule": findings_view.RULE_TITLES.get(x["rule"], x["rule"])})
    # what the crawler reads for each filing behind a finding (used by the "Watch the crawler read it" buttons)
    fdocs = {}
    for acc in dict.fromkeys(a for x in found for a in x["docs"]):
        item = stage_item(by_acc[acc]) if acc in by_acc else None
        if item:
            fdocs[acc] = {**item, "findings": finding_notes.get(acc, [])}
    try:
        findings_html = findings_view.render(found, fstats, filings, {t: SECTOR_OF.get(t, "Other") for t in companies},
                                             list(SECTORS), set(fdocs))
    except Exception as ex:
        print(f"Couldn't draw the findings section: {ex}")
        findings_html = f'<section id="findings"><h2>What stands out</h2><p class="muted">Couldn\'t draw the findings: {e(str(ex))}</p></section>'
    try:   # the company deep-dive panels (hidden until a "Deep dive" button opens one)
        findings_html += findings_view.deep_dives(found, fstats, filings, companies, sc.load_news(), {t: SECTOR_OF.get(t, "Other") for t in companies})
    except Exception as ex:
        print(f"Couldn't draw the company deep-dives: {ex}")
    sector_of = {t: SECTOR_OF.get(t, "Other") for t in companies}
    try:   # the insider tape and the data coverage table: extras, so a problem in one never stops the page
        tape_html = tape_view.insider_tape(filings, sector_of)
    except Exception as ex:
        print(f"Couldn't draw the insider tape: {ex}")
        tape_html = f'<p class="muted">Couldn\'t draw the insider tape: {e(str(ex))}</p>'
    try:   # the Compare tab: two companies side by side, from what's already saved (dashboard/compare.py)
        conv = fstats.get("convergence") or {}
        first_two = [p["ticker"] for p in big_picture.ranked_companies(found, conv)][:2]
        compare_html = compare_view.render(found, filings, companies, sector_of, conv, money, timeline_svg, first_two)
    except Exception as ex:
        print(f"Couldn't draw the Compare tab: {ex}")
        compare_html = f'<div class="sec-h" id="compareSec"><h2>Compare</h2><p class="muted">Couldn\'t draw it: {e(str(ex))}</p></div>'
    try:   # oil and gas (EIA, public domain) and the headline store; each panel says what's missing (dashboard/headlines_view.py)
        energy_html = headlines_view.energy_panel(sc.load_cache(sc.ENERGY_FILE))
        headlines_html = headlines_view.headlines_panel(sc.load_cache(sc.HEADLINES_FILE), public)   # public: no Finnhub
    except Exception as ex:
        print(f"Couldn't draw the oil, gas and headline panels: {ex}")
        energy_html = headlines_html = f'<p class="muted">Couldn\'t draw it: {e(str(ex))}</p>'
    paper_html = ""
    if not public:   # paper predictions: the private page only, never the public copy
        try:
            paper_html = predictions_view.render(sc.predictions.read_log(sc.PREDICTIONS_LOG_FILE), sc.load_cache(sc.PRICES_FILE))
        except Exception as ex:
            print(f"Couldn't draw the paper predictions: {ex}")
    try:   # the Big picture tab: a summary of everything above (dashboard/big_picture.py)
        # the findings log stays off the public copy (it holds FINRA-based findings too)
        big_html = big_picture.render(found, fstats, filings, sector_of, list(SECTORS),
                                      None if public else findings_log.read_log(sc.FINDINGS_LOG_FILE),
                                      energy_html, headlines_html, "")   # paper predictions: the League page
    except Exception as ex:
        print(f"Couldn't draw the Big picture: {ex}")
        big_html = f'<div class="sec-h" id="bigPicture"><h2>Big picture</h2><p class="muted">Couldn\'t draw it: {e(str(ex))}</p></div>'
    try:   # the Workspace: one company at a glance (dashboard/workspace.py); prices only on the private page
        ws_html = workspace_view.render(workspace_view.payload(
            found, fstats, companies, sector_of, {} if public else sc.load_cache(sc.PRICES_FILE), public,
            headlines=sc.load_cache(sc.HEADLINES_FILE),
            paper=None if public else sc.predictions.read_log(sc.PREDICTIONS_LOG_FILE)))
    except Exception as ex:
        print(f"Couldn't draw the Workspace: {ex}")
        ws_html = f'<div class="sec-h" id="workspace"><h2>Workspace</h2><p class="muted">Couldn\'t draw it: {e(str(ex))}</p></div>'
    try:
        coverage_html = coverage_view.coverage(filings, companies, sc.outside_data(public), public,
                                               {"4": KEEP_PER_COMPANY, "144": KEEP_144, "13": KEEP_13})
    except Exception as ex:
        print(f"Couldn't draw the data coverage table: {ex}")
        coverage_html = f'<p class="muted">Couldn\'t draw the data coverage table: {e(str(ex))}</p>'
    per_ticker = {}
    for x in found:
        per_ticker[x["ticker"]] = per_ticker.get(x["ticker"], 0) + 1

    # company cards
    cards = []
    for t, c in companies.items():
        svg, buys, sales = timeline_svg(t, filings)
        dl = c.get("deadline")
        if dl:
            days_left = (date.fromisoformat(dl["due"]) - date.today()).days
            dl_html = (f'<div class="dl"><span>Next {e(dl["form"])} due</span><b>{e(nice_date(dl["due"]))}</b>'
                       f'<small>in {days_left} days · estimated ({dl["days"]} days after {e(nice_date(dl["period_end"]))})</small></div>')
        else:
            dl_html = '<div class="dl"><span>Next filing</span><b>Unknown</b></div>'
        cards.append(f'''
      <div class="co" data-t="{e(t)}" data-s="{e(SECTOR_OF.get(t, "Other"))}" data-n="{per_ticker.get(t, 0)}" data-due="{e(dl["due"]) if dl else ""}">
        <div class="co-top"><b>{e(t)}</b><span>{e(c["name"])}</span><em class="sec">{e(SECTOR_OF.get(t, "Other"))}</em></div>
        {dl_html}
        <div class="tl-wrap">{svg}<div class="tl-legend"><span class="g">{buys} buys</span><span class="r">{sales} sales</span><span class="muted">last 12 months, from filings read</span></div></div>
        {f'<span class="co-fd">{per_ticker[t]} finding{"s" if per_ticker[t] != 1 else ""}</span>' if per_ticker.get(t) else ""}
        <button class="co-deep" data-t="{e(t)}">Deep dive ›</button>
      </div>''')

    sectors = list(dict.fromkeys(SECTOR_OF.get(t, "Other") for t in tickers))
    chips = '<button class="chip on" data-s="ALL">All sectors</button>' + "".join(
        f'<button class="chip" data-s="{e(x)}">{e(x)}</button>' for x in sectors)
    form_chips = '<button class="chip on" data-f="ALL">All types</button>' + "".join(
        f'<button class="chip" data-f="{e(f)}">{e(FORM_NAMES.get(f, f))}</button>' for f in sorted(FORMS))

    filings_json = json.dumps(filings_payload(filings, companies), separators=(",", ":")).replace("</", "<\\/")

    new_count = sum(1 for f in filings if f["new"])
    # the page's title states what it found, not what it is
    lined_up = sum(1 for x in found if x["rule"] == "convergence")
    headline = (f"{len(found)} things stand out across {len(tickers)} companies"
                + (f", and {lined_up} where several sources line up" if lined_up else "")) if found else f"Watching {len(tickers)} companies"
    # what the crawler animation reads: newest filings first, NEW ones before everything
    stage = [x for x in (stage_item(f) for f in filings if f["ticker"] in companies) if x]
    for x in stage:
        x["findings"] = finding_notes.get(x["acc"], [])
    # NEW filings first, then the filings behind the strongest findings, then the rest
    top_strength = lambda x: max([findings.STRENGTH_RANK[n["strength"]] for n in x["findings"]] or [0])
    rank = lambda x: (not x["new"], -top_strength(x), 0 if x.get("sec") and x["form"] != "8-K" else 1 if x.get("sec") else 2 if x["kind"] == "fin" else 3)
    stage = sorted(stage, key=rank)[:12]
    page = site.render({
        "REFRESH": refresh_tag(20) if updating else refresh_tag(CHECK_EVERY_MINUTES * 60) if looping else "",
        "FAVICON": FAVICON,
        "TITLE": f"ARGUS ({new_count} new)" if new_count else "ARGUS",
        "UPDATED": '<b class="upd">Checking the SEC for new filings; this page updates itself when done</b>' if updating
                   else "Updated " + e(time.strftime("%b %d, %I:%M %p")) + (f", every {CHECK_EVERY_MINUTES} min" if looping else ""),
        "SETTINGS_HEAD": dashboard_settings.HEAD_JS,
        "CRAWLER_CSS": crawler_view.CSS,
        "FINDINGS_CSS": findings_view.CSS,
        "PANELS_CSS": tape_view.CSS + big_picture.CSS + headlines_view.CSS + ("" if public else predictions_view.CSS) + compare_view.CSS
                      + ("" if public else controls.CSS) + heatmap_view.CSS + coverage_view.CSS + workspace_view.CSS,
        "SETTINGS_CSS": dashboard_settings.CSS,
        "RUN_BTN": "" if public else controls.BUTTON_HTML,    # the public page can't run anything
        "SETTINGS_BTN": dashboard_settings.BUTTON_HTML,
        "CHIPS": chips,
        "WORKSPACE": ws_html,
        "BIG_PICTURE": big_html,
        "FINDINGS": findings_html,
        "TAPE": tape_html,
        "CRAWL": crawler_view.CRAWL_HTML.replace("__SPIDER_BAR__", themes.SPIDER_BAR),
        "READ": crawler_view.READ_HTML,
        "CARDS_BLOCK": crawler_view.CARDS_HTML.replace("__CARDS__", "".join(cards)),
        "COMPARE": compare_html,
        "FILINGS_BLOCK": crawler_view.FILINGS_HTML.replace("__FORMCHIPS__", form_chips).replace(
            "__FILINGS_DATA__", filings_json),
        "COVERAGE": coverage_html,
        "LEAGUE_BLOCK": "" if public else f'<div class="blk" data-blk="league"><div class="sec-h" id="leagueSec"><h2>Paper predictions</h2>'
                                          f'<p>Logged before the result was known, scored against two plain guesses.</p></div>{paper_html}</div>',
        "PRICES_LINK": "" if public else '<a href="#data/prices">Prices</a>',
        "SIM_LINKS": "" if public else '<a href="#sim/paper">Paper account</a><a href="#sim/replay">Replay</a><a href="#backtest">Backtest</a>',
        "FOOT_SOURCES": "Data from SEC EDGAR and GDELT" if public else "Data from SEC EDGAR, FINRA, GDELT, EIA, Tiingo and Finnhub (personal use)",
        "SETTINGS_PANEL": dashboard_settings.PANEL_HTML.replace("__PAPER_TOGGLE__", ""),
        "RUN_PANEL": "" if public else controls.PANEL_HTML,
        "CRAWLER_JS": crawler_view.JS.replace("__STAGE__", json.dumps([pack_stage_item(x) for x in stage], separators=(",", ":")).replace("</", "<\\/"))
                      .replace("__SPIDER_COLORS__", themes.SPIDERS_JSON)
                      .replace("__FINDINGS_JS__", findings_view.JS.replace("__FDOCS__", json.dumps({a: pack_stage_item(it) for a, it in fdocs.items()}, separators=(",", ":")).replace("</", "<\\/"))
                               + tape_view.JS + headlines_view.JS + compare_view.JS
                               + ("" if public else controls.JS + workspace_view.PAPER_JS) + workspace_view.JS),
        "SETTINGS_JS": dashboard_settings.JS,
        "SITE_DATA": "__SITE_DATA__",   # filled last, below, so nothing inside the data is mistaken for a placeholder
    })
    try:   # the new site's own pages: one JSON object (dashboard/site_data.py)
        extra = {"sources": source_rows(public), "checks": [] if public else check_rows(findings_log.read_log(sc.FINDINGS_LOG_FILE))}
        if not public:
            prices = sc.load_cache(sc.PRICES_FILE)
            study_file = sc.DATA / "event_study.json"
            extra.update({"prices": prices, "price_coverage": sc.price_source.coverage(prices, tickers),
                          "study": json.loads(study_file.read_text()) if study_file.exists() else None,
                          "paper_folder": sc.DATA / "paper",
                          "pred_log": sc.predictions.read_log(sc.PREDICTIONS_LOG_FILE)})   # paper predictions: private only
            try:   # the simulated Bot Arena (paper/arena.py): private only. A problem here leaves the Arena out, nothing else
                from paper import arena
                extra["arena"] = arena.payload()
            except Exception as ex:
                print(f"Couldn't read the Bot Arena's saved runs: {ex}")
        # electricity demand (EIA, public domain) and Wikipedia views (CC0): on both copies; not used by any finding rule
        outside = {**sc.outside_data(public), "grid": sc.load_cache(sc.GRID_FILE), "pageviews": sc.load_cache(sc.PAGEVIEWS_FILE),
                   "treasury": sc.load_cache(sc.TREASURY_FILE), "cot": sc.load_cache(sc.COT_FILE),
                   "fx": sc.load_cache(sc.FX_FILE), "ecb": sc.load_cache(sc.ECB_FILE),
                   "fiscal": sc.load_cache(sc.FISCAL_FILE), "bls": sc.load_cache(sc.BLS_FILE),
                   "contracts": sc.load_cache(sc.USASPENDING_FILE), "fda": sc.load_cache(sc.OPENFDA_FILE)}
        site_json = site_data.to_script(site_data.build(found, fstats, filings, companies, sector_of, list(SECTORS), outside, public, extra))
    except Exception as ex:   # the old sections still show; the new pages say what's missing
        print(f"Couldn't build the site's data: {ex}")
        site_json = site_data.to_script({"public": public, "cos": [], "findings": [], "stories": {}, "sources": [], "checks": [],
                                         "sectors": list(SECTORS), "kinds": {}, "error": str(ex)})
    # last, so nothing inside the library or the data is mistaken for a placeholder: the chart library (uPlot, MIT,
    # dashboard/vendor/) and the site's data
    page = page.replace("__VENDOR__", workspace_view.vendor(), 1)
    page = page.replace("__SITE_DATA__", site_json, 1)
    if public:
        page = page.replace("Data from SEC EDGAR, FINRA and GDELT.", 'Data from <a href="https://www.sec.gov/search-filings/edgar-application-programming-interfaces">SEC EDGAR</a> and '
                            'news counts from <a href="https://www.gdeltproject.org/">The GDELT Project</a>.')
        # a last check: FINRA's data must never go online. Filings can name FINRA (it regulates brokers), so this
        # looks for the crawler's own FINRA parts: links to FINRA's files and the short volume/interest labels
        leaks = [m for m in PUBLIC_NEVER if m in page]
        if leaks:
            raise SystemExit(f"Stopped: the public page still has FINRA data ({', '.join(leaks)}), so it wasn't saved.")
        sc.PUBLIC_PAGE.parent.mkdir(exist_ok=True)
        sc.PUBLIC_PAGE.write_text(page, encoding="utf-8")
        return
    sc.DASHBOARD.write_text(page, encoding="utf-8")
