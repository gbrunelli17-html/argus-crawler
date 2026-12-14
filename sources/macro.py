"""
sources/macro.py: a few economy numbers from FRED (Federal Reserve Bank of St. Louis), shown as context.

API: https://api.stlouisfed.org/fred/series/observations?series_id=...&api_key=...&file_type=json
(file_type=json is needed; the default is XML). Each observation is {"date": "YYYY-MM-DD", "value": "4.33"},
the value a string, "." when missing.

Needs a free key (fredaccount.stlouisfed.org) in .env as FRED_API_KEY. Without one this does nothing
and the dashboard says so. These numbers are never used to explain a company's findings: no "because".

NEVER SAVED: the owner's rule is that FRED values are fetched when the dashboard is viewed and kept in memory
only. Nothing here writes a file, and nothing that calls fetch() may write its result to one (no JSON cache,
nothing in findings.json, dashboard.html or the notes). See docs/plan-next-stages.md, stage H.
"""

import os
from datetime import date, datetime, timedelta

import requests

URL = "https://api.stlouisfed.org/fred/series/observations"
NOTICE = "This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis."
TERMS = "https://fred.stlouisfed.org/docs/api/terms_of_use.html"
# (series id, name, unit, sectors it's shown next to)
SERIES = [
    ("DFF", "Fed funds rate", "%", ["Banks", "Finance"]),
    ("DGS10", "10-year Treasury yield", "%", ["Banks", "Finance"]),
    ("CPIAUCSL", "Consumer prices (CPI)", "index", ["Consumer"]),
    ("UNRATE", "Unemployment rate", "%", ["Consumer"]),
    ("DCOILWTICO", "Oil (WTI)", "$/barrel", ["Energy"]),
]


def observations(payload):
    """[(date, float)] from a FRED response, skipping missing values (".")."""
    out = []
    for o in payload.get("observations", []):
        try:
            out.append((o["date"], float(o["value"])))
        except (KeyError, ValueError):
            continue
    return out


def summary(points):
    """Latest value and its change vs a year earlier.
    Monthly series (CPI, unemployment): only the same month a year before counts. If FRED has no value for
    that month (October 2025 is missing from CPI), there's no year-ago value rather than a different month.
    Daily series: the observation closest to 365 days before, within 330-400 days."""
    if not points:
        return None
    d, v = points[-1]
    gap = lambda p: (date.fromisoformat(d) - date.fromisoformat(p[0])).days
    monthly = len(points) > 1 and gap(points[-2]) >= 28
    if monthly:
        then = next((p for p in points if p[0] == f"{int(d[:4]) - 1}{d[4:]}"), None)
    else:
        near = [p for p in points if 330 <= gap(p) <= 400]
        then = min(near, key=lambda p: abs(gap(p) - 365)) if near else None
    return {"date": d, "value": v, "year_ago": then[1] if then else None, "year_ago_date": then[0] if then else None}


def fetch(say=print):
    """Fetch every series fresh and return {"status", "fetched", "series"}, in memory only. Never raises.
    status: "no key" (nothing asked), "ok" (at least one series came back) or "failed"."""
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        return {"status": "no key", "series": {}}
    out = {"series": {}}
    got = 0
    # 15 months back: enough that a monthly series still has the same month a year before its latest one
    # (CPI comes out about 6 weeks after the month ends)
    start = (date.today() - timedelta(days=460)).isoformat()
    for sid, name, unit, sectors in SERIES:
        try:
            # FRED's terms: series owned by someone else may be copyrighted ("Copyright" in the notes) and need
            # the owner's permission beyond personal use. Checked each time; none of these five were on 2026-12-07.
            info = requests.get("https://api.stlouisfed.org/fred/series",
                                params={"series_id": sid, "api_key": key, "file_type": "json"}, timeout=30)
            info.raise_for_status()
            notes = ((info.json().get("seriess") or [{}])[0].get("notes") or "")
            if "copyright" in notes.lower():
                say(f"  FRED {sid} skipped: its notes say it's copyrighted")
                continue
            r = requests.get(URL, params={"series_id": sid, "api_key": key, "file_type": "json",
                                          "observation_start": start}, timeout=30)
            r.raise_for_status()
            pts = observations(r.json())
            out["series"][sid] = {"name": name, "unit": unit, "sectors": sectors,
                                  "points": pts[-400:], "summary": summary(pts)}
            got += 1
        except Exception as e:   # the key never goes in the printed message
            say(f"  FRED {sid} not fetched: {type(e).__name__}")
    out["status"] = "ok" if got else "failed"
    out["fetched"] = datetime.now().isoformat(timespec="seconds")
    return out


