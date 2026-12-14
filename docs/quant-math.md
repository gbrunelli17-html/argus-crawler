# The stats, in plain words

`quant.py` works out every number on the Lab and Company pages. This page says what each one means, then works
through one five-day example you can check with a calculator. `tests/test_quant.py` uses the same numbers, so if
this page and the code ever disagree, a test fails.

Prices are Tiingo's (Internal Use Only), so all of this shows on the private page only.

## The example

| Day | Close | SPY's daily return |
| --- | ---: | ---: |
| 1 | $100.00 | |
| 2 | $102.00 | +1.0% |
| 3 | $100.98 | −0.5% |
| 4 | $104.0094 | +1.2% |
| 5 | $101.929212 | −1.0% |

## Daily return (total return)

`return = (close today + dividend paid today) × split factor today ÷ close yesterday − 1`

- Day 2: 102 ÷ 100 − 1 = **+2%**. Then −1%, +3%, −2%.
- A dividend is added back, so paying one doesn't count as a fall: close $99, a $1 dividend, after $100 → 0%.
- A split puts today's close back on yesterday's share count: after a 10-for-1 split a $100 share closes at $10;
  10 × 10 ÷ 100 − 1 = 0%.
- We don't use Tiingo's `adjClose`: it is rewritten back in time every time a dividend is paid.

## Total return over a stretch

Multiply (1 + each return) and take away 1: 1.02 × 0.99 × 1.03 × 0.98 − 1 = **+1.93%** (101.929212 ÷ 100 − 1).

## Volatility

How much the daily returns jump around. Average of the four returns: (2 − 1 + 3 − 2) ÷ 4 = 0.5%. Distances from
the average: 1.5, −1.5, 2.5, −2.5 (%). Squared and added: 2.25 + 2.25 + 6.25 + 6.25 = 17 (%²); divided by
3 (one less than the count): 5.667; square root: **2.38% a day**. Annualised (× √252 ≈ 15.87): **37.8% a year**.
The page shows it over the last 30 and 90 trading days.

## Beta against SPY

How much the stock moved along with SPY. `covariance(stock, SPY) ÷ variance(SPY)`.
SPY's average is 0.175%; its distances are 0.825, −0.675, 1.025, −1.175 (%).
- covariance = (1.5×0.825 + (−1.5)(−0.675) + 2.5×1.025 + (−2.5)(−1.175)) ÷ 3 = 7.75 ÷ 3 = 2.583 (%²)
- variance of SPY = (0.825² + 0.675² + 1.025² + 1.175²) ÷ 3 = 3.5675 ÷ 3 = 1.189 (%²)
- beta = 2.583 ÷ 1.189 ≈ **2.17**: in this example the stock moved about twice as much as SPY.
The page uses the last 252 shared days and leaves beta blank under 60.

## Correlation

Covariance ÷ (the two standard deviations multiplied): 2.583 ÷ (2.380 × 1.090) ≈ **0.995**. +1 means they
moved together, 0 no link, −1 opposite. Blank under 120 shared days. Correlation is not cause.

## Max drawdown

The biggest fall from a high to a later low. The value of $1: 1.02, 1.0098, 1.040094, 1.01929212. The high is day 4
(1.040094), the low after it day 5: 1.01929212 ÷ 1.040094 − 1 = **−2%**, from day 4 to day 5.

## Sharpe ratio

Return per unit of risk: `(average daily return − risk-free rate ÷ 252) ÷ daily standard deviation × √252`.
With a 0% rate: 0.5 ÷ 2.380 × 15.87 ≈ **3.33** (a made-up five days; real yearly numbers are far smaller).
The risk-free rate is the 3-month T-bill from FRED. FRED numbers are never saved, so the rate used is written
next to every Sharpe ratio, and when it can't be fetched the page says "at a 0% rate".

## What these numbers don't say

They describe the past. None of them says what happens next, and none is advice.

