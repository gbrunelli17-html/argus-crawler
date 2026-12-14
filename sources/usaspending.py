"""
sources/usaspending.py: USAspending.gov API v2 (no key, US government public domain).

Fetches annual US federal contract obligations (award type codes A, B, C, D) by federal fiscal year
(Oct-Sep) using hand-verified parent UEIs (never fuzzy name searches, per docs/usaspending-check.md).
Note: federal contract obligations are NOT company revenue (timing, multi-year awards, de-obligations).
"""
from datetime import date

import requests

HEADERS = {"User-Agent": f"argus/1.0 (personal research tool) python-requests/{requests.__version__}"}
URL = "https://api.usaspending.gov/api/v2/search/spending_over_time/"

# Hand-verified parent UEIs (see docs/usaspending-check.md)
VERIFIED_UEIS = {
    "LMT": ("Lockheed Martin", "ZFN2JJXBLZT3"),
    "BA": ("Boeing", "NU2UC8MX6NK1"),
    "PLTR": ("Palantir", "FSY4LVSBGWB7"),
}


def parse_fiscal_years(payload):
    """-> [[fiscal_year_str, obligations_billions], ...] oldest first."""
    out = {}
    for row in (payload or {}).get("results") or []:
        fy = str((row.get("time_period") or {}).get("fiscal_year") or "")
        amt = row.get("aggregated_amount")
        try:
            if fy and amt is not None:
                out[fy] = round(float(amt) / 1e9, 3)
        except (TypeError, ValueError):
            continue
    return [[fy, out[fy]] for fy in sorted(out)]


def refresh(store, tickers=None, post=requests.post, today=None, say=print):
    """Fetch federal contract obligations by fiscal year for verified watched UEIs (at most once per day)."""
    d = today or date.today()
    today_s = d.isoformat()
    if store.get("fetched") == today_s and store.get("by_ticker"):
        return 0
    wanted = {t: info for t, info in VERIFIED_UEIS.items() if tickers is None or t in tickers}
    by_ticker = dict(store.get("by_ticker") or {})
    updated = 0
    for ticker, (label, uei) in wanted.items():
        body = {
            "group": "fiscal_year",
            "filters": {
                "recipient_search_text": [uei],
                "award_type_codes": ["A", "B", "C", "D"],
                "time_period": [{"start_date": f"{d.year - 4}-10-01", "end_date": today_s}],
            },
        }
        try:
            r = post(URL, json=body, headers=HEADERS, timeout=25)
            if r.status_code == 200:
                rows = parse_fiscal_years(r.json())
                if rows:
                    by_ticker[ticker] = {"name": label, "uei": uei, "years": rows}
                    updated += 1
        except Exception as e:
            say(f"[ARGUS] USAspending {ticker} skipped ({str(e)[:60]})")
    if updated:
        store["by_ticker"] = by_ticker
        store["fetched"] = today_s
        store["source"] = "USAspending.gov API v2 (public domain; federal contract obligations != revenue)"
        say(f"[ARGUS] USAspending: {updated} companies updated.")
    return updated
