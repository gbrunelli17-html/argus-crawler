# One company view and two research groups: implementation plan

**2026-12-14.** Implemented. The watchlist folds away, company pages have one row of tabs and old research links redirect. The final public layout has 11 tabs. The checklist below records the original plan.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A company page has one row of tabs instead of tabs inside tabs. The watchlist becomes a slim side list that you can fold away. The five research pages (Study, Backtest, Replay, Paper, Predictions) sit in two clear groups under Research.

**Architecture:**
- A new small script, `dashboard/static/routes.js`, holds the decisions as plain data and pure functions, so node can test them: the tab list, old-address redirects and the research groups.
- `view.py` tags each deep-dive block with the outer tab it now belongs to.
- `site.js` draws those blocks inside the matching outer tab.
- `workspace.py` stops drawing its own inner tab row.
- The research groups are two wrapper pages that show the existing page functions under a sub-tab row.

**Tech Stack:** Python 3 (standard library), plain JavaScript in one self-contained `dashboard.html`, node for the JS tests (`tests/test_ask.py` shows the pattern).

**Spec:** the owner's decisions of 2026-12-14 (below). Background: step 5 of `docs/IMPORTANT-REVIEW.md` ("Unify company navigation and clarify Study/Backtest/Paper/Predictions destinations").

### The owner's decisions (2026-12-14)
1. **Company page: one tab row.**
   - The outer tabs stay. The Workspace's inner tabs fold into the matching outer tabs:
     - Owners goes into Funds.
     - Short data goes into Short selling.
     - Headlines goes into News.
     - Numbers folds into Income and Balance.
   - Filings and Paper (private) become outer tabs.
   - Overview keeps the price chart, indicators, findings rail and key metrics.
2. **Watchlist: a slim side rail you can collapse**, beside the chart on wide screens and hidden on phones. ↑/↓ still step through the companies.
3. **Research: two groups, each one page with sub-tabs.**
   - "Past-data research".
   - "Live simulated" (private only).
   - Old addresses keep working.

### Two choices this plan makes (the owner can change them before the build)
- **"League" is the predictions page.** Its block is "Paper predictions: logged before the result was known". So it goes in **Live simulated** as "Predictions", not under Past-data research. Past-data research therefore holds Event study, Backtest and Replay.
- **Where "Numbers" goes:**
  - "Quarterly trends" goes to Income.
  - "Free cash flow" goes to Balance and cash.
  - "Among all large companies" goes to Against its peers, because it is a peer comparison.

## Global Constraints
- Dark-only Argus palette (`#080B10`); data hues only: buys/up `#2bb3a3`, sales/down `#f0703c`, highlight amber `#fbbf24`, the rest slate. No light mode.
- Don't break the spider animation, document upload, pop-out window, filings list or sector filter.
- Pop-out windows (`settings.py` `blankWindow`) copy only the FIRST `<style>` element, so any new CSS goes in that block.
- Paper is labelled "simulated" wherever it shows and is written as "the strategy's simulated position", never "buy X". Backtest and live paper stay apart. Paper and predictions never appear on the public copy.
- Never make up data: a missing block says it's missing; it never shows sample numbers.
- No buy/sell advice or cause claims in any new wording.
- Simple, commented code (the owner is learning); no framework; the page stays one self-contained file.
- Never name the visual reference sites in code, comments, UI or commits.
- Tests use made-up data only. Commit on the branch with a plain message, no Co-Authored-By line, and never push.

## Review Focus
1. **Old bookmarks:** `#study/20`, `#backtest/60`, `#sim/paper`, `#sim/replay` and `#league` must land on the right group and sub-tab, keep their argument, and not trap the Back button in a redirect loop. Task 1 tests every one.
2. **Public copy:**
   - Paper, Predictions and Short selling must not appear in the tab row or the Research hub.
   - Visiting `#company/NVDA/paper` or `#research/live` must say "private copy only" and show no data.
   - Covered by Task 1 (`companyTabs(false)`) and the Task 5 browser check.
3. **A company with no block for a tab** (no short data, no funds, no filings): the tab still opens and says what's missing instead of being blank. Task 3 test.
4. **Stepping companies on a deep tab:** ↑/↓ or j/k on `#company/NVDA/owners` moves to the next company's same tab, including when the watchlist is collapsed or hidden. Task 4.
5. **Pop-outs:** the "Own window" deep dive and the Filings and Findings pop-outs still show every block, because they ignore the tab tags. Task 5 browser check.

---

### Task 1: `routes.js`: the decisions as testable data

**Files:**
- Create: `dashboard/static/routes.js`
- Modify: `dashboard/design.py` (inline it with web.js, calc.js and ask.js, line ~50)
- Test: `tests/test_routes.py` (node, skipped without node, same pattern as `tests/test_ask.py`)

