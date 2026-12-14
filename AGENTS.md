# Argus: rules for AI coding sessions

Codex reads this file at the start of every session in this folder. Keep it short and true.

## Important: independent review to revisit
Before planning more features or changing financial calculations, read [docs/IMPORTANT-REVIEW.md](docs/IMPORTANT-REVIEW.md).
It records the independent review from 2026-12-13. Recheck each finding against current code: another session was
actively editing during the review, so the document is a dated snapshot, not a claim that every issue is still open.

## What this is
A Python tool that watches 61 companies (`watchlist.txt`, read by `watchlist.py` into `SECTORS`), reads their SEC filings and outside data,
finds what stands out, shows it on `dashboard.html`, and exports Markdown notes.
- `argus_crawler.py` (with `sec_crawler.py` compat shim, `./argus` CLI, and `Argus.command` launcher): fetching (SEC via `get()`), the main check, the command-line entry points
- `page.py`: formatting and `write_dashboard()` (handed back out as `argus_crawler.write_dashboard`; load it through `argus_crawler`)
- `envfile.py` reads private settings from `.env`. Shell settings take priority.
- `schedule.py`: `install`/`status`/`remove` a daily launchd job (`com.argus.daily`, Mac) that runs `argus_crawler.py --daily` (the check, then the simulated paper step, its weekly summary in `data/paper/weekly/` and a notification); logs in `logs/`
- `server.py`: `--serve`, the local server (127.0.0.1 only) that serves the dashboard and fresh FRED numbers
- `predictions.py`: paper predictions (written RULES table, append-only log, scoring vs "always up" / "repeat the last move");
  shown only by `dashboard/predictions_view.py` on the private page
- `notes.py`: the Markdown notes export (folder from `NOTES_FOLDER` in `.env`); borrows helpers from `sec_crawler.py`
- `findings/`: `rules.py` (filing/insider rules, rarity, `build_findings`), `accounting.py` (quarterly checks),
  `convergence.py` (independent kinds of source lining up; runs last), `alerts.py` (Mac notification for new high findings), `log.py` (append-only findings log; raise `RULE_VERSIONS` when a rule changes), `__main__.py` (`python3 -m findings`)
- `dashboard/site.py` + `site_data.py` + `static/` (`site.js`, `routes.js`, `site.css`, `base.css`, `tokens.css`, `web.js`): the site.
  One self-contained `dashboard.html`, hash-routed: hubs Markets, Research (with two grouped pages: `#research/past`
  for Event study/Backtest/Replay and private `#research/live` for Paper account/Predictions/Arena; old `#study`/`#backtest`/
  `#sim/*`/`#league` addresses redirect via `routes.js`), Data, Tools, Crawler; company pages (`#company/NVDA/risk`)
  with one row of tabs from `Routes.companyTabs` (14 private, 11 public; Filings and private Paper are outer tabs);
  system font in Workspace (SF Pro on Apple devices), Inter elsewhere, dark only. `site_data.build` makes one JSON object the pages draw from;
  private-only parts (Tiingo stats, study, paper, provider names) only go in when `public` is False
- `dashboard/design.py` bundles Inter, the shared styles and the web animation for offline use.
- `dashboard/static/ask.js` uses written rules to filter findings and insider trades from a question on the page.
- Cortex (`#crawler` in `dashboard/static/site.js`) lets you inspect a source or trace one company's findings.
- The sections built before live on as blocks (`.blk[data-blk=...]`) that pages show: `crawler.py` (spider, live crawl,
  Read a document, cards, filings list), `workspace.py` (a company's Overview: slim foldable 168px watchlist rail,
  chart, findings rail, signal timeline; no inner tab row — other deep-dive panels fold into the outer company tabs;
  prices private only), `view.py` (every chart, findings, deep-dives), `settings.py` (Settings drawer, pop-outs, pins,
  folding; localStorage), `tape.py`, `heatmap.py`, `coverage.py`, `compare.py`, `headlines_view.py` (no Finnhub in
  public), `big_picture.py`, `controls.py` (Run panel), `predictions_view.py` (private only), `themes.py` (spider
  colours and the data shades)
