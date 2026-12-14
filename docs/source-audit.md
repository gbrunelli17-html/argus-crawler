# Argus source audit, 2026-12-14

## Publication follow-up, 2026-12-14

Removed the daily volume example, download sizes, row counts, observed coverage and percentile from tracked
text, including the short-interest module header. Rule thresholds and synthetic test cases remain.
Both dashboard footers and source credits now link to the GDELT Project. The distribution is the whole
`site/` directory. Its credits page carries all three vendor licences and the versioned TradingView notice.
The dashboard alone still lacks those licence texts. The public bundle now omits the private account and arena views.

## Original offline snapshot before those changes

## Evidence

Offline rebuild from a separate cache copy, 2,762 filings. `python3 check_public.py` printed `[ARGUS] Checked: nothing private in it (8.3 MB). It stays at public/index.html, on this Mac only.` This tests privacy, not distribution terms.

Private means `dashboard.html`, public means `public/index.html`. Keys below refer to parsed `script#siteData` unless another block is named. Both means the string or key was in each file. I checked page templates and embedded data, without running a browser or live APIs. Credit means what the templates provide when that view is used. OK covers the observed separation and recorded requirements only. Module names default to `sources/*.py`, with quotes from their headers unless otherwise cited. P means `docs/public-site.md:41–49`. A means `AGENTS.md`. No separate credit condition was found where only the displayed source is listed.