# ---------------------------------------------------------------------------------------------------------------
# Recession watch (private page, fetched live by server.py, never saved). Four measures people watch; the page says
# what each one is and where it stands against its own past, never what it predicts. Checked on FRED 2026-12-12:
# none of the four has "Copyright" in its notes (the API terms' test); T10Y3M is tagged "Citation Required", so
# the page names the source of each one.
# (series id, name, unit, native frequency, what it is, source)
RECESSION = [
    ("T10Y3M", "Yield curve (10-year minus 3-month)", "points", "daily",
     "The 10-year Treasury yield minus the 3-month one. Below zero, short-term borrowing pays more than long-term: an 'inverted' curve.",
     "Federal Reserve Bank of St. Louis, from U.S. Treasury data"),
    ("SAHMREALTIME", "Sahm rule indicator", "points", "monthly",
     "How far the 3-month average unemployment rate has risen above its low of the past 12 months. Claudia Sahm's rule marks 0.50 or more.",
     "Claudia Sahm"),
    ("ICSA", "Initial jobless claims", "claims", "weekly",
     "New claims for unemployment insurance each week, seasonally adjusted.",
     "U.S. Employment and Training Administration"),
    ("UNRATE", "Unemployment rate", "%", "monthly",
     "The share of the labour force without a job and looking for one, seasonally adjusted.",
     "U.S. Bureau of Labor Statistics"),
]
HISTORY_FROM = "1990-01-01"   # long enough to place today against several cycles; monthly points keep it small