- Quant lab (`docs/quant-plan.md`; report in `docs/quant-report.md`, git-ignored): `quant.py` (stats, stdlib only; maths
  in `docs/quant-math.md`), `timing.py` (`public_at`, first open after it; `LookAhead`), `research/replay.py`
  (rules on the past, point in time), `research/event_study.py` (frozen rules: `docs/event-study-rules.md`; held-out
  2026 run once on 2026-12-12), `paper/` (simulated trading: `strategy.py` rules, `engine.py`, `weekly.py`;
  `python3 -m paper [--backtest]`), `findings/news_flags.py` (stories, 8-K without news, news without 8-K)
- `paper/bots/` defines simulated bots. `paper/arena.py` keeps backtests and live logs separate in `data/paper/arena/`.
- `research/rule_test.py` checks how often gross margin falls after inventory growth outpaces revenue growth.
- Lab calculators: maths in `quant.py`, the page's copy in `dashboard/static/calc.js` (`tests/test_calc.py` checks
  they agree via node); pages `#lab`, `#lab/options|dcf|growth|real|var|pair|bond|ytm|payoff|frontier` (frontier private); `#recession` (private, FRED live),
  `#fed` (Fed and rates: Treasury yield curve and spreads, then the Fed); `#workflows` (Research: findings around each 10-Q/10-K, sector outliers,
  insider sales by the fed funds rate's direction: private, FRED live at /api/rates); Coverage cards (`site_data.coverage_cards`);
  the Income tab's split view (revenue alone | with inventory); `#research/past/backtest` (old `#backtest` redirects; private: every kind from the event study at 5/20/60 days beside its
  paper-prediction rule, `predictions.by_rule`); `#games` (Higher or lower from `D.q`, Name the filing from
  `site_data.filing_snippets`; scores in localStorage)
- `mcp_server.py`: stdio MCP server, standard library only, read-only tools over `data/*.json` (findings, company,
  insider trades, filings); never imports `sec_crawler` or reads `.env`; FINRA and prices only with `--private`.
  Speaks MCP 2026-07-28 (no handshake, `_meta` version) and 2025-11-25 and earlier (`initialize`); spec checked 2026-12-13
- `dashboard/landing.py` draws the public home page. `publish.py` assembles `site/` (home, app, credits and optional media),
  checks all text and compares media with the originals before any approved upload to gh-pages. See [source audit](docs/source-audit.md).
