"""
sources/grid.py: how much electricity the lower 48 states use, from EIA's Hourly Electric Grid Monitor (Form EIA-930),
through EIA's API v2. Uses the same free key as sources/eia.py (EIA_API_KEY in .env).

Checked against EIA's API itself (2026-12-13), not only its docs:
  - /v2/electricity/rto/daily-region-data: "Daily demand, day-ahead demand forecast, net generation, and interchange
    by balancing authority". Facets respondent, type, timezone; frequency "daily"; units megawatthours; from 2019-01-01.
  - /v2/electricity/rto/region-data: the same, each hour (frequency "hourly", periods like 2026-12-14T00, in UTC).
  - respondent "US48" is "United States Lower 48"; type "D" is Demand, "DF" the Day-ahead demand forecast.
  - a day is counted in a time zone: we ask for "Eastern", the zone the market keeps.
  - values come back as strings; at most 5,000 rows a request (the whole daily history is about 2,900 rows).
  - the key goes in the URL, so every error text is scrubbed of it (eia.scrub).
  - terms: EIA data is public domain; credit "U.S. Energy Information Administration". So this can go on the
    public copy too, unlike FRED.
EIA revises recent hours as balancing authorities send corrections, so each fetch replaces the saved numbers with
EIA's latest: these are EIA's figures, not ours.
"""

import os
import statistics
from datetime import date, timedelta

import requests

from sources.eia import scrub

BASE = "https://api.eia.gov/v2/electricity/rto/{}/data/"
HOURS_KEPT = 72                 # the newest hours kept (three days)
NORMAL_YEARS = 5                # "normal" looks back this many years...
NORMAL_WEEKS = 3                # ...at the same weekday, up to this many weeks either side of the date
NORMAL_MIN = 8                  # fewer comparable days than this: no "normal" is given


def _ask(get, key, route, extra):
    params = {"api_key": key, "data[0]": "value", "facets[respondent][]": "US48",
              "sort[0][column]": "period", "sort[0][direction]": "desc", **extra}
    r = get(BASE.format(route), params=params, timeout=60)
    r.raise_for_status()
    return (r.json().get("response") or {}).get("data") or []


def parse(rows):
    """EIA rows -> {period: {type: MWh}}. A row without a usable number is left out, never guessed."""
    out = {}
    for row in rows:
        try:
            out.setdefault(str(row["period"]), {})[str(row["type"])] = float(row["value"])
        except (KeyError, TypeError, ValueError):
            continue
    return out


def refresh(store, key=None, get=None, say=print):
    """Daily demand since 2019 and the newest hours of demand and EIA's own forecast, into store. Two requests."""
    key = key if key is not None else os.environ.get("EIA_API_KEY", "").strip()
    if not key:
        store["status"] = {"status": "key missing", "detail": "Add EIA_API_KEY to .env (free from eia.gov/opendata)"}
        return 0
    get = get or requests.get
    try:
        daily = parse(_ask(get, key, "daily-region-data", {"frequency": "daily", "facets[type][]": "D",
                                                          "facets[timezone][]": "Eastern", "length": 5000}))
        hourly = parse(_ask(get, key, "region-data", {"frequency": "hourly", "facets[type][]": ["D", "DF"], "length": HOURS_KEPT * 2}))
    except Exception as e:   # the saved numbers stay; the status says what went wrong (without the key)
        store["status"] = {"status": "failed", "detail": scrub(e, key)[:160]}
        say(f"  EIA grid monitor: {store['status']['detail']}")
        return 0
    if daily:
        store["daily"] = {d: v["D"] for d, v in sorted(daily.items()) if "D" in v}
    if hourly:
        store["hourly"] = {h: hourly[h] for h in sorted(hourly)[-HOURS_KEPT:]}
    store["fetched"] = date.today().isoformat()
    n = len(store.get("daily") or {})
    store["status"] = {"status": "ok" if n else "failed",
                       "detail": f"{n} days, newest {max(store['daily'])}" if n else "EIA answered with no rows"}
    return n


def normal(daily, day, years=NORMAL_YEARS, weeks=NORMAL_WEEKS):
    """How a day's demand compares with the same weekday at the same time of year in earlier years.
    daily: {"YYYY-MM-DD": MWh}. Weekdays matter (offices and factories close at weekends) and so does the season,
    so the comparison days are: the same weekday, up to `weeks` weeks either side of the date, in each of the
    `years` years before. The normal is their median. None when the day isn't saved or too few days compare."""
    if day not in daily:
        return None
    d = date.fromisoformat(day)
    same = []
    for back in range(1, years + 1):
        # the same weekday nearest to this date `back` years ago (52 weeks = 364 days, so the weekday matches)
        centre = d - timedelta(weeks=52 * back)
        for w in range(-weeks, weeks + 1):
            v = daily.get((centre + timedelta(weeks=w)).isoformat())
            if v is not None:
                same.append(v)
    if len(same) < NORMAL_MIN:
        return None
    mid = statistics.median(same)
    return {"day": day, "mwh": daily[day], "normal": mid, "ratio": daily[day] / mid, "n": len(same)}


def latest_hour(hourly):
    """The newest hour with a demand number, with EIA's day-ahead forecast for it when there is one."""
    for h in sorted(hourly or {}, reverse=True):
        v = hourly[h]
        if "D" in v:
            return {"hour": h, "mwh": v["D"], "forecast": v.get("DF")}
    return None
