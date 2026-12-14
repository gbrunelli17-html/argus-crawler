"""
sources/pageviews.py: how many people read each watched company's English Wikipedia article, day by day, from the
Wikimedia Analytics API. No key needed.

Finding each company's article (never guessed from its name): Wikidata, Wikipedia's sister database, records many
companies' SEC Central Index Key (property P5531, written with its leading zeros). One query to Wikidata's SPARQL
service asks for the items with our companies' CIKs and their English Wikipedia articles. A company Wikidata has no
CIK for, or one CIK linked to more than one article, gets no article and the page says why.

Checked 2026-12-13 (docs and a real answer):
  - pageviews: https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/
    <article>/daily/<YYYYMMDD>/<YYYYMMDD>; answer {"items": [{"timestamp": "2026120100", "views": 14023, ...}]}.
    "user" leaves out bots and crawlers. Data starts July 1, 2015. Views of a redirect don't count for the article.
  - the article name is used exactly as Wikidata's link gives it (already percent-encoded, e.g. AT%26T).
  - "Data provided by the API is available under the CC0 1.0 license": free to save and to show anywhere.
  - rate limits (mediawiki.org "Wikimedia APIs/Rate limits", new in 2026, read 2026-12-13), per minute:
    "Unidentified" clients 10, "Unauthenticated bot requests with a compliant User-Agent header" 200. A compliant
    User-Agent names the tool and gives contact details ("an email address, a website, or a wiki user").
    Contact details are the owner's choice, so they live in .env (WIKIMEDIA_CONTACT) and never in code: with
    them, requests go every 0.4 s; without, every 6.5 s (under 10 a minute), so a first fill takes several minutes.
  - "respect the Retry-After header provided with a 429": on a 429 we wait that long once (up to a minute),
    and on a second one stop; the rest is fetched by the next check.
Wikidata's data is also CC0.
"""

import os
import statistics
import time
from datetime import date, timedelta

import requests

WIKIDATA = "https://query.wikidata.org/sparql"
VIEWS = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/en.wikipedia/all-access/user/"
         "{article}/daily/{start}/{end}")
FIRST_DAYS = 730           # a new company: two years back, enough for a normal
TITLES_EVERY = 30          # look the articles up again after this many days (an article can be renamed)
NORMAL_DAYS = 90           # "normal": the median of the 90 days before
NORMAL_MIN = 30


def contact():
    return os.environ.get("WIKIMEDIA_CONTACT", "").strip()


def pause():
    """Seconds between requests: under 200 a minute with contact details, under 10 a minute without."""
    return 0.4 if contact() else 6.5


def user_agent():
    c = contact()
    return f"sec-crawler/1.0 (personal research tool{'; ' + c if c else ''}) python-requests/{requests.__version__}"


def find_articles(ciks, get=None):
    """{ticker: CIK} -> {ticker: {"article": ..., "item": "Q..."} or {"none": why}}. One Wikidata query."""
    get = get or requests.get
    padded = {t: str(c).zfill(10) for t, c in ciks.items() if c}
    values = " ".join(f'"{c}"' for c in sorted(set(padded.values())))
    query = (f"SELECT ?cik ?item ?article WHERE {{ VALUES ?cik {{ {values} }} ?item wdt:P5531 ?cik . "
             "OPTIONAL { ?article schema:about ?item ; schema:isPartOf <https://en.wikipedia.org/> . } }")
    r = get(WIKIDATA, params={"query": query, "format": "json"}, headers={"User-Agent": user_agent()}, timeout=60)
    r.raise_for_status()
    found = {}
    for b in r.json()["results"]["bindings"]:
        item = b["item"]["value"].rsplit("/", 1)[-1]
        article = b.get("article", {}).get("value", "").rsplit("/", 1)[-1]
        found.setdefault(b["cik"]["value"], set()).add((item, article))
    out = {}
    for t, c in padded.items():
        hits = found.get(c, set())
        articles = {a for _, a in hits if a}
        if not hits:
            out[t] = {"none": "Wikidata has no item with this company's SEC CIK"}
        elif len(articles) != 1:
            out[t] = {"none": "no English Wikipedia article linked" if not articles else "the CIK links to more than one article"}
        else:
            out[t] = {"article": articles.pop(), "item": sorted(i for i, _ in hits)[0]}
    return out


