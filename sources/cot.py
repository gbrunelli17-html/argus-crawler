"""
sources/cot.py: the CFTC's Commitments of Traders: who holds futures in oil, gas, gold, copper, Treasuries and stock
indexes, every week since June 2006. No key.

Checked 2026-12-13 against the CFTC's own pages and real answers:
  - the CFTC's Public Reporting Environment (publicreporting.cftc.gov, a Socrata "SODA" API) is the CFTC's own
    data site. Tokens: "Currently, we are not providing tokens to use the Public Reporting APIs"; "As long as you are
    not overusing the API, you should be able to use the API without a token." So: one request per market per check,
    and after the first fill only the weeks after the last one saved.
  - datasets: Disaggregated, futures only (72hh-3qpy: commodities; groups Producer/Merchant/Processor/User, Swap
    Dealers, Managed Money, Other Reportables) and Traders in Financial Futures, futures only (gpe5-46if: groups
    Dealer/Intermediary, Asset Manager/Institutional, Leveraged Funds, Other Reportables). Both start 2006-06-13.
  - a market keeps its cftc_contract_market_code when its name changes (e.g. NYMEX crude was renamed "WTI-PHYSICAL"
    on 2022-02-08, same code 067651), so markets are asked for by code.
  - positions are as of Tuesday, "generally published each Friday at 3:30 pm Eastern Time"; holidays can delay it.
    "historical data is not updated once published", so saved weeks are never asked for again.
  - the CFTC's cautions, kept on the page: "The CFTC does not analyze the data nor make recommendations on it." and
    "CFTC staff does not know specific reasons for traders' positions."
Terms: "Government information at the CFTC website is in the public domain"; "it is requested that in any subsequent
use the CFTC be given appropriate acknowledgement". So on both copies, credited.
"""

from datetime import date

import requests

API = "https://publicreporting.cftc.gov/resource/{}.json"
DISAGG, TFF = "72hh-3qpy", "gpe5-46if"
HISTORY_WEEKS = 156        # "against its own past" = the last three years of weekly reports
HISTORY_MIN = 52           # fewer than a year of reports: no percentile

# Each group: (name shown, long column, short column). The first group of a market is the one its percentile uses.
DISAGG_GROUPS = [("Managed Money", "m_money_positions_long_all", "m_money_positions_short_all"),
                 ("Producer/Merchant/Processor/User", "prod_merc_positions_long", "prod_merc_positions_short")]
TFF_GROUPS = [("Leveraged Funds", "lev_money_positions_long", "lev_money_positions_short"),
              ("Asset Manager/Institutional", "asset_mgr_positions_long", "asset_mgr_positions_short")]
# (key, name shown, dataset, CFTC contract code): codes found in the CFTC's own data on 2026-12-13
MARKETS = [("wti", "WTI crude oil (NYMEX)", DISAGG, "067651"),
           ("natgas", "Natural gas, Henry Hub (NYMEX)", DISAGG, "023651"),
           ("gold", "Gold (COMEX)", DISAGG, "088691"),
           ("copper", "Copper (COMEX)", DISAGG, "085692"),
           ("ust2", "2-year Treasury note (CBOT)", TFF, "042601"),
           ("ust10", "10-year Treasury note (CBOT)", TFF, "043602"),
           ("spx", "E-mini S&P 500 (CME)", TFF, "13874A"),
           ("ndx", "E-mini Nasdaq-100 (CME)", TFF, "209742")]


def groups_for(dataset):
    return DISAGG_GROUPS if dataset == DISAGG else TFF_GROUPS


def parse(rows, dataset):
    """API rows -> {"YYYY-MM-DD": [open interest, long 1, short 1, long 2, short 2]}. Rows missing a number are skipped."""
    out = {}
    for r in rows:
        day = (r.get("report_date_as_yyyy_mm_dd") or "")[:10]
        try:
            vals = [int(float(r["open_interest_all"]))]
            for _, lo, sh in groups_for(dataset):
                vals += [int(float(r[lo])), int(float(r[sh]))]
        except (KeyError, TypeError, ValueError):
            continue
        if len(day) == 10:
            out[day] = vals
    return out


def fetch(dataset, code, after, get):
    cols = ["report_date_as_yyyy_mm_dd", "open_interest_all"] + [c for _, lo, sh in groups_for(dataset) for c in (lo, sh)]
    where = f"cftc_contract_market_code='{code}'" + (f" AND report_date_as_yyyy_mm_dd > '{after}'" if after else "")
    r = get(API.format(dataset), params={"$select": ",".join(cols), "$where": where,
                                          "$order": "report_date_as_yyyy_mm_dd", "$limit": "5000"},
            headers={"User-Agent": f"sec-crawler/1.0 (personal research tool) python-requests/{requests.__version__}"}, timeout=60)
    r.raise_for_status()
    return parse(r.json(), dataset)


def refresh(store, get=None, today=None, say=print):
    """Adds the weeks after the last saved one, market by market. A market that fails keeps what it had and is tried
    again next check. Returns the number of new weeks."""
    get = get or requests.get
    weeks = store.setdefault("weeks", {})
    new, failed = 0, []
    for key, name, dataset, code in MARKETS:
        have = weeks.setdefault(key, {})
        try:
            got = fetch(dataset, code, max(have) if have else None, get)
            new += len(set(got) - set(have))
            have.update(got)
        except Exception as e:
            failed.append(name)
            say(f"  CFTC {name}: {str(e)[:120]}")
    newest = max((max(w) for w in weeks.values() if w), default=None)
    store["fetched"] = (today or date.today()).isoformat()
    store["status"] = {"status": "failed" if len(failed) == len(MARKETS) else "partly" if failed else "ok",
                       "detail": (f"{len(MARKETS) - len(failed)} of {len(MARKETS)} markets, newest week {newest}" if newest else "nothing saved")
                                 + (f"; couldn't get {', '.join(failed)}" if failed else "")}
    return new


def percentile(values, x):
    """Share of values at or below x, 0-100 (rounded). The newest week is part of its own history."""
    return round(100 * sum(1 for v in values if v <= x) / len(values))


def market_summary(weeks, dataset):
    """For one market: the newest week, each group's net (long minus short) and share of open interest, the first
    group's net against its last three years (percentile, low, high), and its weekly net for the chart."""
    ds = sorted(weeks)
    if not ds:
        return None
    newest = ds[-1]
    oi = weeks[newest][0]
    groups = []
    for i, (name, _, _) in enumerate(groups_for(dataset)):
        lo, sh = weeks[newest][1 + 2 * i], weeks[newest][2 + 2 * i]
        groups.append({"name": name, "long": lo, "short": sh, "net": lo - sh,
                       "share": round(100 * (lo - sh) / oi, 1) if oi else None})
    nets = [[d, weeks[d][1] - weeks[d][2]] for d in ds]
    recent = [n for _, n in nets[-HISTORY_WEEKS:]]
    prev = nets[-2][1] if len(nets) > 1 else None
    return {"newest": newest, "oi": oi, "groups": groups,
            "change": None if prev is None else nets[-1][1] - prev,
            "pct": percentile(recent, nets[-1][1]) if len(recent) >= HISTORY_MIN else None,
            "n": len(recent), "lo": min(recent), "hi": max(recent), "first": ds[0], "nets": nets}
