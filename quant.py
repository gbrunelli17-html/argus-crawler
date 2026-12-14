"""
quant.py: the stats behind the Lab and the Company page (Stage 4 of docs/quant-plan.md).

Standard library only, so every step can be read and checked by hand. Each formula is written out in plain words,
with a five-day example you can redo on a calculator, in docs/quant-math.md; tests/test_quant.py uses the same
numbers.

Input is the saved price store (data/prices.json, from sources/prices.py and sources/tiingo_prices.py):
store["closes"][ticker][day] = {"c": close, "div": dividend paid that day, "split": split factor, ...}.
Prices are Tiingo's "Internal Use Only" data, so everything here is shown on the private page only.

Rules kept throughout:
  - returns are our own total returns, from the raw close plus dividends and splits (never Tiingo's adjClose,
    which is rewritten back in time each time a dividend is paid);
  - a number that can't be worked out honestly is None, never 0: too few days, no SPY, no shared days.
"""
import math
from statistics import mean, stdev

TRADING_DAYS = 252       # trading days in a year, used to annualise daily numbers
BENCHMARK = "SPY"
MIN_CORR_DAYS = 120      # fewer shared days than this: the correlation is left blank
YEAR = 252               # beta and Sharpe look at the last year of shared days


def closes(store, ticker):
    """[(day, close, dividend, split), ...] oldest first, from the saved store."""
    days = (store.get("closes") or {}).get(ticker) or {}
    return [(d, v["c"], v.get("div") or 0.0, v.get("split") or 1.0) for d, v in sorted(days.items()) if v.get("c")]


def daily_returns(rows, calendar=None):
    """{day: return} between back-to-back saved days, as total returns:

        return = (close today + dividend today) x split today / close yesterday - 1

    The split factor puts today's close back on yesterday's share count (a 10-for-1 split makes the close 10 times
    smaller; times 10, it compares with yesterday's again). The dividend is added back, so paying one isn't a loss.
    When `calendar` (ordered trading days, e.g. SPY's) is supplied, a return is emitted only when `d0` is the
    immediately preceding trading day in `calendar`, preventing multi-day gaps from being mixed with 1-day returns."""
    pos = {d: i for i, d in enumerate(calendar)} if calendar else None
    out = {}
    for (d0, c0, _, _), (d1, c1, div, split) in zip(rows, rows[1:]):
        if pos is not None:
            i0, i1 = pos.get(d0), pos.get(d1)
            if i0 is None or i1 is None or i1 - i0 != 1:
                continue
        if c0 > 0:
            out[d1] = (c1 + div) * split / c0 - 1
    return out


def growth_index(returns):
    """[(day, value), ...]: what $1 grows to, day by day, from the returns (the first value is after day one)."""
    value, out = 1.0, []
    for d in sorted(returns):
        value *= 1 + returns[d]
        out.append((d, value))
    return out


def volatility(returns, days):
    """Annualised volatility over the last `days` returns: the standard deviation of the daily returns
    (sample, n - 1) times the square root of 252. None with fewer than `days` returns."""
    r = [returns[d] for d in sorted(returns)][-days:]
    if len(r) < days or days < 2:
        return None
    return stdev(r) * math.sqrt(TRADING_DAYS)


def aligned(a, b, last=None):
    """Two return lists on the days both have, oldest first (optionally only the newest `last` shared days)."""
    days = sorted(set(a) & set(b))
    if last:
        days = days[-last:]
    return [a[d] for d in days], [b[d] for d in days]


def covariance(x, y):
    mx, my = mean(x), mean(y)
    return sum((p - mx) * (q - my) for p, q in zip(x, y)) / (len(x) - 1)


def beta(returns, market, last=YEAR, min_days=60):
    """How much the stock moved with SPY: covariance(stock, SPY) / variance(SPY), over the newest `last` shared days.
    1 = moved like SPY, 2 = twice as much, 0.5 = half. None with fewer than min_days shared days."""
    x, m = aligned(returns, market, last)
    if len(x) < min_days:
        return None
    var = covariance(m, m)
    return covariance(x, m) / var if var else None


def correlation(a, b, min_days=MIN_CORR_DAYS, last=YEAR):
    """Pearson correlation of two return series on their shared days (newest `last`): +1 moved together,
    0 no link, -1 opposite. None (blank) with fewer than min_days shared days."""
    x, y = aligned(a, b, last)
    if len(x) < min_days:
        return None
    sx, sy = stdev(x), stdev(y)
    return covariance(x, y) / (sx * sy) if sx and sy else None


