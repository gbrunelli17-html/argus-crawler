# Gap list: what the two reference sites have that we don't (2026-12-13)

Checked in a browser on 2026-12-13 against our site at `5b20ba2`. Their names stay out of this repo: "the markets
site" (the research site the redesign follows, studied in `reference-study.md`) and "the quant site" (where the
insider tape, heatmap, coverage table and workflows came from). Every row here still has to follow our rules:
real data only, official/free sources, private where a licence says so, no advice.

Effort: S = an evening, M = a stage, L = several stages. "Data" says where the numbers would come from; every
source's docs get checked before any code.

## Already matched
Home scroll story, hubs, Today, Dashboards, Calendar, Companies (web), company pages, Compare, Daily note, Findings
library, Chart of the day, Recession watch (private), Filing reader, the agents map, Risk and correlation, position
size and value at risk, DCF, compound growth, real return, options pricer, two-asset mix, Trade the history (Replay),
Higher or lower, League, Methodology, Sources, search, example workflows, coverage cards, backtest (labelled hypothetical),
an MCP server for AI apps.

## Gaps we can fill with free data

| # | Gap | Theirs | Ours would be | Data | Effort |
| - | --- | --- | --- | --- | --- |
| 1 | **Fed and rates page** | Fed & Rates | the Treasury yield curve (today, a year ago), fed funds, FOMC dates, Fed headlines on one page | Treasury daily par yield curve (public domain, so on the public copy too); FRED live (private) Built 2026-12-13 (`sources/treasury.py`, `#fed`). | done |
| 2 | **Positioning agent** | "Positioning" | who holds oil, gas, Treasury and index futures, as a percentile of its own history | CFTC Commitments of Traders (public); built 2026-12-13 (`sources/cot.py`, `#data/positioning`) | done |
| 3 | **Power agent** | "Power" | US electricity demand now vs normal | EIA grid monitor (EIA-930); built 2026-12-13 (`sources/grid.py`, `#data/power`) | done |
| 4 | **Attention agent** | "Crowd" | daily Wikipedia views per company vs its normal, beside GDELT stories | Wikimedia pageviews; built 2026-12-13 (`sources/pageviews.py`, `#data/attention`) | done |
| 5 | **Heat from orbit agent** | "Orbit" | satellite heat detections near refineries and plants | NASA FIRMS (free key) | M |
| 6 | **More calculators** | 11 in their Lab | bond price and duration, yield to maturity, options payoff diagram, two-asset efficient frontier, a portfolio analyser | the user's own inputs; private prices for the portfolio one; 2026-12-13: bond price and duration, yield to maturity, options payoff, two-company frontier built; the portfolio analyser is left | M |
| 7 | **More games** | 10 simulators | Guess the Fed (real FOMC decisions), Recession call (private, FRED), Lump sum or drip and Panic test (private prices), Name the crash (long index history) | Fed's published decisions; Tiingo (private); a long monthly index series if its terms allow | M |
| 8 | **Every large company** | 3,000 companies | a browsable list of the ~780 large companies we already have from SEC frames (fundamentals only, no prices) | SEC frames (saved already) | M |
| 9 | **FX page** | FX | the euro against the main currencies, daily | ECB reference rates (free, reusable); built 2026-12-13 (`sources/fx.py`, `#fx`) | done |
| 10 | **Central banks beyond the Fed** | Central banks | ECB and Bank of England rates and meeting dates beside the Fed's | ECB data portal, Bank of England database; built 2026-12-13: ECB from its data portal (both copies); Bank of England copied by hand, private only (its database blocks bots, its site is personal-use) | done |
| 11 | **Candlestick chart with volume** | their charts | the candles already existed (company Overview, private); volume bars added 2026-12-13 | Tiingo, saved already | done |
| 12 | **Market history** | Market history | big past falls and recoveries, measured from real data | needs a long index series with usable terms (to check) | M |

## Gaps we can't fill (and why)

| Gap | Why not |
| --- | --- |
| Live quotes, intraday charts, order book, depth, every trade | no free official source; the quant site sells this |
| Futures and options chains | paid exchange data |
| Ships at sea (AIS) | no free official live source |
| Business jets | the open flight network's terms are non-commercial and research-only; possible for personal use only, to check |
| Prediction markets | the markets' own terms need checking first; maybe personal use only |
| An AI agent that builds tools | ours stays rule-based (Ask) and offline; the MCP server covers "use it from an AI app" |
| Sign-in, private leagues, forum, careers, crypto hub | no accounts, nothing online (owner's rule) |
| Five languages | possible, but a lot of text to keep true; low value for one owner |

## Look and feel (from the walk-through)
Their pages are the same black sky and silver type as ours. Differences worth a design pass: each hub has one
glowing object with its own tint (ours is the web on every hub), headlines fade in word by word, and their
company list opens on a 3-D globe of sector clusters. A full design review (dark, light, phone) comes before any of
this.