| Source and module / use | Repo terms | Private evidence | Public evidence | Credit in the two builds | Verdict |
|---|---|---|---|---|---|
| SEC EDGAR, argus_crawler.py via sec_crawler.py shim, tickers, submissions, addresses, company facts and Form 4 | P “US government data, public” | cos 61, filingsData.rows, trades 54 ticker groups | Same | Both “SEC EDGAR filings” and SEC links | OK |
| SEC sec_documents, filing and exhibit reads | P “quoted lines from filings” under EDGAR | ddData, sec.gov/Archives | Same | Both filing links | OK |
| SEC sec_text, release and risk changes | P “US government data, public” | ddData.AAPL “risk factors” | Same | Both SEC filing links | OK |
| SEC xbrl_series, quarterly facts | P “numbers” under EDGAR | q 61 | q 61 | Both SEC EDGAR | OK |
| SEC frames, company comparisons | P SEC frames “same” | place.co, place.pools | Same | Both “SEC XBRL frames” | OK |
| SEC insider_history, historical insider rules | siteData.sources “Public data” | insiderMonths, first_buy | Same | Both “SEC insider data sets” | OK |
| SEC holdings_13f, fund ownership and issuer CUSIPs | siteData.sources “Public data” | owners 61, fund_count | Same | Both “SEC Form 13F data sets” | OK |
| GDELT news, company coverage | P “with a citation and a link to gdeltproject.org” | stories, “GDELT company news” | Same | Both name it, neither links | PROBLEM |
| GDELT gdelt_topics, topic headlines | “free to use with credit to the GDELT Project”, P link | “GDELT topics”, headline store | Same | Both lack link | PROBLEM |
| Federal Reserve fed_rss, releases and speeches | “public domain” “unless otherwise indicated”, “credited to the Board” | fed.news, federalreserve.gov | Same | Both “Federal Reserve Board: FOMC calendar” and RSS credit | OK |
| Finnhub finnhub_news, company headlines | “strictly for personal use” | finnhub.io links | Zero links or provider names | Private Finnhub, public absent | OK |
| headlines, merged titles and links | A “titles and links only”, upstream conditions | wsData.hl, Finnhub links | wsData.hl, no Finnhub links | Both outlet links, GDELT link missing | PROBLEM |
| findings/news_flags.py, stories near filings | “Finnhub company news on the private page only”, upstream conditions | stories 61 ticker groups, 8k_no_coverage | stories 40, 8k_no_coverage | Both outlet links, same GDELT gap | PROBLEM |
| FINRA shorts, daily off-exchange volume | README “personal, non-commercial use”, P “nothing” | shorts 61, short_volume | Neither key nor “short volume” | Private FINRA, public exclusion text only outside SEC quotes and code | PROBLEM in tracked doc above, pages OK |
| FINRA short_interest, settlement positions | “forbid redistributing the data” | “FINRA short interest”, short_interest | Neither string | Private FINRA only for data | OK |
| Tiingo tiingo_prices, historical bars | A “Internal Use Only” | “Tiingo prices”, wsData.px, priceCoverage 62 | None | Private Tiingo only | OK |
| Finnhub prices, closes | “personal use only” | “Finnhub quotes”, shared wsData.px | Neither | Private Finnhub only | OK |
| FRED macro and server.py, economy, rates, recession, releases | docs/plan-next-stages.md:169–176 “kept in memory only”, notice and terms for others | Live templates only, no saved series | No payload, live calls gated | Private FRED_NOTICE and “FRED API terms of use” link in live views, public unused code | OK |
| EIA eia, oil and gas prices and stocks | “public domain”, credit agency | “Spot prices are daily, stocks weekly” | Same | Both credit EIA and say “publication date not recorded” | Date unavailable |
| EIA grid, electricity demand | “public domain”, credit agency | grid.days, grid.hours | Same | Both credit EIA and say “publication date not recorded” | Date unavailable |
| Treasury treasury, daily yield curves | “the site names no licence”, module cites 17 U.S.C. 105 | rates.curves | Same | Both “U.S. Department of the Treasury, Daily Par Yield Curve Rates” | OK |
| Treasury fiscal_data, debt and cash | P “US public domain” | fiscal.debt, fiscal.tga | Same | Both “Treasury Fiscal Data” | OK |
| BLS bls, inflation and employment | P “US public domain” | bls.meta.CUSR0000SA0 | Same | Both “BLS Public Data” | OK |
| FDA openfda, drug recalls | P “US public domain” | fda.recalls | Same | Both “OpenFDA Enforcement” | OK |
| USAspending usaspending, federal obligations | P “US public domain” | contracts.by_ticker.LMT | Same | Both “USAspending Contracts” | OK |
| CFTC cot, futures positions | “public domain”, requests “appropriate acknowledgement” | pos.markets, pos.weeks | Same | Both “Source: U.S. Commodity Futures Trading Commission” | OK |
| ECB fx, exchange rates | “must be cited as the source”, changes “must be stated explicitly” | fx.rows, fx.eurusd | Same | Both “Source: European Central Bank” and “Calculated” for USD | OK |
| ECB ecb_rates, policy rates | “free reuse, the ECB cited” | cb.ecb | Same | Both “European Central Bank: key interest rates” | OK |
| Wikimedia pageviews, article views | “CC0 1.0 license” | attn.cos.AAPL.v | Same | Both “Wikimedia pageviews”, no mandatory credit recorded | OK |
| Wikidata pageviews, P5531 article matching | Separate licence not recorded in repo | attn.cos.AAPL.article | Same | Both “Wikidata” | OK |
| schedules, Fed meeting dates | Calendar-specific terms not recorded in repo | sched fed 1, fed.fomc | Same | Both “Federal Reserve Board: FOMC calendar” | OK |
| schedules, ECB decisions | Calendar-specific terms not recorded in repo | sched ecb 2, cb.ecbNext | Same | Both “Governing Council's calendar” with ECB | OK |
| schedules, EIA petroleum and gas releases | A and grid “public domain” for EIA data, calendar-specific terms not recorded in repo | sched eia 16 | Same | Both credit EIA and say “publication date not recorded” | Date unavailable |
| schedules, Bank of England MPC and BOE_RATE | “personal, non-commercial use” | sched boe 2, cb.boe, cb.boeNext | All absent | Private Bank Rate credit, public explanatory text only | OK |
| schedules, FINRA release dates | “private copy only” | sched finra 3 | Zero | Private FINRA label only for events | OK |
| predictions.py, logged directions and scoring | A “paper research only” | pred, wsData.pp | Both absent | Private predictions labels, no external credit specified | OK |
| paper/ engine, strategies and summaries | A “simulated research only” | paper, “simulated” | No paper payload | Private simulated labels, public shared templates | OK |
| paper/arena.py and bots, simulated comparisons | A “backtest and live paper kept apart” | arena, “Bot Arena” | No arena payload | Private simulated labels, public shared templates | OK |
| research replay and event study, price-derived results | A “private-only parts” | study, stats, ev, daily | All absent | Private price sources only | OK |
| Inter via dashboard/design.py | vendor/Inter-OFL.txt §2 “copyright notice and this license” | “Inter 4.1”, inline WOFF2 | Same | Both CSS comments point to Inter-OFL.txt, no separate public file | PROBLEM, binary metadata unverified |
| TradingView Lightweight Charts, bundled JS | dashboard/vendor/lightweight-charts-LICENSE §4 “give any other recipients ... a copy of this License” | “TradingView Lightweight Charts™ v4.2.3” | Same | Both copyright headers and default chart logo link (attributionLogo:!0, www.tradingview.com/?utm_medium=lwc-link), no full Apache text | PROBLEM |
| uPlot, bundled JS and CSS | dashboard/vendor/uPlot-LICENSE “this permission notice shall be included” | uPlot, Leon Sorokin | Same | Both copyright headers, neither “Permission is hereby granted” | PROBLEM |
| Natural Earth via tools/us_dots.py and dashboard/static/us-dots.json | A “public-domain state outlines” | map.source | Same | Both “Map: Natural Earth (public domain)”, no mandatory credit recorded | OK |

## Cross-checks