def max_drawdown(returns):
    """The biggest fall from a high to a later low in the growth index, with both dates:
    {"drawdown": -0.25, "peak": day, "trough": day}. None with fewer than two returns."""
    idx = growth_index(returns)
    if len(idx) < 2:
        return None
    peak_day, peak = None, 1.0   # the start ($1) counts as the first high
    worst = {"drawdown": 0.0, "peak": None, "trough": None}
    for d, v in idx:
        if v > peak:
            peak, peak_day = v, d
        fall = v / peak - 1
        if fall < worst["drawdown"]:
            worst = {"drawdown": fall, "peak": peak_day or "start", "trough": d}
    return worst


def sharpe(returns, rf_year=0.0, last=YEAR, min_days=60):
    """Return per unit of risk over the newest `last` days, annualised:
    (average daily return - risk-free rate / 252) / standard deviation of daily returns x square root of 252.
    rf_year is the 3-month T-bill rate as a fraction (0.04 = 4%). FRED numbers are never saved, so the caller
    passes the rate in and shows it next to the result. None with fewer than min_days returns."""
    r = [returns[d] for d in sorted(returns)][-last:]
    if len(r) < min_days:
        return None
    sd = stdev(r)
    return (mean(r) - rf_year / TRADING_DAYS) / sd * math.sqrt(TRADING_DAYS) if sd else None


def total_return(returns, last):
    """Growth over the newest `last` returns, as a fraction (0.12 = +12%). None if there aren't that many."""
    r = [returns[d] for d in sorted(returns)][-last:]
    if len(r) < last:
        return None
    value = 1.0
    for x in r:
        value *= 1 + x
    return value - 1


def stats_for(store, ticker, rf_year=0.0):
    """Every number the Company page shows for one ticker. Values that can't be worked out are None."""
    rows = closes(store, ticker)
    spy_rows = closes(store, BENCHMARK)
    cal = [d for d, *_ in spy_rows] if spy_rows else None
    r = daily_returns(rows, calendar=cal)
    spy = daily_returns(spy_rows)
    dd = max_drawdown({d: x for d, x in r.items() if d >= (sorted(r)[-YEAR] if len(r) >= YEAR else "")})
    return {
        "ticker": ticker, "days": len(rows), "first": rows[0][0] if rows else None, "last": rows[-1][0] if rows else None,
        "close": rows[-1][1] if rows else None,
        "return_1y": total_return(r, YEAR), "spy_1y": total_return(spy, YEAR),
        "vol_30": volatility(r, 30), "vol_90": volatility(r, 90),
        "beta": beta(r, spy), "sharpe": sharpe(r, rf_year), "rf_year": rf_year,
        "drawdown_1y": dd, "drawdown_all": max_drawdown(r),
    }


def correlation_matrix(store, tickers):
    """{(a, b): correlation} for every pair (a before b in the list). Blank pairs (too few days) are None."""
    spy_rows = closes(store, BENCHMARK)
    cal = [d for d, *_ in spy_rows] if spy_rows else None
    rets = {t: daily_returns(closes(store, t), calendar=cal) for t in tickers}
    return {(a, b): correlation(rets[a], rets[b]) for i, a in enumerate(tickers) for b in tickers[i + 1:]}


# ---------------------------------------------------------------------------------------------------------------
# The Lab's calculators (dashboard/static/calc.js does the same sums in the page; tests/test_calc.py checks the two
# agree). They work on numbers you type: none of them is a forecast or advice. Maths in docs/quant-math.md.

def norm_cdf(x):
    """The chance a standard normal value is below x (the bell curve's area to the left)."""
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def norm_pdf(x):
    return math.exp(-x * x / 2) / math.sqrt(2 * math.pi)


def black_scholes(spot, strike, years, rate, vol, dividend=0.0):
    """The Black-Scholes model's price of a European call and put, and its Greeks (how the price changes when one
    input moves). rate, vol and dividend are yearly, as fractions (0.05 = 5%). None if an input can't be used."""
    if min(spot, strike, years, vol) <= 0:
        return None
    sq = vol * math.sqrt(years)
    d1 = (math.log(spot / strike) + (rate - dividend + vol * vol / 2) * years) / sq
    d2 = d1 - sq
    disc_r, disc_q = math.exp(-rate * years), math.exp(-dividend * years)
    call = spot * disc_q * norm_cdf(d1) - strike * disc_r * norm_cdf(d2)
    put = strike * disc_r * norm_cdf(-d2) - spot * disc_q * norm_cdf(-d1)
    return {
        "call": call, "put": put, "d1": d1, "d2": d2,
        "delta_call": disc_q * norm_cdf(d1), "delta_put": disc_q * (norm_cdf(d1) - 1),
        "gamma": disc_q * norm_pdf(d1) / (spot * sq),
        "vega": spot * disc_q * norm_pdf(d1) * math.sqrt(years) / 100,          # per 1 percentage point of vol
        "theta_call": (-spot * disc_q * norm_pdf(d1) * vol / (2 * math.sqrt(years)) - rate * strike * disc_r * norm_cdf(d2)
                       + dividend * spot * disc_q * norm_cdf(d1)) / 365,         # per calendar day
        "theta_put": (-spot * disc_q * norm_pdf(d1) * vol / (2 * math.sqrt(years)) + rate * strike * disc_r * norm_cdf(-d2)
                      - dividend * spot * disc_q * norm_cdf(-d1)) / 365,
        "rho_call": strike * years * disc_r * norm_cdf(d2) / 100,               # per 1 percentage point of rate
        "rho_put": -strike * years * disc_r * norm_cdf(-d2) / 100,
    }


