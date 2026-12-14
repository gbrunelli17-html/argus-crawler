# Bot Arena: implementation plan

**2026-12-14.** Implemented on the private dashboard under Research → Live simulated → Arena. Seven bots in `paper/bots/` use the same simulated engine. `paper/arena.py` separates historical runs from live logs. The checklist below is the original plan.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Several simulated trading bots, each a short written rule set, run on the same paper engine with the same fake $100,000. Each one runs on past data (backtest) and live from its start day. A private Arena page shows them racing each other, SPY and a random bot.

**Architecture:**
- `paper/engine.py` takes its settings as an argument instead of reading `paper/strategy.py` directly. Today's paper account stays byte-for-byte the same.
- Each bot is one small file in `paper/bots/`: written rules, settings and a `signals()` function that turns saved findings or prices into orders. Orders are the same dicts `engine.plan_orders` makes today.
- `paper/arena.py` runs every bot (backtest and live), saves under `data/paper/arena/<bot>/` and records each run with `research/runs.py`.
- `site_data` packs a private-only `D.arena`, which the Arena page draws.

**Tech Stack:** Python 3 standard library, existing `timing.py`, `quant.py` and `research/runs.py`, and the existing dashboard JS. No new dependencies.

**Spec:** the design the owner approved on 2026-12-14 ("run with it"). Its points:
- Six to eight simulated bots on one engine and $100k each.
- Two baselines: holding SPY, and a random bot.
- Each bot is backtested, then runs live from its start day, logged before results are known.
- An Arena page with a leaderboard against SPY and random, equity curves racing on one chart, bots as spiders on the web, and a page per bot showing its rules, positions and the finding behind each one.
- Round 2, not in this plan: build your own bot on the page.

## Design decisions (my calls, from the approved design)
- **Long only.** The current strategy is long only, and shorting is listed as the owner's call (`paper/strategy.py`). No bot opens a short. A short-side bot can come later if the owner asks.
- **Rules before results.** Each bot's rules are committed, dated 2026-12-14 with `"results_seen": False`, BEFORE any backtest runs on real data. Changing a rule later needs a dated note and `results_seen: True`, like `paper/strategy.py`. This keeps the bots honest: none is tuned to the past it's tested on.
- **Price-based signals** are public at that day's 16:00 New York close, so they fill at the next open (`timing.earliest_fill`). No bot ever fills before its signal is public.
- **No duplicate of today's paper account.** The "Original" bot IS today's paper strategy. Its live record stays in `data/paper/` (read, never rewritten); only its arena backtest goes in `data/paper/arena/original/`.

### The bots
1. **`original` (Original):** today's `paper/strategy.py` rules unchanged: `insider_cluster` or `first_buy` at medium or higher strength; hold 20 days; stop at −15%.
2. **`first_buyer` (First buyer):** any `first_buy` finding of any strength; hold 60 trading days; stop at −20%.
3. **`shrinking_shares` (Shrinking shares):** a `share_count` finding where the share count FELL (a buyback). Hold 60; stop at −15%. If the finding's saved fields can't show the direction reliably, the bot is dropped and the report says why. Never guess.
4. **`dip_buyer` (Dip buyer):** a `market_extreme` finding for a large one-day FALL. Hold 10; stop at −10%. The same rule applies: if the direction isn't in the saved fields, drop the bot.
5. **`momentum` (Momentum, price only):**
   - On the first trading day of each month, rank the watchlist by return over trading days t−126 to t−21. That skips the last month, the usual momentum convention.
   - The top 5 get orders, held 21 trading days, no stop.
   - A company needs all 126 days saved to be ranked.
6. **`spy_hold` (SPY, baseline):** one order for SPY on the first day, using 100% of cash, held to the end.
7. **`random` (Random, baseline):**
   - It places the same number of orders as `original` makes in the same run.
   - Each order goes to a random watched company on a random trading day, from a seeded generator (`random.Random(20261214)`).
   - Its settings are the same as `original`.

