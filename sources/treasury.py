"""
sources/treasury.py: the U.S. Treasury's Daily Par Yield Curve Rates: what the government pays to borrow for 1 month,
3 months, 2 years, 10 years, 30 years and the points between, each trading day. No key needed.

Checked 2026-12-13 against Treasury's own pages and a real answer:
  - the documented interface is the XML feed (home.treasury.gov/treasury-daily-interest-rate-xml-feed):
    .../interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value=<year>; GET, XML, "The first
    300 rows or page zero (page=0) will return by default", so a year (about 250 trading days) is one page; more
    pages are asked for if a page comes back full. (Its CSV download isn't documented as an interface, so it's not used.)
  - each <entry> has <d:NEW_DATE> and <d:BC_1MONTH>, <d:BC_1_5MONTH> ... <d:BC_30YEAR>, in percent. Treasury adds
    maturities over time (4 months in 2022, 1.5 months in 2025) and leaves empty values out, so every element is
    optional here: a maturity missing on a day is simply not saved for that day.
  - "based on the closing market bid prices on the most recently auctioned Treasury securities", quotes taken "at or
    near 3:30 PM each trading day"; published "by 6:00 PM Eastern Time each trading day, but may be delayed".
  - the curve is estimated by a monotone convex method since 2021-12-06; earlier rates "remain official".
Terms: the site names no licence; works of the U.S. federal government aren't subject to copyright (17 U.S.C. 105),
so these can be saved and shown on both copies. Credit: "U.S. Department of the Treasury".
"""

import xml.etree.ElementTree as ET
from datetime import date

import requests

URL = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
FIRST_YEAR = 2016          # ten years back: enough for the spread history and past inversions
PAGE_ROWS = 300            # Treasury's page size
NS = {"a": "http://www.w3.org/2005/Atom", "m": "http://schemas.microsoft.com/ado/2007/08/dataservices/metadata",
      "d": "http://schemas.microsoft.com/ado/2007/08/dataservices"}
# (XML element, label, years) in maturity order
MATURITIES = [("BC_1MONTH", "1 mo", 1 / 12), ("BC_1_5MONTH", "1.5 mo", 1.5 / 12), ("BC_2MONTH", "2 mo", 2 / 12),
              ("BC_3MONTH", "3 mo", 3 / 12), ("BC_4MONTH", "4 mo", 4 / 12), ("BC_6MONTH", "6 mo", 6 / 12),
              ("BC_1YEAR", "1 yr", 1), ("BC_2YEAR", "2 yr", 2), ("BC_3YEAR", "3 yr", 3), ("BC_5YEAR", "5 yr", 5),
              ("BC_7YEAR", "7 yr", 7), ("BC_10YEAR", "10 yr", 10), ("BC_20YEAR", "20 yr", 20), ("BC_30YEAR", "30 yr", 30)]


def parse(xml_text):
    """One feed page -> {"YYYY-MM-DD": {"BC_10YEAR": 4.88, ...}}. Entries without a date are skipped."""
    out = {}
    root = ET.fromstring(xml_text)
    for entry in root.findall("a:entry", NS):
        props = entry.find("a:content/m:properties", NS)
        if props is None:
            continue
        day = (props.findtext("d:NEW_DATE", default="", namespaces=NS) or "")[:10]
        if len(day) != 10:
            continue
        rates = {}
        for key, _, _ in MATURITIES:
            v = props.findtext(f"d:{key}", default=None, namespaces=NS)
            try:
                rates[key] = float(v)
            except (TypeError, ValueError):
                continue   # missing or empty: not saved, never filled in
        if rates:
            out[day] = rates
    return out


def fetch_year(year, get):
    """Every trading day of one year, page by page until a page isn't full."""
    days, page = {}, 0
    while True:
        r = get(URL, params={"data": "daily_treasury_yield_curve", "field_tdr_date_value": str(year), "page": str(page)},
                headers={"User-Agent": f"sec-crawler/1.0 (personal research tool) python-requests/{requests.__version__}"}, timeout=60)
        r.raise_for_status()
        got = parse(r.text)
        days.update(got)
        if len(got) < PAGE_ROWS or page > 3:
            return days
        page += 1


def refresh(store, get=None, today=None, say=print):
    """First run: every year from FIRST_YEAR. After that: this year (and last year in early January, for its last
    days). A year that fails is tried again next check; what's saved stays. Returns the number of days saved."""
    get = get or requests.get
    today = today or date.today()
    days = store.setdefault("days", {})
    done = set(store.get("years_done") or [])
    years = [y for y in range(FIRST_YEAR, today.year) if y not in done] + [today.year]
    if today.month == 1 and today.year - 1 >= FIRST_YEAR:
        years.append(today.year - 1)
    failed = []
    for y in sorted(set(years)):
        try:
            got = fetch_year(y, get)
            days.update(got)
            if y < today.year and got:
                done.add(y)   # a finished year doesn't change: not asked again
        except Exception as e:
            failed.append(y)
            say(f"  Treasury {y}: {str(e)[:120]}")
    store["years_done"] = sorted(done)
    store["fetched"] = today.isoformat()
    store["status"] = {"status": "ok" if days and not failed else "partly" if days else "failed",
                       "detail": (f"{len(days)} days, newest {max(days)}" if days else "nothing saved")
                                 + (f"; couldn't get {', '.join(map(str, failed))}" if failed else "")}
    return len(days)


def spread(days, long="BC_10YEAR", short="BC_3MONTH"):
    """[[day, long minus short, in percentage points]] for days with both. Below zero: the curve is inverted there."""
    return [[d, round(days[d][long] - days[d][short], 2)] for d in sorted(days) if long in days[d] and short in days[d]]


def inverted_runs(points):
    """Stretches of a spread series below zero: [[first day, last day, trading days, deepest]]."""
    runs, cur = [], None
    for d, v in points:
        if v < 0:
            cur = [d, d, 1, v] if cur is None else [cur[0], d, cur[2] + 1, min(cur[3], v)]
        elif cur:
            runs.append(cur)
            cur = None
    if cur:
        runs.append(cur)
    return runs