def standing(history, latest):
    """Where `latest` sits among a series' own monthly history: {"rank": share of months at or below it (0-1),
    "low", "high", "median", "months", "since"}. None if there's no history."""
    vals = sorted(v for _, v in history)
    if not vals or latest is None:
        return None
    n = len(vals)
    mid = vals[n // 2] if n % 2 else (vals[n // 2 - 1] + vals[n // 2]) / 2
    return {"rank": round(sum(1 for v in vals if v <= latest) / n, 3), "low": vals[0], "high": vals[-1],
            "median": round(mid, 3), "months": n, "since": history[0][0]}


def _get(path, key, **params):
    r = requests.get(f"https://api.stlouisfed.org/fred/{path}", params={"api_key": key, "file_type": "json", **params}, timeout=30)
    r.raise_for_status()
    return r.json()


def fetch_recession(say=print):
    """{"status", "fetched", "series": {id: {name, unit, what, source, latest: [date, value], history: [[month, value]],
    standing}}}, in memory only. Never raises; the key is never in a message."""
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        return {"status": "no key", "series": {}}
    out, got = {"series": {}}, 0
    for sid, name, unit, freq, what, source in RECESSION:
        try:
            notes = ((_get("series", key, series_id=sid).get("seriess") or [{}])[0].get("notes") or "")
            if "copyright" in notes.lower():
                say(f"  FRED {sid} skipped: its notes say it's copyrighted")
                continue
            # monthly averages for the long view (daily and weekly series are averaged by FRED: frequency=m, avg)
            hist = observations(_get("series/observations", key, series_id=sid, observation_start=HISTORY_FROM,
                                     **({"frequency": "m", "aggregation_method": "avg"} if freq != "monthly" else {})))
            # the newest value at its own frequency (a day, a week or a month)
            last = observations(_get("series/observations", key, series_id=sid, sort_order="desc", limit=1))
            latest = list(last[0]) if last else None
            # like with like: the newest MONTH (for a daily or weekly series, that month's average so far) is placed
            # among the other months, never a single day or week among monthly averages
            month = list(hist[-1]) if hist else None
            out["series"][sid] = {"name": name, "unit": unit, "freq": freq, "what": what, "source": source, "latest": latest,
                                  "month": [month[0][:7], round(month[1], 3)] if month else None,
                                  "history": [[d[:7], round(v, 3)] for d, v in hist],
                                  "standing": standing(hist, month[1] if month else None)}
            got += 1
        except Exception as e:
            say(f"  FRED {sid} not fetched: {type(e).__name__}")
    out["status"] = "ok" if got else "failed"
    out["fetched"] = datetime.now().isoformat(timespec="seconds")
    return out


# ---------------------------------------------------------------------------------------------------------------
# The fed funds rate by month, for the "insider selling by rate direction" workflow (private, live, never saved).
RATES_FROM = "2023-01-01"   # a little before the insider data sets' first quarter (2023q4), so its first month has a "before"
STEADY = 0.05               # a month's average within 0.05 points of the month before counts as steady


def rate_regimes(points, steady=STEADY):
    """[[month, average, direction]] from monthly averages [(date, value)]: "rising" or "falling" when the month's
    average moved more than `steady` points from the month before, else "steady". The first month has no month
    before it, so it's left out rather than guessed."""
    out = []
    for (_, before), (d, v) in zip(points, points[1:]):
        move = v - before
        out.append([d[:7], round(v, 3), "rising" if move > steady else "falling" if move < -steady else "steady"])
    return out


def fetch_rates(say=print):
    """{"status", "months": [[month, average, direction]], "fetched"}: FRED's DFF averaged by month since RATES_FROM.
    In memory only; never raises; the key is never in a message."""
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        return {"status": "no key", "months": []}
    try:
        pts = observations(_get("series/observations", key, series_id="DFF", observation_start=RATES_FROM,
                                frequency="m", aggregation_method="avg"))
        return {"status": "ok", "months": rate_regimes(pts), "steady": STEADY, "fetched": datetime.now().isoformat(timespec="seconds")}
    except Exception as e:
        say(f"  FRED rates not fetched: {type(e).__name__}")
        return {"status": "failed", "months": []}


# ---------------------------------------------------------------------------------------------------------------
# FRED's release calendar for the Calendar page (private, live, never saved). The ids were read from a real
# releases/dates answer on 2026-12-12. include_release_dates_with_no_data=true is what returns future dates.
RELEASES = {50: "Employment Situation (jobs report)", 10: "Consumer Price Index", 46: "Producer Price Index",
            53: "Gross Domestic Product", 54: "Personal Income and Outlays", 9: "Retail sales (advance)",
            13: "Industrial Production", 180: "Weekly jobless claims"}


def release_rows(payload, keep=RELEASES):
    """[{"date", "id", "name"}] for the releases we show, in date order, one row per release and day."""
    seen, out = set(), []
    for x in payload.get("release_dates", []):
        rid, day = x.get("release_id"), x.get("date")
        if rid in keep and day and (rid, day) not in seen:
            seen.add((rid, day))
            out.append({"date": day, "id": rid, "name": keep[rid]})
    return sorted(out, key=lambda r: (r["date"], r["name"]))


def fetch_release_dates(start, end, say=print):
    """{"status", "rows"}: the chosen releases' dates from start to end (dates as FRED lists them; the page says
    FRED's dates come from each source and may move)."""
    key = os.environ.get("FRED_API_KEY", "").strip()
    if not key:
        return {"status": "no key", "rows": []}
    try:
        payload = _get("releases/dates", key, realtime_start=start, realtime_end=end, sort_order="asc", limit=1000,
                       include_release_dates_with_no_data="true")
        return {"status": "ok", "rows": release_rows(payload), "fetched": datetime.now().isoformat(timespec="seconds")}
    except Exception as e:
        say(f"  FRED release dates not fetched: {type(e).__name__}")
        return {"status": "failed", "rows": []}