def dcf(fcf, growth, years, terminal_growth, discount, cash=0.0, debt=0.0, shares=None):
    """A discounted cash flow worked through: free cash flow grows by `growth` a year for `years` years, then by
    `terminal_growth` for ever; each year's cash is worth less today by `discount` a year. Returns the sum, the
    value per share if shares are given, and each year's row. These are YOUR assumptions, not a forecast.
    None when the discount rate isn't above the growth for ever (the sum would never end)."""
    if discount <= terminal_growth or years < 1:
        return None
    rows, flow, today = [], fcf, 0.0
    for y in range(1, int(years) + 1):
        flow *= 1 + growth
        pv = flow / (1 + discount) ** y
        rows.append({"year": y, "fcf": flow, "pv": pv})
        today += pv
    terminal = flow * (1 + terminal_growth) / (discount - terminal_growth)
    terminal_pv = terminal / (1 + discount) ** int(years)
    enterprise = today + terminal_pv
    # Never silently treat missing (None) cash/debt as zero when bridging Enterprise Value -> Equity Value
    equity = None if (cash is None or debt is None) else enterprise + cash - debt
    return {"rows": rows, "explicit": today, "terminal": terminal, "terminal_pv": terminal_pv,
            "enterprise": enterprise, "equity": equity,
            "per_share": equity / shares if (equity is not None and shares) else None}


def compound(start, rate, years, add_each_year=0.0):
    """What `start` grows to at `rate` a year for `years` years, adding `add_each_year` at each year's end."""
    value, path = start, [start]
    for _ in range(int(years)):
        value = value * (1 + rate) + add_each_year
        path.append(value)
    return {"end": value, "path": path, "put_in": start + add_each_year * int(years)}


def real_return(nominal, inflation):
    """A return after prices rose: (1 + nominal) / (1 + inflation) - 1. Not just nominal minus inflation."""
    return (1 + nominal) / (1 + inflation) - 1


def historical_var(returns, level=0.95, value=1.0):
    """Historical value at risk: the one-day loss that only (1 - level) of past days were worse than, on `value`
    invested. Also the average of those worse days (expected shortfall). None with under 100 days."""
    r = sorted(x for x in returns if x is not None)
    if len(r) < 100:
        return None
    k = int(math.floor((1 - level) * len(r)))
    tail = r[:max(1, k)]
    return {"var": -r[k] * value, "shortfall": -mean(tail) * value, "days": len(r), "worst": -r[0] * value}


def two_asset(weight_a, vol_a, vol_b, rho, ret_a=None, ret_b=None):
    """The volatility of a mix of two holdings: sqrt(wa² sa² + wb² sb² + 2 wa wb rho sa sb), with wb = 1 - wa.
    Lower than the weighted average whenever rho < 1: that gap is what diversification means."""
    wa, wb = weight_a, 1 - weight_a
    var = wa * wa * vol_a * vol_a + wb * wb * vol_b * vol_b + 2 * wa * wb * rho * vol_a * vol_b
    out = {"vol": math.sqrt(max(0.0, var)), "average_vol": wa * vol_a + wb * vol_b}
    if ret_a is not None and ret_b is not None:
        out["ret"] = wa * ret_a + wb * ret_b
    return out