**Interfaces:**
- Produces: a global `Routes` object, also `module.exports` for node.
- `Routes.companyTabs(isPrivate: boolean) -> Array<[key, label]>`, in this order:
  - `overview` "Overview"
  - `income` "Income"
  - `balance` "Balance and cash"
  - `peers` "Against its peers"
  - `risk` "Price and risk"
  - `insiders` "Insiders"
  - `owners` "Funds"
  - `shorts` "Short selling" (private only)
  - `findings` "Findings"
  - `news` "News"
  - `filings` "Filings"
  - `paper` "Paper (simulated)" (private only)
  - `ahead` "Ahead"
  - `memo` "Memo"
- `Routes.GROUPS`:
  ```js
  {
    past: { title: "Past-data research", private: false,
            subs: [["study", "Event study"], ["backtest", "Backtest"], ["replay", "Replay"]] },
    live: { title: "Live simulated", private: true,
            subs: [["paper", "Paper account"], ["predictions", "Predictions"]] }
  }
  ```
- `Routes.INNER`: which existing page function each sub-tab shows:
  ```js
  { study: "study", backtest: "backtest", replay: "sim/replay", paper: "sim/paper", predictions: "league" }
  ```
  The old page functions keep their `page(...)` registrations under these names.
- `Routes.redirect(hash: string) -> string | null`:
  - `#study` → `#research/past/study`
  - `#study/20` → `#research/past/study/20`
  - `#backtest/60` → `#research/past/backtest/60`
  - `#sim/replay` → `#research/past/replay`
  - `#sim/paper` → `#research/live/paper`
  - `#league` → `#research/live/predictions`
  - Anything else → `null`.

- [ ] **Step 1: Write the failing tests** in `tests/test_routes.py`. Each test loads `routes.js` with `require` in node and checks:
  - `test_company_tabs_private`: the 14 keys, in the order above.
  - `test_company_tabs_public`: the same list without `risk`, `shorts` and `paper` (11 keys).
  - `test_redirects`: every pair in the redirect list above.
  - `test_redirect_ignores_others`: `#company/NVDA`, `#research`, `#research/past/study` and `#lab/dcf` → `null`.
  - `test_groups_cover_inner`: every sub key in `GROUPS` has an `INNER` entry, and `live.private` is true.
