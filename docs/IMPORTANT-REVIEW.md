# Important: independent engineering and financial research review

Reviewed 2026-12-13 at HEAD `a520875`. Saved at the owner's request for future sessions.

**Read this before expanding the feature list. Reverify findings against current code before acting.**
Another development session was editing during the review. No implementation changes were made by the reviewer.
This file and the pointer in AGENTS.md were added afterward at the owner's request. Recommendations below are
review feedback, not approval to implement every change or replace the owner's product decisions.

## Assessment

Overall: **5.5/10 as a dependable financial research product**. The filing-research foundation, source safeguards,
and visual identity are useful. Feature breadth is advancing faster than financial correctness and integration.
Prioritize an auditable SEC research workspace: finding -> evidence -> company context -> historical evaluation
-> private notes. Matching reference-site page counts is not equivalent to matching research capability.

The owner requested the reference-inspired redesign; the review does not characterize that choice as unauthorized.
The concern is prioritization and quality, particularly more calculators, games, and alternative-data screens while
core research accounting has unresolved defects.

## Evidence and limits

- Inspected repository structure, recent commits, documentation, core data/research/rendering paths, saved-data
  metadata, and uncommitted changes. Parsed 152 Python files; no parse errors.
- Ran 37 focused tests successfully with bytecode writing disabled:
  `python3 -B -m unittest tests.test_quant tests.test_calc tests.test_timing tests.test_paper.PaperTest -v`.
- Ran additional synthetic, in-memory probes described below. These revealed cases the passing tests missed.
- At the end, uncommitted tracked changes were in `quant.py`, `dashboard/static/calc.js`, `paper/engine.py`, and
  `tests/test_calc.py`. `AGENTS.md` and `.codex/` were already untracked.
- Live frontend inspection was blocked: browser automation reported its access host unavailable, and no listener
  appeared on ports 8000-8010. Inspected existing public dark-mode screenshots and an explicitly labeled light-mode
  prototype. Did not verify the current light theme, mobile interactions, keyboard-only chart use, console errors,
  or actual interaction latency. Visual and UX judgments are provisional.
- Reference pages inspected through web browsing: https://andramarkets.com/, its research-map and tools-map pages,
  https://quantpad.ai/ and https://quantpad.ai/data. QuantPad's workspace redirected to signup. Advertised capabilities
  were not independently validated. Neither reference is a standard for mathematical correctness.
- Did not reconcile every saved observation against upstream data or calculate the effect of these defects on saved
  research results. The review verified failure mechanisms, not the magnitude of historical result changes.

## Scores

| Category | /10 | Reason |
| --- | --- | --- |
| Visual design | 6.5 | Coherent type, colors, and identity; oversized headers and an older workspace nested in the new shell. Provisional. |
| Information architecture | 5 | Understandable hubs, but competing Study/Backtest/League/Paper/Replay and comparison destinations. |
| Financial data quality | 5.5 | Good source boundaries; incomplete ongoing corporate-action enrichment and return alignment. |
| Interactive charting | 5.5 | uPlot zoom, ranges, volume, and events; inconsistent custom SVG interactions and cleanup. Provisional. |
| Quantitative analysis | 6 | Conservative timing, replay, overlap removal, and company bootstrap; accounting and reproducibility gaps. |
| Research workflows | 6 | Good evidence and filing context; too many disconnected surfaces. |
| Mathematical correctness | 4.5 | Sound basic formulas; material corporate-action, benchmark, and DCF interpretation issues. |
| Performance and scalability | 4 | Large initial artifact/DOM and chart lifecycle defects; no live latency measurements. |
| Code quality and maintainability | 5.5 | Readable modules and tests; circular coupling, large embedded scripts, multiple rendering systems. |
| User experience | 5.5 | Search and explanations help; nested navigation and uneven chart behavior. Provisional. |
| Originality | 4 | Filing evidence is distinctive; much of the structure and feature selection closely follows references. |

## Findings to reverify, in priority order

### 1. Corporate-action accounting

**Status:** 2026-12-14. Fixed in `423af45`. The simulated account adjusts shares, entry and prior close before trading. Both engines exclude entry-day dividends.

`paper/engine.py`, `simulate()`:

- Dividends are credited to positions remaining after that day's opening and closing operations.
- Synthetic test: a position opened on the dividend day received $49; a position closed that morning received $0.
- For ordinary ex-dividend treatment, entitlement belongs to the prior holder. A purchase on the ex-date does not
  earn that distribution. Confirm provider date semantics and model entitlement separately from payment timing.
