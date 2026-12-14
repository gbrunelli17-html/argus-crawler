# SEC Crawler: the design system

What the site has decided, so every new page holds to it. Values come from `dashboard/static/tokens.css`,
`base.css` and `site.css` (2026-12-13). The longer write-up is `docs/design-system.md`; the study of the reference
site is `docs/design/reference-study.md`. CLAUDE.md's hard rules win over anything here.

## Who and what

- **Who:** one person, the owner, at their own Mac. They open it after the morning check (7:00) or in the evening,
  coffee in hand, to see what the crawler found, then go deeper on one company. They're learning; every number must
  say where it came from.
- **What they do:** see what's new, judge how strong it is, open the company, read the source filing.
- **Feel:** an observatory at night. Quiet, dark, precise; the data is the only light. A spider's web catches
  filings the way a telescope catches stars. Calm, never a trading floor: nothing blinks, nothing shouts "buy".

## Signature

The **web and the starlight spider.** Every hub's picture is a spun orb web; the Live crawl spider (thin glowing
lines, star-point joints, two-part outlined body) walks real filings; the Data page's agents hang over a dotted map;
the home page's strands are kinds of filing with a node per filing. One spider moves at a time (`Web.spider` token).
New pictures should come from this world (silk, dew drops, strands, the night sky), never stock charts or planets.

## Ground and depth

- **Dark (default):** pure black `#000` with a still starfield (460 stars, two faint gray nebulae) and a twinkle
  layer of 36 stars. **Light:** `#f3f4f5`, no sky.
- **Depth: hairlines only.** Content sits straight on the sky: no cards, no shadows, no filled panels. Structure is
  1px rules: `--rule` (white 12% / black 12%) between rows and above panels, `--rule2` (20% / 22%) for emphasis and
  control outlines. Glow (canvas `shadowBlur`, `--glow: 8`; 0 in light mode) is for the web and data points only.
- Inputs are the one place with a fill and an outline (`--card`, `--rule2`, `--r-sm` 8px). Chips are pills (999px).

## Type

- **One family: Inter** (OFL, bundled), `--mono` for code. Body **17px / 1.55**, `#f2f3f3`.
- **Headlines are the design:** `.display` weight 700, tracking −0.04em, line-height .98, **silver** `#bfc3c6`
  (not white). `.d0` 52–124px (home), `.d1` 46–92px (page titles), `.d2` 36–64px (section heads). `h3` 22px/600/silver.
- **Text levels:** `--text` (primary) · `--silver` (headlines) · `--muted` `#a3a8aa` (supporting, captions, labels) ·
  `--faint` `#80858a` (legal, metadata). All pass WCAG AA (tests/test_design_tokens.py).
- **Small capitals for labels and actions:** `.cap` 12px tracked .2em; `.act` 13px tracked .2em followed by a 44px
  line that grows to 64px on hover ("THE CRAWLER ———"). Nav 13px muted; the wordmark 13px tracked .3em.
- **Figures:** a small muted label over the number. KPI: label 11px caps → figure 26px/600 tabular → caption 12px.
  Panel figure 26px/500. Every changing number is `tabular-nums`.

## Colour

Gray does the structure; colour only ever means something.

| Token | Dark | Light | Means |
| --- | --- | --- | --- |
| `--up` / `--up-text` | `#2bb3a3` / `#3cc2b1` | `#00897a` / `#007366` | up, buys, gains |
| `--down` / `--down-text` | `#f0703c` / `#f4865a` | `#c2501f` / `#ba400e` | down, sales, losses |
| `--amber` | `#f0b45a` | `#8f5d00` | a highlight: high strength, the newest, the one picked |
| `--spy` | `#8d9396` | `#78808c` | the index (SPY) in charts: always gray |

- **Teal/orange, never green/red** (colourblind-checked; outside suggestions of green/red are ignored). Colour is
  never alone: every change has a sign (+/−) or a word ("Sale (−)").
- At most **one accent** on a view besides up/down. Silk `--silk` 226 230 238; hubs may tint their web faintly.
- `simulated` badges are amber-outlined; `private` badges are muted outlines.

## Space and layout

- **Scale (px):** 4 · 8 · 12 · 16 · 24 · 40 · 64 · 112 (`--s1`…`--s8`). Nothing off the scale.
- **Page width** 1328px. Rhythm is uneven on purpose: tight inside a group (8–12), 40–64 between sections, full
  screens for home scenes and hubs.
- **Pages:** crumb (14px) → huge title → lede (19px muted, 58ch) → content. Two-column company tabs: charts and
  words left, "Key figures" right. Every block ends with a `.src` line (13px muted, where the numbers came from) and,
  where it matters, `.legal` ("Says what happened. Not investment advice.").
- **Hubs:** the title centred, sub-pages as big words (24–40px/600) placed around one glowing line of real data, with
  a small note saying what the line is; then a plain list below for keyboards and phones.

## Components (reuse, don't reinvent)

- **Rows** (`.rows li`): date · text · strength/number, hairline between. Clickable rows use `data-go`.
- **Key figures** (`.kf`): label/figure pairs in a grid, hairlines. **Panels** (`.pnl`): rule on top, figure, sentence.
- **KPI strip** (`.kpis`): six figures, each with a 12-week bar sparkline; a note says what the bars are.
- **Filters** (`.filters`): plain words with counts, the chosen one underlined; never filled buttons.
- **Strength** (`strength()`): three small bars and the word.
- **Charts:** `lineChart` (SVG, hover readout, optional event lane, year ticks past four years), `spark`, `bars`.
  Index line gray dashed; the company's line the text colour; up/down only for signed values.
- **Search / ⌘K:** a centred palette, results grouped (Ask the crawler, Pages, Companies, Findings), ↑↓ Enter.
- **Ask the crawler:** what it understood comes back as chips before any result; unused words are listed.
- **Missing data:** `missing("…")` says what's missing and why (never a blank, never "0" for "not fetched").

## Dense views (the second reference)

Some views are working surfaces, not stories: the insider tape, the findings heatmap, the coverage table, ⌘K, the
calculators. There the rules tighten: 13–15px text, tabular numbers right-aligned, hairline rows, sticky headers,
everything sortable or filterable, a keyboard path to every control. Still no cards and no colour without meaning.

## Motion

- Webs spin themselves in once (~2.2s), headlines fade in word by word on the home page, the sky twinkles at
  ~24 fps, spiders walk. Nothing else moves.
- **Off when** Settings → Animations is off, the Mac asks for reduced motion, or `?still`: everything is drawn
  finished and spiders stand still (`Web.reduce()`, asked each time). Canvases stop when the tab is hidden.
- Hover: the `.act` line grows (.2s). No bouncing, no count-up numbers, no blinking.

## What's never here

Planets or globes, stock photos, gradients for decoration, filled cards, drop shadows, green/red, live third-party
widgets, buy/sell wording, confidence percentages, the reference sites' names, text or images.