## The Lab's calculators (quant.py and dashboard/static/calc.js)

The same sums live in both files; `tests/test_calc.py` runs the page's copy in node and checks it gives Python's answers.
They work on numbers the owner types (some start from a company's own filed numbers). None of them is a forecast.

- **Options (Black-Scholes).** d1 = [ln(S/K) + (r − q + σ²/2)T] / (σ√T), d2 = d1 − σ√T.
  Call = S e^(−qT) N(d1) − K e^(−rT) N(d2); put = K e^(−rT) N(−d2) − S e^(−qT) N(−d1). N is the normal curve's area
  to the left (`math.erf` in Python; in JavaScript a power series near zero and a continued fraction further out,
  matching to about 1e-14). Greeks: delta, gamma, vega per volatility point, theta per calendar day, rho per rate point.
  Check: S = K = 100, one year, 5%, 20% gives call 10.4506 and put 5.5735, and call − put = S − K e^(−rT).
- **Discounted cash flow.** Cash grows at g for n years, each year's worth today = cash ÷ (1 + d)^year; after year n
  it grows at g∞ for ever, worth (next year's cash) ÷ (d − g∞) at year n, brought back the same way. Add cash, take
  away long-term debt, divide by diluted shares. Needs d > g∞. Starting cash flow: the last four saved quarters of
  operating cash flow minus capital spending, only when both have the same four quarters in a row.
- **Compound growth.** Each year: value × (1 + r) + the amount added.
- **Real return.** (1 + return) ÷ (1 + inflation) − 1 (not return − inflation). Inflation can start from CPI's change
  over a year, asked from FRED live on the private copy.
- **Value at risk (historical).** Sort the last year's daily returns; at 95% the loss on the day 5% of the way up
  from the worst; expected shortfall is the average of the days worse than that. Needs 100 days.
- **Two holdings.** σ_mix = √(wA²σA² + wB²σB² + 2 wA wB ρ σA σB); below the weighted average whenever ρ < 1.
- **Bond price and duration.** f payments a year, n = years × f of them, each face × coupon ÷ f, the last plus the
  face. Price = Σ cash_t ÷ (1 + y/f)^t. Macaulay duration = Σ (t/f) × pv_t ÷ price (years); modified = Macaulay ÷
  (1 + y/f); convexity = Σ cash_t t(t+1) ÷ (1 + y/f)^(t+2) ÷ (price f²). A move Δy changes the price by about
  price × (−modified Δy + ½ convexity Δy²). Checks: coupon = yield prices at face; a zero-coupon bond's Macaulay
  duration is its years; the estimate for +1 point is within 2 cents of the real change on a 10-year 5% bond.
  "Use today's Treasury yield" reads the saved par curve, straight-line between its two nearest maturities.
- **Yield to maturity.** The y where price(y) equals the price typed, found by bisection over −50%..500% (price always
  falls as y rises), 200 halvings. Current yield = a year's coupons ÷ price.
- **Options payoff.** At expiry: call max(S − K, 0) − premium, put max(K − S, 0) − premium, shares S − price paid;
  × shares, × −1 if sold; summed over the legs on a grid from 0 to twice the highest strike (400 steps). Break-evens
  are where the sum crosses zero (between grid points, by straight line). "Unlimited" when calls and shares bought
  outnumber those sold (or the reverse), so the line keeps going past the grid.
- **Two-company frontier.** two_asset for each weight in 5% steps, with each company's daily returns over the shared
  days scaled to a year (mean × 252, σ × √252). Least-swing weight wA = (σB² − ρσAσB) ÷ (σA² + σB² − 2ρσAσB), kept in 0..1.

## Recession watch (sources/macro.py `standing`)

Each measure's monthly values since 1990 (FRED averages daily and weekly ones into months). The newest month is
placed among them: the share of months at or below it, the lowest, highest and middle month. Like with like: a single
day or week is never ranked against monthly averages. It describes; it doesn't forecast.