## Global Constraints
- **SIMULATED ONLY** (owner's decision, 2026-12-11): fake money, no brokerage, no real orders, ever.
  - Label it "simulated" everywhere it shows.
  - Write it as "the bot's simulated position", never "buy X".
  - Never in notes, the public copy or the README.
  - Backtest and live are kept apart.
- No fill before the first open after a signal's `public_at` (`timing.earliest_fill`).
- Never make up data. A bot without enough data says so and shows no numbers.
- No buy/sell advice and no cause claims ("the bot's simulated position rose 4%", not "the bot was right").
- Prices are Tiingo "Internal Use Only": `D.arena` exists only when `public` is False. `check_public.py` must fail if arena data leaks into the public copy.
- Standard library only. Simple, commented code; the owner is learning Python.
- Commits: plain messages, no Co-Authored-By line. Never commit to main, never push.

## Review Focus
1. **Today's paper account must not change:**
   - After the engine refactor, `python3 -m paper --backtest` on the same data gives identical trades, equity and summary.
   - Task 1 has a golden test on made-up data; the reviewer also compares real output.
2. **Look-ahead in price bots:** momentum on day t may use closes up to t only, and fills at t+1's open. Task 3 tests that changing any price after t doesn't change the order list.
3. **SPY in the engine:**
   - SPY has no sector in `SECTORS`. A 100% SPY position must not be blocked by the 10% or 25% caps (its settings lift them).
   - Dividends and splits apply to it the same way.
   - Task 2 test.
4. **The random bot must be reproducible:** the same inputs give the same orders across runs and machines. Task 2 test.
5. **A bot with zero orders, or a live bot before its first trading day,** shows "no simulated positions yet", not an error or `NaN`. Tasks 2 and 4.

---

### Task 1: The engine takes settings (Codex A)

**Files:**
- Modify: `paper/engine.py`, `paper/__main__.py` (pass the default settings explicitly).
- Test: `tests/test_paper.py` (add to it), `tests/test_arena_engine.py`.

**Interfaces:**
- **Produces** `engine.Settings`, a small frozen dataclass:
  - fields `start_cash`, `size`, `max_position`, `max_sector`, `hold_days`, `stop` (a float, or `None` for no stop), `commission`, `slippage_bps`, `spread_bps`;
  - `Settings.from_strategy(module) -> Settings` reads today's `paper/strategy.py`;
  - `Settings.replace(**changes) -> Settings`.
- **Produces:**
  - `engine.plan_orders(findings, trading_days, rule_for=S.rule_for)`, unchanged otherwise;
  - `engine.simulate(orders, store, trading_days, start=None, settings=None)`, which uses `settings or Settings.from_strategy(S)` (the old `cash=` argument maps to `start_cash`);
  - `engine.summary(result, settings=None)`.
- **Order dict** (unchanged; bots in Task 3 produce exactly these keys): `id, ticker, sector, rule, side, why, text, link, public_at, fill_day, source`.

- [ ] **Step 1: Write the failing tests:**
  - `test_default_settings_match_strategy`: `Settings.from_strategy(strategy)` equals the module's constants.
  - `test_simulate_same_with_explicit_settings`: on the made-up data already in `tests/test_paper.py`, `simulate(orders, store, days)` and `simulate(..., settings=Settings.from_strategy(strategy))` give equal results.
  - `test_no_stop`: with `stop=None`, a position 50% under its entry is held to `hold_days`.
  - `test_caps_lifted`: with `size=1.0, max_position=1.0, max_sector=1.0`, one order uses all the cash (whole shares) and isn't skipped.
- [ ] **Step 2: Run them to confirm they fail.**
- [ ] **Step 3: Implement.** Replace each `S.<CONSTANT>` read inside `simulate`/`summary` with the settings object. Keep the step comments.
- [ ] **Step 4: Run the full suite.** `python3 -m unittest discover tests`, expected OK.
- [ ] **Step 5: Commit.** "Paper engine: settings passed in (no change to the paper account)".

### Task 2: Bot registry, baselines and the arena runner (Codex A, after Task 1)

**Files:**
- Create:
  - `paper/bots/__init__.py` (registry);
  - `paper/bots/original.py`, `paper/bots/spy_hold.py`, `paper/bots/random_bot.py`;
  - `paper/arena.py`.
- Modify:
  - `paper/__main__.py`: `daily()` also runs `arena.live()`; add `python3 -m paper --arena` (backtest every bot);
  - `argus_crawler.py`: paths `ARENA_DIR = DATA / "paper" / "arena"`;
  - `CLAUDE.md` and `AGENTS.md`: one line each for `paper/bots/`, `paper/arena.py` and the cache folder.
- Test: `tests/test_arena.py`.

**Interfaces:**
- **Each bot module defines:**
  - `BOT = {"id": str, "name": str, "blurb": str, "kind": "findings" | "price" | "baseline", "written": "2026-12-14", "results_seen": False, "rules": [plain-English lines], "settings": {field: value overrides}}`;
  - `signals(findings, store, trading_days) -> list[order]`.
- **The registry:**
  - `paper.bots.ALL -> list[module]`, in display order: original, first_buyer, shrinking_shares, dip_buyer, momentum, spy_hold, random;
  - `paper.bots.get(id) -> module`.
  - Bots from Task 3 register by adding one import line.
- **`arena.backtest(say=print) -> list[summary]`:** for each bot, runs `signals` on live and replayed findings (`event_study.merge`, as `paper backtest` does), simulates, and writes under `data/paper/arena/<id>/backtest/`:
  - `summary.json` (with `"label": "Backtest (simulated, past data)"`, the bot's `rules`, `written`, `results_seen`, and the order count);
  - `trades.jsonl` (each row `"simulated": true`);
  - `equity.jsonl`.

  It calls `runs.preserve` and `runs.record` with kind `arena-backtest-<id>`.
- **`arena.live(now=None, say=print) -> list[summary]`:**
  - Each bot except `original` runs live from its start day. The start day is the first trading day after the bot's first live run, saved once in `data/paper/arena/<id>/live/state.json`. It only acts on findings and prices public after that day.
  - It appends to `trades.jsonl` and `equity.jsonl` (append-only, as `paper live` does) and records with kind `arena-live-<id>`.
  - `original` live is read from today's `data/paper/` files and never written.
- **`arena.payload() -> dict`** for the page, read only from saved files: `{"made", "days": [shared day list], "bots": [{"id", "name", "blurb", "kind", "rules", "written", "results_seen", "backtest": {"summary", "eq": [int dollars aligned to days, null before start], "trades": [newest 60]}, "live": {...same, or null}}], "spy": [SPY total-return index aligned to days]}`.

- [ ] **Step 1: Write the failing tests** (made-up prices and findings):
  - `test_registry_order_and_fields`: every module in `ALL` has every `BOT` key, and `results_seen` is False.
  - `test_original_matches_paper_backtest`: the arena's `original` backtest trades equal `paper --backtest` trades on the same made-up inputs.
  - `test_spy_hold_tracks_spy`: the final equity ÷ start equals SPY's total return over the same days, within the costs and whole-share rounding (assert within 0.5%).
  - `test_random_reproducible`: two runs give identical orders, and the count equals `original`'s.
  - `test_live_starts_after_first_run`: findings public before the start day open nothing.
  - `test_payload_empty_bot`: a bot with no trades gives `trades == []` and equity flat at the start cash, with no error.
- [ ] **Step 2: Run them to confirm they fail.**
- [ ] **Step 3: Implement** to the interfaces above. Write each bot's `rules` in plain words exactly as "The bots" section above states them.
- [ ] **Step 4: Run the full suite.**
- [ ] **Step 5: Commit.** "Bot Arena: registry, Original, SPY and Random bots, arena runner (simulated)". The commit must come BEFORE any run on real data.

### Task 3: The signal bots (Codex B, in parallel with Tasks 1 and 2)

**Files:**
- Create:
  - `paper/bots/first_buyer.py`, `paper/bots/shrinking_shares.py`, `paper/bots/dip_buyer.py`, `paper/bots/momentum.py`;
  - `paper/bots/_orders.py`: `make_order(ticker, sector, rule, why, text, link, public_at, trading_days, source) -> order`, which uses `timing.to_ny` and `timing.earliest_fill` like `engine.plan_orders`.
- Test: `tests/test_bots_signals.py`.
- **Do not edit** `paper/engine.py`, `paper/arena.py` or `paper/bots/__init__.py` (Codex A owns them). Your modules only need the order dict and the `BOT` shape from Task 2's Interfaces.

**Interfaces:**
- **Consumes:** the order dict keys from Task 1, and `BOT` and `signals()` from Task 2.
- **Settings per bot:**
  - `first_buyer`: `{"hold_days": 60, "stop": -0.20}`;
  - `shrinking_shares`: `{"hold_days": 60, "stop": -0.15}`;
  - `dip_buyer`: `{"hold_days": 10, "stop": -0.10}`;
  - `momentum`: `{"hold_days": 21, "stop": None}`.

- [ ] **Step 1: Read the real finding shapes first.**
  - Read `findings/rules.py` for `share_count` and `market_extreme`: which saved fields show the direction (shares fell; a one-day fall)?
  - If no field says it reliably, that bot's `signals()` returns `[]`, and its `BOT["rules"]` first line says: "Not active: saved findings don't say which way the share count moved." Never parse direction out of free text unless the rule writes that text in a fixed form; if it does, quote the line in `rules.py` in a comment.
- [ ] **Step 2: Write the failing tests:**
  - `test_first_buyer_any_strength`: low, medium and high `first_buy` all give orders; other rules give none.
  - `test_shrinking_shares_only_falls`: a fall gives an order and a rise gives none (or the bot is inactive, as Step 1 decided).
  - `test_dip_buyer_only_falls`: the same, for `market_extreme`.
  - `test_momentum_monthly_top5`: on made-up prices for 8 tickers over 300 days, orders fall only on each month's first trading day, five per month, the highest t−126…t−21 returns.
  - `test_momentum_no_lookahead`: changing any close after day t leaves day t's picks unchanged.
  - `test_momentum_needs_full_history`: a ticker missing any day in its window isn't ranked.
  - `test_orders_fill_after_public`: every order's `fill_day` is after its `public_at` day.
- [ ] **Step 3: Run them to confirm they fail.**
- [ ] **Step 4: Implement** the four bots and `_orders.py`.
- [ ] **Step 5: Run the full suite and commit.** "Bot Arena: First buyer, Shrinking shares, Dip buyer, Momentum bots (rules written 2026-12-14, before results)".

### Task 4: Wire the bots in, run them for real, ship the data (Claude, after Tasks 2 and 3)
- [ ] Merge A and B. Add the four imports to `paper/bots/__init__.py`. Run the full suite.
- [ ] Run `python3 -m paper --arena` on a copy of the real data (no `.env`). Show each bot's backtest return against SPY and random as they come out. Write nothing that implies cause.
- [ ] Add `arena.payload()` to `site_data.build` only when `public` is False. Add a `check_public.py` test that fails if `"arena"` reaches the public data. Run `python3 check_public.py`.
- [ ] Commit and report to the owner with the real numbers.

### Task 5: The Arena page (Gemini, after the company-view work and Task 4 merge)
Written as its own brief once `D.arena` exists. It lives under Research → Live simulated as an "Arena" sub-tab. It includes:
- the leaderboard (bot, simulated return, against SPY, against Random, Sharpe, deepest fall, positions);
- equity curves on one chart (uPlot), backtest and live kept on separate charts;
- one spider per bot on the web, lighting the company of its newest simulated position;
- a page per bot: its rules with "written 2026-12-14, before results", its simulated positions, and the finding behind each one, with a link.

Everything is labelled "Simulated". Dark palette only. Private copy only.
