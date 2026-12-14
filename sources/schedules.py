"""
sources/schedules.py: official release calendars for the Calendar page, copied by hand from each body's own page
and checked on 2026-12-12. Nothing here is fetched: these pages are web pages, not APIs, so the dates are written
down once, with where they came from, and the calendar shows nothing past the last published date (never a guess).
When a new year's schedule is published, add its rows here and move the *_THROUGH date.

- FOMC meetings: https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm (page updated Dec 9, 2026).
  The decision comes on the meeting's last day; the page gives no time for the statement, so none is shown.
  "Each meeting date is tentative until confirmed at the meeting immediately preceding it" (the 2027 note).
- ECB Governing Council monetary policy meetings: https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html
  (checked 2026-12-13). Each is two days in Frankfurt; the decisions come on day 2, so day 2 is listed. The page lists
  meetings from now on only, so no past ECB meetings are shown. Non-monetary-policy meetings are left out.
- Bank of England MPC announcements: https://www.bankofengland.co.uk/monetary-policy/upcoming-mpc-dates ("2026 confirmed
  dates", "2027 confirmed dates", checked 2026-12-13), and Bank Rate from
  https://www.bankofengland.co.uk/monetary-policy/the-interest-rate-bank-rate. The Bank's terms allow its website
  material for personal, non-commercial use (https://www.bankofengland.co.uk/legal), and its open-licensed database
  refuses automated requests, so these are copied by hand and shown on the private copy only.
- FINRA short interest: https://www.finra.org/filing-reporting/regulatory-filing-systems/short-interest
  (settlement date -> publication date). FINRA: private copy only, as all FINRA material.
- EIA: Weekly Petroleum Status Report, Wednesdays 10:30 ET (https://www.eia.gov/petroleum/supply/weekly/schedule.php),
  and Weekly Natural Gas Storage Report, Thursdays 10:30 ET (https://ir.eia.gov/ngs/schedule.html), each with the
  holiday shifts the pages list. These are the two releases behind sources/eia.py's weekly series.
"""
from datetime import date, timedelta

CHECKED = "2026-12-12"

FED_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
# (first day, last day, with a Summary of Economic Projections)
FOMC = [("2026-01-27", "2026-01-28", False), ("2026-03-17", "2026-03-18", True), ("2026-04-28", "2026-04-29", False),
        ("2026-06-16", "2026-06-17", True), ("2026-07-28", "2026-07-29", False), ("2026-09-15", "2026-09-16", True),
        ("2026-10-27", "2026-10-28", False), ("2026-12-08", "2026-12-09", True),
        ("2027-01-26", "2027-01-27", False), ("2027-03-16", "2027-03-17", True), ("2027-04-27", "2027-04-28", False),
        ("2027-06-08", "2027-06-09", True), ("2027-07-27", "2027-07-28", False), ("2027-09-14", "2027-09-15", True),
        ("2027-10-26", "2027-10-27", False), ("2027-11-16", "2027-11-17", True)]

ECB_URL = "https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html"
# decision days (day 2 of each monetary policy meeting)
ECB = ["2026-12-17", "2027-02-04", "2027-03-18", "2027-04-29", "2027-06-10", "2027-07-22", "2027-09-09", "2027-10-28",
       "2027-12-16", "2028-02-03", "2028-03-23", "2028-05-04", "2028-06-08", "2028-07-20", "2028-09-07", "2028-10-12",
       "2028-12-07"]

BOE_URL = "https://www.bankofengland.co.uk/monetary-policy/upcoming-mpc-dates"
BOE_RATE_URL = "https://www.bankofengland.co.uk/monetary-policy/the-interest-rate-bank-rate"
# announcement day -> with a Monetary Policy Report
BOE = {"2026-02-05": True, "2026-03-19": False, "2026-04-30": True, "2026-06-18": False, "2026-07-30": True,
       "2026-09-17": False, "2026-11-05": True, "2026-12-17": False,
       "2027-02-04": True, "2027-03-18": False, "2027-04-29": True, "2027-06-17": False, "2027-07-29": True,
       "2027-09-16": False, "2027-11-04": True, "2027-12-16": False}
# Bank Rate as the Bank's page gave it on the day checked: "Bank Rate raised to 4%", "Published on 5 November 2026"
BOE_RATE = {"rate": 4.0, "since": "2026-11-05", "change": 0.25, "checked": "2026-12-13"}

FINRA_URL = "https://www.finra.org/filing-reporting/regulatory-filing-systems/short-interest"
# settlement date -> the date FINRA publishes the short interest for it
FINRA = {"2026-11-13": "2026-11-24", "2026-11-30": "2026-12-09", "2026-12-15": "2026-12-24", "2026-12-31": "2027-01-12",
         "2027-01-15": "2027-01-27", "2027-01-29": "2027-02-09", "2027-02-12": "2027-02-24", "2027-02-26": "2027-03-09",
         "2027-03-15": "2027-03-24", "2027-03-31": "2027-04-09", "2027-04-15": "2027-04-26", "2027-04-30": "2027-05-11",
         "2027-05-14": "2027-05-25", "2027-05-28": "2027-06-09", "2027-06-15": "2027-06-25", "2027-06-30": "2027-07-12",
         "2027-07-15": "2027-07-26", "2027-07-30": "2027-08-10", "2027-08-13": "2027-08-24", "2027-08-31": "2027-09-10",
         "2027-09-15": "2027-09-24", "2027-09-30": "2027-10-11", "2027-10-15": "2027-10-26", "2027-10-29": "2027-11-09",
         "2027-11-15": "2027-11-24", "2027-11-30": "2027-12-09", "2027-12-15": "2027-12-27", "2027-12-31": "2028-01-11"}