- [ ] **Step 2: Run them to confirm they fail.**
  Run: `python3 -m unittest tests.test_routes -v`. Expected: FAIL (the file doesn't exist).
- [ ] **Step 3: Write `routes.js`** with the interfaces above. Use the ask.js header style and the `if (typeof module !== "undefined") module.exports = Routes;` ending. Add it to `design.js()`.
- [ ] **Step 4: Run the tests and confirm they pass**, plus the full suite.
  Run: `python3 -m unittest discover tests`. Expected: OK.
- [ ] **Step 5: Commit.** Message: "routes.js: company tabs, research groups and old-address redirects as data".

### Task 2: Two research groups

**Files:**
- Modify: `dashboard/static/site.js`:
  - the router, `route()`, line ~232;
  - `HUBS.research` and `HUBS.tools`, lines ~258–282;
  - the home `SCENES` research links, line ~320;
  - new `page("research/past", …)` and `page("research/live", …)` near `page("study", …)`, line ~1037.
- Test: `tests/test_site_routes.py` (string checks on `site.js`, like other page tests).

**Interfaces:**
- Consumes: `Routes.GROUPS`, `Routes.INNER` and `Routes.redirect` from Task 1.
- Produces: the routes `#research/past/<sub>/<args…>` and `#research/live/<sub>/<args…>`.

- [ ] **Step 1: Write the failing tests:**
  - `test_router_redirects_old_addresses`: `site.js` calls `Routes.redirect(` inside `route()` and uses `history.replaceState`. That keeps the Back button working.
  - `test_research_hub_lists_groups`: the `research:` hub `subs` contain `#research/past`, and contain `#research/live` only behind `PRIVATE`.
  - `test_tools_hub_has_no_research_pages`: the `tools:` hub `subs` no longer contain `#backtest`, `#sim/paper`, `#sim/replay` or `#league`.
- [ ] **Step 2: Run them to confirm they fail.**
- [ ] **Step 3: Implement.**
  - **Redirects:** at the top of `route()`, if `Routes.redirect(location.hash)` returns a new address, call `history.replaceState(null, "", new)` and go on routing with the new address.
  - **Router:** add `"research"` to the `["lab", "sim", "data"]` sub-path list, so that `#research/past` resolves to `page("research/past")`.
  - **The two wrapper pages:**
    - Each takes `(sub = first key, ...rest)` and draws `head(crumbOf("research", group.title), group.title, lede)`.
    - Then a sub-tab row: `<nav class="tabs qp-tabs" role="tablist">` with links to `#research/<group>/<key>`, the current one `aria-selected="true"`.
    - Then the inner page's output, from `PAGES[Routes.INNER[sub]](...rest)`, without the inner page's own `head(...)`. Give `head` an option to return nothing when it is wrapped, or strip `.page-head` from the inner HTML; pick one and comment why.
    - Pass on `after`, `stop` and `blocks`, falling back to `BLOCKS_OF[inner]`.
    - On the public copy, `research/live` returns `privateOnly("Simulated paper trading and predictions stay on the private copy.")`.
    - The ledes:
      - **past:** "What followed each kind of finding on past data, by rules written down before any result. Historical and hypothetical."
      - **live:** "Simulated only: fake money and paper predictions, logged before the result was known. No real orders, ever."
  - **Hubs:**
    - The Research hub's "Event study" entry becomes ["Past-data research", "#research/past", "Event study, backtest, replay"].
    - Add a private-only entry: ["Live simulated", "#research/live", "Paper account and predictions"].
    - Remove Backtest, Paper account, Replay and League from the Tools hub, and re-space the remaining Tools entries' x/y spots so they don't overlap.
    - Home scene links that pointed to `#study` now point to `#research/past`.
- [ ] **Step 4: Run the tests and confirm they pass**, plus the full suite.
- [ ] **Step 5: Commit.** Message: "Research: Past-data research and Live simulated groups; old addresses redirect".

### Task 3: One tab row on a company page

**Files:**
- Modify: `dashboard/view.py`, `WS_TABS` and `ws_tag()`, lines ~1225–1240. The block tags become outer tab keys.
- Modify: `dashboard/workspace.py`:
  - remove the inner tab row (`#wsTabs`, `#wsPanels`, the inner `TABS`, `panels()`, `showPanel()` and their key handlers, lines ~586–616);
  - the Overview draws only its `overview` blocks under the chart;
  - expose the headlines box as `window.wsHeadlinesHtml(t) -> string`;
  - keep `window.wsPaperBox`.
- Modify: `dashboard/static/site.js`:
  - `const TABS` (line ~653) becomes `Routes.companyTabs(PRIVATE)`;
  - add `wsBlocks(t, key) -> string`;
  - add `filingsTab(t)` and `paperTab(t)`;
  - add the folded blocks to each tab in `page("company", …)`, line ~913.
- Test: `tests/test_view.py` (or the existing deep-dive test file) and `tests/test_workspace.py`.

**Interfaces:**
- **Produces:** `view.WS_TABS` maps headings to outer keys:
  - "Signal timeline" → `overview`
  - "Quarterly trends" → `income`
  - "Free cash flow" → `balance`
  - "Among all large companies" → `peers`
  - "5%+ owners" and "Big funds" → `owners`
  - "Insider" → `insiders`
  - "News" → `news`
  - "Off-exchange" and "Short interest" → `shorts`
  - "Recent filings" → `filings`
  - "Its findings" → `findings`
  - Any other block with "by quarter" in its heading → `income`; anything else → `overview`.
- **Produces:** `wsBlocks(t, key)` in `site.js`. It parses `window.deepDiveHtml(t)` once per company into a `<template>` (cached in a `Map`), and returns the outer HTML of its `[data-ws="<key>"]` blocks wrapped in `<div class="dd-grid">`, or `""` when there are none.
- **Consumes:** `Routes.companyTabs` (Task 1).

- [ ] **Step 1: Write the failing tests:**
  - `test_ws_tag_outer_keys`: feed `ws_tag()` a block for each heading above and assert each one's `data-ws` value.
  - `test_workspace_has_no_inner_tabs`: the workspace HTML and JS contain no `id="wsTabs"`.
  - `test_site_tabs_use_routes`: `site.js` contains `Routes.companyTabs(PRIVATE)`, `function filingsTab` and `function paperTab`.
  - `test_missing_block_says_so`: `site.js` `filingsTab` contains the words "No filings saved".
- [ ] **Step 2: Run them to confirm they fail.**
- [ ] **Step 3: Implement.**
  - **Folded blocks:** each outer tab's body is its existing content followed by `wsBlocks(t, key)`. When a folded block repeats a chart the outer tab already draws, keep both and list the pair in the final report; the owner decides later.
  - **`filingsTab(t)`:** `wsBlocks(t, "filings")`, else `missing("No filings saved for this company yet.")`, plus a link to `#filings` filtered to the company.
  - **`paperTab(t)`:**
    - On the private copy, the result of `wsPaperBox(t, …)`, headed "Paper (simulated)". With no positions it shows `missing("The strategy has no simulated positions in this company.")`.
    - On the public copy, `privateOnly(...)`.
  - **News:** gets `window.wsHeadlinesHtml(t)` after its stories.
  - **Overview:** the area under the chart shows only the `overview` blocks.
  - **The "Own window" deep dive** keeps every block.
- [ ] **Step 4: Run the tests and confirm they pass**, plus the full suite. Run `python3 argus_crawler.py --rebuild` with a copy of `data/` (never `.env`) and open `#company/NVDA/owners` to see the folded blocks.
- [ ] **Step 5: Commit.** Message: "Company page: one tab row; Workspace panels fold into their tabs; Filings and Paper tabs".

### Task 4: Slim watchlist rail

**Files:**
- Modify: `dashboard/workspace.py`:
  - the HTML: a fold button in `.ws-left`, line ~238;
  - the CSS: `.ws-grid` columns at line ~298 and the media queries at lines ~388–389;
  - the JS: the saved `st` (line ~425) gains `list: "open" | "closed"`, and the key handler at line ~482 moves.
- Test: `tests/test_workspace.py`.

**Interfaces:**
- Produces: `#wsListToggle`, a `<button>` with `aria-expanded` and `aria-controls="wsList"`, and the `data-list="open|closed"` attribute on `.ws-grid`.

- [ ] **Step 1: Write the failing tests:**
  - `test_watchlist_toggle_markup`: the HTML has `id="wsListToggle"` with `aria-controls="wsList"`.
  - `test_watchlist_slim_css`: the CSS has `.ws-grid[data-list="closed"]` and a `max-width:740px` rule that hides `.ws-left`.
- [ ] **Step 2: Run them to confirm they fail.**
- [ ] **Step 3: Implement.**
  - **Width:** the open rail is 168px wide (was 252px). Each row shows the ticker and the day's change only; the name moves to the row's `title`.
  - **Closed:** the rail is a 28px strip with just the fold button. The state is saved in `st.list`.
  - **Phones:** under 740px the rail is hidden.
  - **Keys:** ↑/↓ and j/k step companies from a `document` keydown listener whenever focus isn't in a text field and the route is a company page. This replaces the list-only listener, so stepping works while the rail is folded or hidden.
  - **Shared stepping:** j/k on deep tabs already step in `site.js` (line ~2439). Make one handler own each key, so a key press never moves two companies.
  - **Sector filter:** the watchlist still follows the sector filter (`wsFilter`).
- [ ] **Step 4: Run the tests and confirm they pass**, plus the full suite.
- [ ] **Step 5: Commit.** Message: "Workspace: slim watchlist rail that folds away; arrow keys step companies anywhere on a company page".

### Task 5: Check it in the browser, and the docs

**Files:**
- Modify:
  - `CLAUDE.md` and `AGENTS.md`: the company tabs, the two research groups, `routes.js`;
  - `README.md`: the Workspace and Research sections, and the `T` key line;
  - `docs/how-it-works.md` §8, if it names the inner tabs.
- No new code unless the check finds a bug. Fix it in the task that owns the code, with a test.

- [ ] **Step 1: Build old and new from the same data.**
  - Copy `data/` into the worktree; never `.env`.
  - Build both versions with `python3 argus_crawler.py --rebuild`: new on this branch, old from a `git worktree add` of the base commit.
- [ ] **Step 2: In headless Chrome, check:**
  - No console errors and no `undefined` or `NaN` on:
    - `#company/NVDA` and every tab;
    - `#company/AAPL/paper`;
    - `#research/past/study`, `/backtest` and `/replay`;
    - `#research/live/paper` and `/predictions`.
  - Each old address redirects, and Back returns to the page before it.
  - Each folded block's text appears in its new tab. Compare it against the old Workspace panel of the same name.
  - The five things that must not break: spider, upload, pop-out (Filings, Findings, "Own window"), filings list paging, and the sector filter (`[data-blk="filings"] [data-t][data-s]`).
  - The public copy (`python3 check_public.py`, then open `public/index.html`): there are no Paper, Predictions or Short selling tabs; `#research/live` says private only.
  - Keyboard only, from `#company/NVDA/owners`: Tab reaches the tab row; ↑/↓ step companies with the rail open, folded, and at 390px width.
  - Close every browser you start, even on failure.
- [ ] **Step 3: Measure** with `python3 tools/page_weight.py` before and after. A rise of more than 2% must be explained.
- [ ] **Step 4: Update the docs** listed above to match what was built.
- [ ] **Step 5: Run the checks and commit.**
  - Run: `python3 -m unittest discover tests` (expected OK) and `python3 check_public.py` (expected "nothing private in it").
  - Commit message: "Docs: one company view and research groups".
  - Delete the `data/` copies and the old worktree.

---

## Final report (for the implementer)
- **Commits:** each commit's SHA.
- **Tests:** the count.
- **Public copy:** the `check_public` line.
- **Size:** the page size before and after.
- **Browser check:** every route and interaction from Task 5 with its result.
- **Overlaps:** each folded block that repeats an outer tab's chart.
- **Not checked:** anything that couldn't be checked, and why.