- Parsed wsData, bp-data, findingsData, ddData, cmp-data, filingsData and siteData. The public page has 18 source cards versus 24 private. Its 14 case-insensitive FINRA mentions are filing text, comments, labels or exclusion messages. No FINRA URLs, short metrics or schedule rows surfaced. Public “Bank of England”, “Bot Arena”, “simulated” and “predictions” strings include shared UI code. They do not establish that the underlying records shipped.
- Checked 7,858 Finnhub entries including merged copies identified by headlines.is_finnhub. No saved Finnhub link matched public HTML. Three matching titles (Ford and two Broadcom stories) also occur in GDELT's data/news.json. No Finnhub-only title match. The combined price cache has both providers. The chart arrays do not establish provenance for each point.
- Neither saved page had a FRED observations payload or DGS10 or FEDFUNDS series identifiers. The shared rates.curves is Treasury, bls is BLS and fed.news is RSS. The private notice starts “This product uses the FRED® API”. No live response or visual prominence was tested.
- No public email-shaped address, /Users/ or /home/ path, NOTES_FOLDER, bearer credential or exposed API key found. Three API_KEY occurrences were a FRED placeholder and two EIA setting names. No private settings file was inspected or compared. Pattern checks cannot exclude every possible unlabelled secret.
- README and docs Markdown review found no published account performance or bot results and no ticker-specific FINRA positions. README:273 and docs/plan-next-stages.md:200–202 give a threshold and approximate percentile derived from real observations. Those are aggregate calibration details. The starting balances and sample move in docs/bot-arena-plan.md:5–51 are examples. This check excludes image pixels, historical commits and ignored local reports.

## Gaps in the record — official terms checked 2026-12-14

- [GDELT terms](https://gdeltproject.org/about.html) require “a citation to the GDELT Project and a link to this website” ([The GDELT Project](https://www.gdeltproject.org/)). The dataset terms do not specifically identify the news API or grant rights to third-party articles.
- [Wikidata licensing](https://www.wikidata.org/wiki/Wikidata:Licensing) says structured data “is released into the public domain under Creative Commons Zero.” This covers the identifier matching. [Wikimedia Analytics access policy](https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/documentation/access-policy.html) says “Data provided by the API is available under the CC0 1.0 license”.
- [Treasury interest rates](https://home.treasury.gov/resource-center/data-chart-center/interest-rates) and [site notices](https://home.treasury.gov/legal-notices) — **not checked**, pages inaccessible. [17 USC §105(a)](https://uscode.house.gov/us/usc/119-118/t17/s105/) says “Copyright protection under this title is not available for any work of the United States Government”. This is the basis for government-produced figures, without assuming a Treasury-specific licence or rights to third-party material.
- [SEC webmaster FAQ](https://www.sec.gov/about/webmaster-frequently-asked-questions) says “All Government-created content on sec.gov and EDGAR public filing content are free to access and reuse.” Link excerpts to their original filings. This statement does not establish ownership of every embedded third-party work.
- [TradingView attribution](https://tradingview.github.io/lightweight-charts/docs) calls for the “Attribution notice from the `NOTICE` file” and a link to TradingView. The [v4.2.3 NOTICE](https://raw.githubusercontent.com/tradingview/lightweight-charts/v4.2.3/NOTICE) reads “TradingView Lightweight Charts™” followed by “Copyright (с) 2024 TradingView, Inc. https://www.tradingview.com/”. Keep the bundled 2025 header too. The credits page includes the notice, a working link and Apache 2.0.
- [FOMC calendar](https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm) — [Board disclaimer](https://www.federalreserve.gov/disclaimer.htm) says “Unless otherwise indicated, information on Board's website is in the public domain and may be copied and distributed without permission.” Credit the Board of Governors of the Federal Reserve System.
- [ECB calendar](https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html) — [ECB copyright](https://www.ecb.europa.eu/services/using-our-site/disclaimer/html/index.en.html) says “it must appear accurately and the ECB must be cited as the source.” Identify calculations and changes explicitly.
- EIA [petroleum](https://www.eia.gov/petroleum/supply/weekly/schedule.php) and [gas](https://ir.eia.gov/ngs/schedule.html) schedules link to [Copyrights and Reuse](https://www.eia.gov/about/copyrights_reuse.php). EIA asks for “an acknowledgment, which includes the publication date” and gives “Source: U.S. Energy Information Administration (Oct 2008).” The [API v2 examples](https://www.eia.gov/opendata/documentation.php) show observation periods (`period`) and coverage bounds (`startPeriod`, `endPeriod`). They document no publication or update date for these feeds. The saved data and hand-entered calendars have no verified publication dates. Both dashboards, the landing page and credits now say “publication date not recorded”. A normal refresh will keep that wording. Before using a month and year, verify a publication field against a real response and save it for the relevant source. Never substitute an observation, scheduled release, fetch or build date.
