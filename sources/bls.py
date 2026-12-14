"""
sources/bls.py: US Bureau of Labor Statistics Public Data API (keyless v1, optional BLS_API_KEY for v2).

Fetches official monthly macroeconomic series:
  - CUSR0000SA0: CPI-U All Items (Seasonally Adjusted)
  - LNS14000000: Unemployment Rate (%)
  - CES0000000001: Total Nonfarm Payrolls (thousands)
  - WPSFD4: Producer Price Index (Final Demand)

US government public domain data; safe for both private and public copies.
"""
import os
from datetime import date

import requests

HEADERS = {"User-Agent": f"argus/1.0 (personal research tool) python-requests/{requests.__version__}"}
V1_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
V2_URL = "https://api.bls.gov/publicAPI/v2/timeseries/data/"

SERIES = {
    "CUSR0000SA0": ("CPI-U", "index"),
    "LNS14000000": ("Unemployment", "%"),
    "CES0000000001": ("Nonfarm Payrolls", "k"),
    "WPSFD4": ("PPI Final Demand", "index"),
}


def parse_series(payload):
    """BLS JSON response -> {series_id: [[YYYY-MM, value], ...]} oldest first."""
    out = {}
    for s in ((payload or {}).get("Results") or {}).get("series") or []:
        sid = s.get("seriesID")
        pts = {}
        for row in s.get("data") or []:
            period = str(row.get("period") or "")
            if not period.startswith("M") or period == "M13":
                continue
            try:
                month = int(period[1:])
                # Only real months 1..12; anything else (M00, M14) is not a calendar month.
                if not 1 <= month <= 12:
                    continue
                ym = f"{int(row['year']):04d}-{month:02d}"
                pts[ym] = round(float(row["value"]), 3)
            except (KeyError, TypeError, ValueError):
                continue
        if sid and pts:
            out[sid] = [[k, pts[k]] for k in sorted(pts)]
    return out


def yoy_latest(points):
    """Latest value and 12-month YoY % change (if a matching month a year prior exists)."""
    if not points:
        return None
    by_ym = {ym: v for ym, v in points}
    last_ym, last_v = points[-1]
    y, m = int(last_ym[:4]), int(last_ym[5:7])
    prev = by_ym.get(f"{y - 1:04d}-{m:02d}")
    yoy = round((last_v / prev - 1) * 100, 2) if prev and prev > 0 else None
    return {"ym": last_ym, "value": last_v, "yoy": yoy}


def refresh(store, post=requests.post, today=None, say=print):
    """Fetch last 3 years of official BLS macro series (at most once per day). Returns series updated."""
    d = today or date.today()
    today_s = d.isoformat()
    if store.get("fetched") == today_s and store.get("series"):
        return 0
    key = (os.environ.get("BLS_API_KEY") or "").strip()
    url = V2_URL if key else V1_URL
    body = {"seriesid": list(SERIES), "startyear": str(d.year - 2), "endyear": str(d.year)}
    if key:
        body["registrationkey"] = key
    try:
        r = post(url, json=body, headers=HEADERS, timeout=25)
        if r.status_code != 200:
            say(f"[ARGUS] BLS skipped (HTTP {r.status_code})")
            return 0
        parsed = parse_series(r.json())
        if not parsed:
            return 0
        store["series"] = parsed
        store["meta"] = {sid: {"name": name, "unit": unit, "latest": yoy_latest(parsed.get(sid))}
                         for sid, (name, unit) in SERIES.items() if parsed.get(sid)}
        store["fetched"] = today_s
        store["source"] = "US Bureau of Labor Statistics Public Data API (public domain)"
        say(f"[ARGUS] BLS Macro: {len(parsed)} series updated.")
        return len(parsed)
    except Exception as e:
        say(f"[ARGUS] BLS skipped ({str(e)[:80]})")
        return 0