PETRO_URL = "https://www.eia.gov/petroleum/supply/weekly/schedule.php"
GAS_URL = "https://ir.eia.gov/ngs/schedule.html"
EIA_FROM, EIA_THROUGH = date(2026, 11, 1), date(2027, 12, 31)   # the span whose shifts both pages list
# petroleum: data for the week ending (a Friday) -> (release date, time), when it isn't the next Wednesday at 10:30
PETRO_SHIFTS = {"2026-11-06": ("2026-11-12", "12:00"), "2027-01-15": ("2027-01-21", "12:00"), "2027-02-12": ("2027-02-18", "12:00"),
                "2027-05-28": ("2027-06-03", "12:00"), "2027-07-02": ("2027-07-08", "12:00"), "2027-09-03": ("2027-09-09", "12:00"),
                "2027-10-08": ("2027-10-14", "12:00")}
# gas storage: the shifted release dates; each replaces that week's Thursday 10:30 release
GAS_SHIFTS = {"2026-11-13": "10:30", "2026-11-25": "12:00", "2027-11-10": "12:00", "2027-11-24": "12:00"}


def iso(d):
    return d.isoformat()


def short(d):
    return date.fromisoformat(d).strftime("%b %-d")


def fomc(start, end):
    out = []
    for first, last, sep in FOMC:
        if iso(start) <= last <= iso(end):
            a, b = date.fromisoformat(first), date.fromisoformat(last)
            span = f"{a.strftime('%b')} {a.day}–{b.day}" if a.month == b.month else f"{short(first)}–{short(last)}"
            out.append({"d": last, "time": None, "kind": "fed", "what": f"FOMC meeting, {span}: the policy decision",
                        "note": ("with the Fed's economic projections; " if sep else "")
                        + ("tentative until the meeting before confirms it" if first >= "2027" else "the time isn't on the Fed's calendar"),
                        "src": FED_URL})
    return out


def ecb(start, end):
    return [{"d": d, "time": None, "kind": "ecb", "what": "ECB Governing Council: the monetary policy decision",
             "note": "day 2 of the meeting in Frankfurt", "src": ECB_URL} for d in ECB if iso(start) <= d <= iso(end)]


def boe(start, end):
    return [{"d": d, "time": None, "kind": "boe", "what": "Bank of England MPC: Bank Rate announcement",
             "note": "with the Monetary Policy Report" if mpr else "with the MPC summary and minutes", "src": BOE_URL}
            for d, mpr in BOE.items() if iso(start) <= d <= iso(end)]


def finra(start, end):
    return [{"d": pub, "time": None, "kind": "finra", "what": f"FINRA publishes short interest for the {short(settle)} settlement date",
             "note": "short interest as of that date", "src": FINRA_URL}
            for settle, pub in FINRA.items() if iso(start) <= pub <= iso(end)]


def eia(start, end):
    """The weekly rule with each listed shift, only inside the span both pages cover."""
    lo, hi = max(start, EIA_FROM), min(end, EIA_THROUGH)
    out = []
    if lo > hi:
        return out
    friday = lo - timedelta(days=(lo.weekday() - 4) % 7 + 7)   # a Friday week-ending before the window
    gas_by_week = {date.fromisoformat(d).isocalendar()[:2]: (d, t) for d, t in GAS_SHIFTS.items()}
    while friday <= hi:
        wk = iso(friday)
        d, t = PETRO_SHIFTS.get(wk, (iso(friday + timedelta(days=5)), "10:30"))
        if iso(lo) <= d <= iso(hi):
            out.append({"d": d, "time": t, "kind": "eia", "what": "Weekly Petroleum Status Report (crude oil stocks)",
                        "note": f"data for the week ending {short(wk)}", "src": PETRO_URL})
        thursday = friday + timedelta(days=6)
        d, t = gas_by_week.get(thursday.isocalendar()[:2], (iso(thursday), "10:30"))
        if iso(lo) <= d <= iso(hi):
            out.append({"d": d, "time": t, "kind": "eia", "what": "Weekly Natural Gas Storage Report",
                        "note": "working gas in storage, Lower 48", "src": GAS_URL})
        friday += timedelta(days=7)
    return out


def events(start, end, private):
    """Every scheduled release between start and end, by date. FINRA and the Bank of England only on the private copy."""
    ev = fomc(start, end) + ecb(start, end) + eia(start, end) + ((finra(start, end) + boe(start, end)) if private else [])
    return sorted(ev, key=lambda e: (e["d"], e["time"] or "99"))
