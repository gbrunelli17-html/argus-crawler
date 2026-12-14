"""
sources/openfda.py: OpenFDA Drug Enforcement (recalls) API (no key required, public domain).

Fetches recent FDA drug recall/enforcement reports from api.fda.gov/drug/enforcement.json.
Public domain US government data; safe for both private and public copies.
"""
from datetime import date

import requests

HEADERS = {"User-Agent": f"argus/1.0 (personal research tool) python-requests/{requests.__version__}"}
URL = "https://api.fda.gov/drug/enforcement.json"


def parse_recalls(payload):
    """-> [{"date", "firm", "cls", "status", "reason", "product"}, ...] newest first."""
    out = []
    for r in (payload or {}).get("results") or []:
        raw_d = str(r.get("report_date") or "")
        day = f"{raw_d[:4]}-{raw_d[4:6]}-{raw_d[6:8]}" if len(raw_d) == 8 else raw_d
        out.append({
            "date": day,
            "firm": str(r.get("recalling_firm") or "").strip()[:80],
            "cls": str(r.get("classification") or "").strip(),
            "status": str(r.get("status") or "").strip(),
            "reason": str(r.get("reason_for_recall") or "").strip()[:180],
            "product": str(r.get("product_description") or "").strip()[:120],
        })
    return out


def refresh(store, get=requests.get, today=None, say=print):
    """Fetch the 25 newest FDA drug enforcement actions (at most once per day)."""
    today_s = (today or date.today()).isoformat()
    if store.get("fetched") == today_s and store.get("recalls"):
        return 0
    try:
        r = get(URL, params={"limit": 25, "sort": "report_date:desc"}, headers=HEADERS, timeout=25)
        if r.status_code != 200:
            say(f"[ARGUS] OpenFDA skipped (HTTP {r.status_code})")
            return 0
        recalls = parse_recalls(r.json())
        if recalls:
            store["recalls"] = recalls
            store["fetched"] = today_s
            store["source"] = "US FDA openFDA Drug Enforcement API (public domain)"
            say(f"[ARGUS] OpenFDA: {len(recalls)} recent drug enforcement reports saved.")
        return len(recalls)
    except Exception as e:
        say(f"[ARGUS] OpenFDA skipped ({str(e)[:80]})")
        return 0