- `research/event_study.py`, `window_return()`, adds the entry day's dividend to an open-to-close return. This has
  the same entitlement issue when that field represents the ex-date.
- The committed engine applied splits after trading. The unfinished working-tree fix moved split adjustments before
  exits but left `last_close` on the old share basis. A neutral 1-for-10 reverse split triggered a false 15% stop in
  the synthetic probe. Forward splits can also distort pre-close equity used for sizing other positions.

Check split basis consistently for shares, entry, marks, stops, exits, and sizing. Add independent expected-value
tests for splits on entry/exit days and dividend entitlement on entry/exit days.

Financial reference: [Investor.gov on ex-dividend entitlement](https://www.investor.gov/introduction-investing/investing-basics/glossary/ex-dividend-dates-when-are-you-entitled-stock-and).

### 2. Price enrichment and corrections

**Status:** 2026-12-14. `wanted()` requests enrichment after five non-Tiingo days lack volume. `0144267` keeps revised closes separately.

`sources/tiingo_prices.py`, `wanted()`, and `sources/prices.py`, `merge_day()`:

- After the initial history fill, requests target sufficiently large missing-date gaps. A complete Finnhub week
  does not trigger enrichment for dividends, splits, or volume. Synthetic scheduling probe returned no requests.
- Actual latest saved date had 62 rows and volume in only 22. This confirms incomplete enrichment, not a specific
  missing dividend or split.
- Retaining the first close forever protects past scoring but is not a complete correction policy. Preserve original
  observations and version subsequent corrections. Refresh recent corporate actions and incomplete fields.

### 3. Missing-day statistics

**Status:** 2026-12-14. Dashboard statistics now pass SPY trading days to `daily_returns()` to skip gaps (`0144267`). The calendar remains optional.

`quant.py`, `daily_returns()` and `aligned()`:

- Adjacent saved rows may span missing trading days. A Monday-to-Wednesday 100 -> 121 move became a single 21% daily
  return when Tuesday was missing.
- Alignment by ending date then compares that multi-day stock return with SPY's one-day return. Volatility, beta,
  correlation, Sharpe, and portfolio calculators can be affected.
- Reject mismatched intervals or use a shared trading calendar. Coverage warnings alone do not fix calculations.
  The event study already performs stricter calendar checks.

### 4. DCF model consistency

**Status:** 2026-12-14. Open. The page still defaults missing cash and debt to zero. It gives a cash flow formula without specifying firm versus equity cash flow or the matching discount rate.

`dashboard/static/site.js`, `lab/dcf`, and `quant.py`, `dcf()`:

- Starts with operating cash flow minus capex, discounts it, adds cash, subtracts long-term debt, and divides by
  diluted weighted-average shares. This is not a consistently defined enterprise-value or equity-value model.
- OCF minus capex is not automatically unlevered cash flow; the discount rate is not identified as WACC or cost of
  equity; long-term debt may omit claims; weighted-average diluted shares may differ from valuation-date shares.
- Missing cash/debt defaults to zero even though labeled "not saved". Require an input or withhold the result.
- Define the cash-flow model and matching discount rate before presenting a per-share valuation. Formula parity
  tests cannot validate economic interpretation.

Financial reference: [Damodaran on cash-flow definitions](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/littlebook/cashflows.htm).

### 5. Paper benchmark and summary accounting

**Status:** 2026-12-14. `423af45` includes starting cash in returns and dividends in trade results. SPY total return still starts at the first close, while the simulated account starts with cash.

`paper/engine.py`, `summary()`:

- Portfolio equity receives dividends; SPY comparison uses raw close-to-close prices. Return conventions differ.
- Sharpe/drawdown returns begin at the first saved equity row, omitting starting cash -> first close.
- Closed-trade P&L excludes dividends and is used for the win count.

Use consistent return windows and total-return conventions, include initial equity, and distinguish trade-price
P&L from total economic P&L.

### 6. Reproducibility and append-only state

**Status:** 2026-12-14. `36c0d6e` logs runs and archives replaced results. Replacing a held-out event study now requires `--force-held-out`.

`paper/__main__.py`, `live()`, and `research/event_study.py`, `main()`:

- Live paper reruns the full simulation using current code/data, then appends unseen records. An engine correction
  can change current state while old equity records remain unchanged. Append-only is not sufficient reproducibility.
- `--held-out` can overwrite a prior held-out result. "Run once" is documented but not enforced.
- Version experiment manifests: code, rules, input snapshots, calculation conventions, and output identity. Preserve
  original results and label corrected successor results instead of silently replacing them.

### 7. Frontend cleanup, weight, and duplicate interface models

**Status:** 2026-12-14. `lineChart._cleanups` runs on route changes. After `8f88335` and `cb8c389`, reported sizes were 11.7 MB private and 8.2 MB public. The [company view plan](company-view-plan.md) is implemented. One tab row replaces nested tabs, and Research groups past data separately from live simulations. Public pages omit the price controls (`f480f28`).

`dashboard/static/site.js`, `lineChart()`/`route()`; `dashboard/site.py`; `page.py`; `dashboard/workspace.py`:

- `lineChart()` creates a ResizeObserver and global resize listener without a cleanup return. The global listener
  retains the chart host after route content is replaced. Missing cleanup is verified; live impact was not measured.
- Measured private HTML: 18,307,615 bytes, 3,845,138 gzip bytes, approximately 176,900 HTML start tags.
- Measured public HTML: 12,892,224 bytes, 1,937,365 gzip bytes, approximately 169,727 HTML start tags.
  Tag counts are an approximation of document complexity, not a browser DOM-node measurement.
- Private `siteData` was about 2.42 MB and `wsData` about 4.40 MB.
- Python HTML blocks, embedded legacy JavaScript, JSON-driven routes, uPlot, and SVG charts coexist. The current
  public company screenshot shows outer company tabs plus an inner workspace tab system and company selector.
- Consolidate the company workflow, dispose listeners/observers, and render inactive details on demand while keeping
  the offline export requirement. A framework rewrite is not required to address these problems.

Visual evidence: `docs/images/dashboard.jpg`, `docs/images/company.jpg`. Light prototype only:
`docs/design/screens/direction-4-web-company-CRVO-light.jpg` (explicitly made-up sample data).

### 8. MCP cache freshness

**Status:** 2026-12-14. `Store.load()` checks modification time and file size (`423af45`). `save_json()` replaces cache files atomically (`052f4d2`).

`mcp_server.py`, `Store.load()`:

- Files are cached for the lifetime of the server process without modification-time checking or refresh.
- Assistants may keep seeing old findings after a crawler run. Add safe freshness detection or explicit refresh.
- Also consider atomic replacement for crawler JSON writes, so readers do not encounter partially written files.

## What to preserve

- Honest reporting of negative held-out results, multiple-comparison concerns, and survivorship bias
  (`docs/quant-report.md`, `docs/event-study-rules.md`).
- Shared conservative public-at/next-open timing (`timing.py`).
- Findings with numbers, links, rule explanations, and source grouping (`findings/`).
- Public/private filtering and explicit source restrictions (`check_public.py`, `notes.py`, `dashboard/site_data.py`).
- Current calculator improvements: rejecting unsupported fractional coupon periods and solving payoff segments at
  strike boundaries, with matching Python/JavaScript changes and targeted tests.
- Clear language, local/offline operation, meaningful color semantics, and reduced-motion support.

## Suggested sequence

1. Correct corporate actions and benchmark accounting with independent numerical tests.
2. Repair price enrichment, correction versioning, and shared-interval returns.
3. Fix or narrow DCF; never silently turn missing financial inputs into zero.
4. Make research runs reproducible and preserve corrected-result lineage.
5. Unify company navigation and clarify Study/Backtest/Paper/Predictions destinations.
6. Fix chart lifecycle and reduce initial rendering cost; measure actual browser performance.
7. Refresh MCP caches safely and use atomic data-file replacement.
8. Verify current dark/light/mobile UI before more calculators, games, or data sources.

## Feedback prompt for a future development session

Pause the gap-list feature expansion. Read this dated review and independently reverify its findings against the
current code. Prioritize corporate-action accounting, ex-dividend entitlement, SPY total-return benchmarking,
missing-day return alignment, and DCF cash-flow/discount-rate consistency. Add tests with independently calculated
answers, not just Python/JavaScript parity. Make paper and event-study outputs reproducible with versioned inputs
and calculation rules; preserve old results when correcting them. Then consolidate nested company navigation, fix
chart cleanup, reduce the large initial HTML/DOM footprint, and refresh the MCP file cache. Work one stage at a time,
show actual verification results, and report any effect on existing research conclusions. Do not assume that a
finding from this review is still open without checking it.
