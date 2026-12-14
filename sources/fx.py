"""
sources/fx.py: the ECB's euro foreign exchange reference rates: how many US dollars, yen, pounds... one euro bought
each working day. No key.

Checked 2026-12-13 against the ECB's own pages and a real answer:
  - ECB Data Portal web service (data.ecb.europa.eu/help/api/data): entry point data-api.ecb.europa.eu/service/data/,
    parameters startPeriod, endPeriod, updatedAfter, lastNObservations, detail; format=csvdata gives CSV.
    The reference rates are dataflow EXR, key D.<currency>.EUR.SP00.A (daily, spot, average); an empty currency
    ("D..EUR.SP00.A") asks for all of them at once (29 in Dec 2026). Columns used: CURRENCY, TIME_PERIOD, OBS_VALUE.
  - "usually updated at around 16:00 CET every working day, except on TARGET closing days", "based on the daily
    concertation procedure between central banks across Europe"; "published for information purposes only" and
    "Using the rates for transaction purposes is strongly discouraged." The page says so too.
Terms (ECB disclaimer page): free reuse, the ECB "must be cited as the source", and any change "must be stated
explicitly", so rates against the dollar (worked out here from two euro rates) are labelled as calculated.
"""

import csv
import io
from datetime import date

import requests

URL = "https://data-api.ecb.europa.eu/service/data/EXR/D..EUR.SP00.A"
FIRST_DAY = "2016-01-01"     # ten years back, like the Treasury curve


def parse(text):
    """CSV -> {"YYYY-MM-DD": {"USD": 1.082, ...}}. Rows without a number are skipped (never filled in)."""
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        try:
            v = float(r["OBS_VALUE"])
        except (KeyError, TypeError, ValueError):
            continue
        day, cur = (r.get("TIME_PERIOD") or "")[:10], r.get("CURRENCY") or ""
        if len(day) == 10 and len(cur) == 3:
            out.setdefault(day, {})[cur] = v
    return out


def refresh(store, get=None, today=None, say=print):
    """First run: every working day since FIRST_DAY. After that: from the newest saved day (that day again, in
    case the ECB added a currency to it late). What's saved stays if the ECB doesn't answer. Returns new days."""
    get = get or requests.get
    days = store.setdefault("days", {})
    start = max(days) if days else FIRST_DAY
    try:
        r = get(URL, params={"format": "csvdata", "detail": "dataonly", "startPeriod": start},
                headers={"User-Agent": f"sec-crawler/1.0 (personal research tool) python-requests/{requests.__version__}"}, timeout=90)
        r.raise_for_status()
        got = parse(r.text)
    except Exception as e:
        store["status"] = {"status": "failed" if not days else "partly", "detail": f"couldn't reach the ECB: {str(e)[:120]}"}
        say(f"  ECB: {str(e)[:120]}")
        return 0
    new = len(set(got) - set(days))
    for d, rates in got.items():
        days.setdefault(d, {}).update(rates)
    store["fetched"] = (today or date.today()).isoformat()
    store["status"] = {"status": "ok" if days else "failed",
                       "detail": f"{len(days)} working days, {len(days[max(days)])} currencies, newest {max(days)}" if days else "nothing saved"}
    return new


def per_dollar(rates, cur):
    """Units of cur for one US dollar, worked out from the two euro rates (cur per euro / dollars per euro).
    The dollar itself comes back as euros per dollar. None if either rate is missing that day."""
    usd = rates.get("USD")
    if not usd:
        return None
    if cur == "USD":
        return 1 / usd
    v = rates.get(cur)
    return v / usd if v else None


def change(days, cur, back_days, fn=per_dollar):
    """The rate on the newest day against the newest day at least back_days calendar days earlier, as a fraction
    (+0.02 = 2% more units of cur per dollar). None when either day is missing."""
    ds = sorted(d for d in days if fn(days[d], cur) is not None)
    if len(ds) < 2:
        return None
    newest = ds[-1]
    target = date.fromordinal(date.fromisoformat(newest).toordinal() - back_days).isoformat()
    earlier = [d for d in ds if d <= target]
    if not earlier:
        return None
    a, b = fn(days[earlier[-1]], cur), fn(days[newest], cur)
    return b / a - 1