def parse(payload):
    """A pageviews answer -> {"YYYY-MM-DD": views}."""
    out = {}
    for it in payload.get("items") or []:
        ts, v = str(it.get("timestamp", "")), it.get("views")
        if len(ts) >= 8 and isinstance(v, int):
            out[f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"] = v
    return out


def refresh(store, ciks, get=None, today=None, sleep=time.sleep, say=print):
    """Articles (looked up again every TITLES_EVERY days), then each article's days not saved yet, up to yesterday.
    One request at a time; one company failing never stops the others. Returns how many days were added."""
    get = get or requests.get
    today = today or date.today()
    store.setdefault("views", {})
    if not store.get("articles") or store.get("articles_on", "") < (today - timedelta(days=TITLES_EVERY)).isoformat() \
            or set(ciks) - set(store["articles"]):
        try:
            store["articles"] = find_articles(ciks, get)
            store["articles_on"] = today.isoformat()
        except Exception as e:   # keep the old list, if any
            say(f"  Wikidata: {str(e)[:150]}")
            store.setdefault("articles", {})
    end = today - timedelta(days=1)
    added, failed, left, waited = 0, 0, 0, False
    todo = []
    for t in sorted(ciks):
        a = (store["articles"].get(t) or {}).get("article")
        saved = store["views"].setdefault(t, {}) if a else None
        start = (date.fromisoformat(max(saved)) + timedelta(days=1) if saved else today - timedelta(days=FIRST_DAYS)) if a else None
        if a and start <= end:
            todo.append((t, a, start))
    for k, (t, a, start) in enumerate(todo):
        url = VIEWS.format(article=a, start=start.strftime("%Y%m%d"), end=end.strftime("%Y%m%d"))
        try:
            r = get(url, headers={"User-Agent": user_agent()}, timeout=30)
            if r.status_code == 429 and not waited:   # told to slow down: wait as asked, once, then try again
                waited = True
                sleep(min(60, int(r.headers.get("Retry-After", 5) or 5)))
                r = get(url, headers={"User-Agent": user_agent()}, timeout=30)
            if r.status_code == 429:   # still refused: stop here; the next check carries on from this company
                left = len(todo) - k
                say(f"  Wikimedia asked us to slow down; {left} companies left for the next check.")
                break
            if r.status_code != 404:   # 404: no views recorded for these days yet, nothing to add
                r.raise_for_status()
                new = parse(r.json())
                store["views"][t].update(new)
                added += len(new)
        except Exception as e:
            failed += 1
            say(f"  {t} pageviews: {str(e)[:120]}")
        if k < len(todo) - 1:
            sleep(pause())
    with_art = sum(1 for v in store["articles"].values() if v.get("article"))
    behind = failed + left
    store["status"] = {"status": "ok" if with_art and not behind else "partly" if with_art else "failed",
                       "detail": f"{with_art} of {len(ciks)} companies have an article"
                                 + (f"; {left} left for the next check" if left else "") + (f"; {failed} couldn't be fetched" if failed else "")}
    return added


def attention(days, normal_days=NORMAL_DAYS):
    """The newest day's views against the median of the `normal_days` days before it. None with too few days."""
    if not days:
        return None
    ds = sorted(days)
    last, before = ds[-1], [days[d] for d in ds[-(normal_days + 1):-1]]
    if len(before) < NORMAL_MIN:
        return None
    mid = statistics.median(before)
    return {"day": last, "views": days[last], "normal": mid, "ratio": days[last] / mid if mid else None}