- `tools/page_weight.py` reports page sizes before and after gzip and shows which parts take up space.
- `tools/us_dots.py`: run by hand; turns Natural Earth's public-domain state outlines into `dashboard/static/us-dots.json`
  (the Data page's agents map; the one committed JSON). Companies' states: `state`/`city` from the SEC submissions
  business address (`company_info`). One spider moves at a time: `Web.spider` token in `web.js` (Live crawl wins)
- `sources/`: `tiingo_prices.py` (past daily prices, needs `TIINGO_API_KEY`; "Internal Use Only": private page only;
  five years per ticker plus SPY (the benchmark), then gaps; `prices.merge_day` never overwrites a saved day), `sec_documents.py` (reads the actual filing documents; fetches via `sec_crawler.get`), `sec_text.py` (press releases, risk factors, red flags), `xbrl_series.py` (quarterly history),
  `news.py` (GDELT), `shorts.py` (FINRA off-exchange short volume), `short_interest.py` (FINRA short interest, twice a month), `macro.py` (FRED, needs `FRED_API_KEY`; in memory only: the economy box, Recession watch and FRED's release
  calendar, served by `server.py` at /api/economy, /api/recession, /api/rates, /api/release-dates),
  `frames.py` (SEC frames: every large company's revenue and margins, to place the watched ones),
  `insider_history.py` (SEC insider data sets, 12 quarters, watched companies only; history for the insider rules)
  `holdings_13f.py` (SEC Form 13F data sets: big funds' holdings, newest two quarters; CUSIPs from each company's own 13G/13Ds)
  `headlines.py` (one store for all headlines: titles and links only, copies merged), `fed_rss.py` (Fed RSS),
  `gdelt_topics.py` (GDELT oil/gas/economy/world searches), `finnhub_news.py` (needs `FINNHUB_API_KEY`; personal use only,
  never public), `prices.py` (daily closes from Finnhub's quote, same key; a close is saved only after the session ends),
  `eia.py` (oil and gas prices and stocks; needs `EIA_API_KEY`; the key is in EIA's URL, so errors are scrubbed)
  `grid.py` (EIA grid monitor: lower-48 electricity demand, daily since 2019 + 72 hours; `normal` = same weekday, ±3 weeks,
  5 years back; public domain, both copies), `pageviews.py` (Wikipedia views per company, CC0, both copies; articles only
  via Wikidata's SEC CIK property P5531, never guessed; paced for Wikimedia's limits: 10/min unidentified, 200/min with
  `WIKIMEDIA_CONTACT` in `.env`), `treasury.py` (Treasury Daily Par Yield Curve Rates, XML feed, no key, since 2016;
  public domain, both copies; on `#fed`, now "Fed and rates"), `cot.py` (CFTC Commitments of Traders via publicreporting.cftc.gov,
  no key: 8 futures markets by contract code, weekly since 2006, only new weeks after the first fill; public domain, credit
  the CFTC; `#data/positioning`, agent 09), `fx.py` (ECB euro reference rates via data-api.ecb.europa.eu, no key, 29 currencies daily
  since 2016; free reuse with the ECB cited; per-dollar rates are calculated and labelled so; `#fx` on Markets).
  `ecb_rates.py` (the ECB's three key rates, every change since 1999, same portal; both copies).
  `bls.py` (monthly CPI-U, unemployment, nonfarm payrolls and final-demand PPI, optional `BLS_API_KEY` for v2, public domain, both copies).
  `fiscal_data.py` (daily Treasury cash balance and US public debt, no key, public domain, both copies).
  `openfda.py` (recent FDA drug recall reports, no key, public domain, both copies).
  `usaspending.py` (federal contract obligations by fiscal year for LMT, BA and PLTR, no key, public domain, both copies).
  `python3 sec_crawler.py --grid-views` fetches these ten sources from `grid.py` through `usaspending.py` (no SEC)
  `schedules.py` (Fed FOMC, ECB Governing Council, Bank of England MPC, EIA weekly and FINRA short interest dates copied
  from their own calendars, checked 2026-12-12/13; nothing past the last published date; FINRA and Bank of England rows
  (and its hand-copied Bank Rate, `BOE_RATE`) private only: the Bank's site is personal-use and its database blocks bots;
  add new years and rate changes by hand)
- Caches (git-ignored) in `data/`: `filings.json`, `findings.json`, `news.json`, `shorts.json`, `short_interest.json`, `frames.json`,
  `tickers_cache.json`, `insider_history.json`, `replay_findings.json`, `event_study.json`, `runs.jsonl` (append-only), `runs/`, `study/`, `paper/`, `holdings_13f.json`, `headlines.json`, `energy.json`, `grid.json`, `pageviews.json`, `treasury.json`, `cot.json`, `fx.json`, `ecb_rates.json`,
  `bls.json`, `fiscal_data.json`, `openfda.json`, `usaspending.json`, `rule_test_rows.json`, `prices.json`, `predictions_log.jsonl` (append-only), `crawler.lock`, `findings_log.jsonl` (append-only, never rewritten). Paths are set once near the top of `sec_crawler.py`.
The plan and what was checked about each API are in `docs/plan-next-stages.md`.

## How the owner works
- Learning Python: simple code, comment the *why*, and explain what you built in plain words after each stage.
- One stage at a time: run it for real, show the actual output, commit, then stop until told to continue.
- Data-heavy UI: real charts (TradingView Lightweight Charts + uPlot), dark-only Argus obsidian palette (`#080B10`), colorblind-checked data hues (buys/up `#2bb3a3`, sales/down `#f0703c`, highlight amber `#fbbf24`, the rest slate). Internal visual/charting references only (never name them in code, comments, UI, or public docs): **QuantPad**, **DeepCharts**, and **Andra Markets**.

## Hard rules
- Never make up data. If something is missing, leave it out or say it's missing.
- Say what happened, not what to do: no buy/sell advice, no claiming one thing caused another.
- Predictions (owner's decision, 2026-12-08) are paper research only: up / down / "no clear signal" over 1 and 5
  trading days, from simple written rules, logged append-only before the result is known, scored against
  "always up" and "repeat the last move" with the count shown. No buy/sell wording, no confidence % until enough are
  scored, no brokerage or trades. Never in notes, the public copy or the README. FRED never feeds them.
- Paper trading (owner's decision, 2026-12-11, `docs/quant-plan.md`) is simulated research only: fake money in
  `data/paper/`, no brokerage, no real orders, ever. Labelled "simulated" wherever it shows; backtest and live paper
  kept apart. Written as "the strategy's simulated position", never "buy X". Never in notes, the public copy or the
  README; its weekly summary stays in `data/paper/` and the Paper page. No fill before the first open after a
  signal's `public_at`.
- Check each API's current official docs (and a real response) before coding against it.
- Official APIs and public data files only. No scraping sites that block bots, no paywalls/logins, no saving news article text.
- SEC requests go through `get()` in `sec_crawler.py` (under 10 per second, contact from `.env`). `check()` holds
  `data/crawler.lock`, so two checks never run at once; keep any new SEC-fetching entry point behind it.
- One broken source must never crash the crawler: catch, print one line, carry on.
- Don't break the spider animation, document upload, pop-out window, filings list or sector filter.
- Notes: only write between `<!-- crawler:start -->` and `<!-- crawler:end -->` in company notes. Never touch anything outside them.
  Notes are marked `sensitivity: public`: public sources only (`notes.is_private` keeps FINRA-based findings out; no
  Tiingo/Finnhub prices or headlines, no FRED, no predictions). `notes.company_detail` writes the "In depth" part.
- The notes folder is the owner's own: its path lives in `.env` (`NOTES_FOLDER`), never in code, docs or commits.
- Every finding: ticker, date, one plain-English sentence, the actual numbers, a source link, strength low/medium/high with the rule that set it.
- FRED numbers are never saved: no cache file, nothing in findings.json, dashboard.html or notes. Fetched fresh
  by `server.py` when the page is viewed, kept in memory only. Keep FRED's notice on the page; the key never reaches it.
- Insider history is the SEC data sets' last 12 quarters plus every Form 4 since; saved Form 4s (tape, charts) are
  fewer before that. Never describe either as a complete history.
- The PUBLIC copy may be published by `publish.py` (owner's decision 2026-12-14). Upload only after the privacy gate
  passes and only when the owner runs `--upload` or says "go live". The private dashboard never goes online.
- Secrets live in `.env` only (git-ignored). Never put the owner's email or keys in code, commands or commits.

## Commands
- `argus` / `python3 argus_crawler.py` (check once), `argus --loop` (keep checking),
  `argus --serve` (dashboard at http://127.0.0.1:8000 with fresh FRED numbers; add `--loop` to keep checking)
- `python3 -m findings` (print findings from saved data, no internet)
- `argus --public` (public/index.html for a website: no FINRA, no FRED; it refuses to save if FINRA gets in)
- `python3 publish.py --build` (local site), `python3 publish.py --upload --yes` (approved publication only)
- `python3 check_public.py` (builds the public copy and checks it for anything private; never uploads)
- `python3 readme_numbers.py` (refresh the README's "What it found" counts; counts only, never FINRA/FRED values)
- `python3 -m paper` (live paper, simulated), `python3 -m paper --backtest`, `python3 research/event_study.py`
- `python3 -m unittest discover tests -v` (tests use made-up data only)

## Known limits
- GDELT often refuses requests (HTTP 429). News fills in over several checks; never show "not fetched" as "no news".
- Two FINRA numbers, never mixed up: `shorts.py` is daily off-exchange "short volume" (never call it short interest);
  `short_interest.py` is "short interest" (shares sold short on a settlement date). FINRA short interest is for
  personal use only: save only watched rows, and never put its numbers in the README, screenshots or anything public.