def bond(face, coupon_rate, yield_rate, years, freq=2):
    """A plain bond's price at a yield, and how sensitive that price is to the yield.
    Each period pays face × coupon ÷ freq; the last one also pays the face back. Each payment is worth
    payment ÷ (1 + yield ÷ freq)^period today; the price is their sum.
    Macaulay duration: the payments' average time in years, weighted by their value today.
    Modified duration = Macaulay ÷ (1 + yield ÷ freq): about how much the price falls, in %, for 1 point more yield.
    Convexity: the bend in that line, so the guess for a bigger move is −modified × Δy + ½ × convexity × Δy²."""
    n = int(round(years * freq))
    if years <= 0 or freq < 1 or abs(years * freq - n) > 1e-9:
        return None  # coupon bonds mature on a payment date in this model
    y = yield_rate / freq
    if n < 1 or freq < 1 or face <= 0 or 1 + y <= 0:
        return None
    pay = face * coupon_rate / freq
    rows, price, weighted, bend = [], 0.0, 0.0, 0.0
    for t in range(1, n + 1):
        cash = pay + (face if t == n else 0.0)
        pv = cash / (1 + y) ** t
        rows.append({"period": t, "years": t / freq, "cash": cash, "pv": pv})
        price += pv
        weighted += t / freq * pv
        bend += cash * t * (t + 1) / (1 + y) ** (t + 2)
    mac = weighted / price
    mod = mac / (1 + y)
    conv = bend / (price * freq * freq)
    return {"price": price, "macaulay": mac, "modified": mod, "convexity": conv, "rows": rows,
            "up_1pt": price * (-mod * 0.01 + 0.5 * conv * 0.0001)}


def yield_to_maturity(price, face, coupon_rate, years, freq=2):
    """The one yield at which bond() gives this price: found by halving the gap (bisection), since a higher yield
    always means a lower price. None if no yield between −50% and 500% a year gives it."""
    lo, hi = -0.5, 5.0
    f = lambda y: (bond(face, coupon_rate, y, years, freq) or {}).get("price")
    if f(lo) is None or f(hi) is None or not (f(hi) <= price <= f(lo)):
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        if f(mid) > price:
            lo = mid
        else:
            hi = mid
    ytm = (lo + hi) / 2
    return {"ytm": ytm, "current": face * coupon_rate / price if price > 0 else None}


def leg_value(leg, s):
    """One leg's profit at expiry if the share ends at s. A leg: kind "call", "put" or "stock"; side +1 (bought) or
    −1 (sold); strike (the price paid, for stock); premium per share (0 for stock); qty in shares."""
    k = leg["strike"]
    if leg["kind"] == "call":
        v = max(s - k, 0.0) - leg["premium"]
    elif leg["kind"] == "put":
        v = max(k - s, 0.0) - leg["premium"]
    else:
        v = s - k
    return leg["side"] * leg["qty"] * v


def payoff(legs, top=None, steps=400):
    """Profit at expiry across share prices from 0 to top (default: twice the highest strike), the break-even
    prices (where it crosses zero, found between grid points), and the most gained and lost on that range.
    "unlimited" when the line still rises (or falls) past the top: a bought call or sold call has no cap."""
    if not legs:
        return None
    top = top or 2 * max(l["strike"] for l in legs)
    grid = [top * i / steps for i in range(steps + 1)]
    vals = [sum(leg_value(l, s) for l in legs) for s in grid]
    # Piecewise-linear payoffs can change slope only at zero or a leg's strike.
    # Solve each segment directly so narrow spreads don't disappear between grid points.
    knots = sorted({0.0, top, *(l["strike"] for l in legs if 0 < l["strike"] < top)})
    knot_values = [sum(leg_value(l, s) for l in legs) for s in knots]
    evens = []
    for i, (a, b) in enumerate(zip(knot_values, knot_values[1:])):
        if a == 0:
            evens.append(knots[i])
        if a * b < 0:
            evens.append(knots[i] + (knots[i + 1] - knots[i]) * a / (a - b))
    if knot_values[-1] == 0:
        evens.append(knots[-1])
    evens = sorted(set(round(v, 12) for v in evens))
    extrema = [*knot_values, *vals]
    slope = sum(l["side"] * l["qty"] for l in legs if l["kind"] in ("call", "stock"))   # each $1 past every strike
    return {"grid": grid, "vals": vals, "breakevens": evens,
            "max_gain": "unlimited" if slope > 0 else max(extrema), "max_loss": "unlimited" if slope < 0 else min(extrema)}


def frontier(vol_a, vol_b, rho, ret_a, ret_b, steps=20):
    """Every mix of two holdings from all B (weight 0) to all A (weight 1): its volatility and return (two_asset),
    plus the mix with the lowest volatility: wa = (sb² − rho sa sb) ÷ (sa² + sb² − 2 rho sa sb), kept within 0..1."""
    pts = [{"w": i / steps, **two_asset(i / steps, vol_a, vol_b, rho, ret_a, ret_b)} for i in range(steps + 1)]
    den = vol_a ** 2 + vol_b ** 2 - 2 * rho * vol_a * vol_b
    w = min(1.0, max(0.0, (vol_b ** 2 - rho * vol_a * vol_b) / den)) if den > 0 else 0.5
    return {"points": pts, "min_w": w, "min": two_asset(w, vol_a, vol_b, rho, ret_a, ret_b)}
