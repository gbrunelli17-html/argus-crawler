"""
sources/ecb_rates.py: the ECB's three key interest rates (deposit facility, main refinancing operations, marginal
lending facility), every change since 1999. No key.

Checked 2026-12-13 with a real answer from the ECB Data Portal web service (the same one sources/fx.py uses, docs at
data.ecb.europa.eu/help/api/data): dataflow FM, keys B.U2.EUR.4F.KR.<DFR|MRR_FR|MLFR>.LEV. The series hold one
observation per change (the date it took effect), in percent. Terms as for fx.py: free reuse, the ECB cited.
The whole history is a few hundred rows, so each check asks for all of it again (any correction comes with it).
"""

import csv
import io
from datetime import date

import requests

URL = "https://data-api.ecb.europa.eu/service/data/FM/B.U2.EUR.4F.KR.DFR+MRR_FR+MLFR.LEV"
NAMES = {"DFR": "Deposit facility rate", "MRR_FR": "Main refinancing operations rate", "MLFR": "Marginal lending facility rate"}


def parse(text):
    """CSV -> {"DFR": [["1999-01-01", 2.0], ...], ...}, oldest first. Unreadable rows are skipped."""
    out = {}
    for r in csv.DictReader(io.StringIO(text)):
        key = (r.get("KEY") or "").split(".")
        try:
            v = float(r["OBS_VALUE"])
        except (KeyError, TypeError, ValueError):
            continue
        day = (r.get("TIME_PERIOD") or "")[:10]
        if len(key) > 6 and key[6] in NAMES and len(day) == 10:
            out.setdefault(key[6], []).append([day, v])
    return {k: sorted(v) for k, v in out.items()}


def refresh(store, get=None, today=None, say=print):
    """Replaces the saved changes with the ECB's full list; keeps the old one if the ECB doesn't answer."""
    get = get or requests.get
    try:
        r = get(URL, params={"format": "csvdata", "detail": "dataonly"},
                headers={"User-Agent": f"sec-crawler/1.0 (personal research tool) python-requests/{requests.__version__}"}, timeout=60)
        r.raise_for_status()
        got = parse(r.text)
        if not got:
            raise ValueError("no rates in the answer")
    except Exception as e:
        store["status"] = {"status": "partly" if store.get("rates") else "failed", "detail": f"couldn't reach the ECB: {str(e)[:120]}"}
        say(f"  ECB key rates: {str(e)[:120]}")
        return store
    store["rates"] = got
    store["fetched"] = (today or date.today()).isoformat()
    dfr = got.get("DFR") or [["?", None]]
    store["status"] = {"status": "ok", "detail": f"{sum(len(v) for v in got.values())} changes; deposit facility rate {dfr[-1][1]}% since {dfr[-1][0]}"}
    return store


def latest(changes, today=None):
    """The rate in force on today (the last change on or before it), the one before it, and the change's date.
    A change announced for a later date isn't in force yet, so it's left for 'next'."""
    t = (today or date.today()).isoformat()
    past = [c for c in changes if c[0] <= t]
    if not past:
        return None
    return {"rate": past[-1][1], "since": past[-1][0], "before": past[-2][1] if len(past) > 1 else None,
            "next": next(([d, v] for d, v in changes if d > t), None)}
