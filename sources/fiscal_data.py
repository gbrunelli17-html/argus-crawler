"""
sources/fiscal_data.py: US Treasury Fiscal Data API (no key, public domain).

Fetches two official daily US Treasury series from api.fiscaldata.treasury.gov:
  1. Treasury General Account (TGA) operating cash balance (in $ millions)
  2. Total US public debt outstanding ("Debt to the Penny", in $ dollars)

Both are US government public domain data and safe for private and public copies.
"""
from datetime import date

import requests

HEADERS = {"User-Agent": f"argus/1.0 (personal research tool) python-requests/{requests.__version__}"}
DEBT_URL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/debt_to_penny"
TGA_URL = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/dts/operating_cash_balance"


def parse_debt(rows):
    """-> [[YYYY-MM-DD, total_debt_trillions, public_debt_trillions], ...] oldest first."""
    out = {}
    for r in rows or []:
        d = str(r.get("record_date") or "")[:10]
        try:
            tot = float(r["tot_pub_debt_out_amt"]) / 1e12
            pub = float(r.get("debt_held_public_amt") or 0) / 1e12
            if d:
                out[d] = [d, round(tot, 4), round(pub, 4)]
        except (KeyError, TypeError, ValueError):
            continue
    return [out[k] for k in sorted(out)]


def parse_tga(rows):
    """-> [[YYYY-MM-DD, tga_opening_billions], ...] oldest first."""
    out = {}
    for r in rows or []:
        acct = str(r.get("account_type") or "")
        if "Treasury General Account (TGA) Opening Balance" not in acct and "Federal Reserve Account" not in acct:
            continue
        d = str(r.get("record_date") or "")[:10]
        val = r.get("open_today_bal")
        try:
            if d and val not in (None, "null", ""):
                out[d] = [d, round(float(val) / 1000.0, 2)]   # DTS reports in $ millions -> $ billions
        except (TypeError, ValueError):
            continue
    return [out[k] for k in sorted(out)]


def refresh(store, get=requests.get, today=None, say=print):
    """Fetch recent Treasury Debt & TGA balances (at most once per day). Returns rows added."""
    today_s = (today or date.today()).isoformat()
    if store.get("fetched") == today_s and store.get("debt") and store.get("tga"):
        return 0
    added = 0
    try:
        r_debt = get(DEBT_URL, params={"sort": "-record_date", "page[size]": 260}, headers=HEADERS, timeout=25)
        if r_debt.status_code == 200:
            debt = parse_debt(r_debt.json().get("data"))
            if debt:
                added += max(0, len(debt) - len(store.get("debt") or []))
                store["debt"] = debt
        r_tga = get(TGA_URL, params={"sort": "-record_date", "page[size]": 600}, headers=HEADERS, timeout=25)
        if r_tga.status_code == 200:
            tga = parse_tga(r_tga.json().get("data"))
            if tga:
                added += max(0, len(tga) - len(store.get("tga") or []))
                store["tga"] = tga
        store["fetched"] = today_s
        store["source"] = "US Treasury Fiscal Data API (public domain)"
        say(f"[ARGUS] Treasury Fiscal Data: {len(store.get('debt') or [])} debt days, {len(store.get('tga') or [])} TGA days.")
    except Exception as e:
        say(f"[ARGUS] Treasury Fiscal Data skipped ({str(e)[:80]})")
    return added
