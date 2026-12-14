# Public site: landing page + public dashboard (design)

Decided by the owner on 2026-12-14: **the public copy goes online for anyone; the private dashboard stays on the
owner's Mac.** This replaces the earlier rule that anything hosted is visible only to the owner, for the public copy
only. Nothing goes live until the owner has seen it locally and says "go live".

## Why
Argus is turning out the way the owner wants, and they want a public face for it: a landing page that explains it,
the public promo video, and the public dashboard behind an "Open the dashboard" button.

## Goals
- A landing page in the Argus look (obsidian dark, Inter, teal/orange/amber): the public video, what it watches,
  three real public findings, where the data comes from (every source with its required credit), and what it never
  does (no advice, no predictions, no simulated trading).
- The public dashboard (today's `public/index.html`) served under the landing page.
- A credits/licences page carrying the full licence texts of bundled code and font (Lightweight Charts, uPlot, Inter)
  and every data source's credit.
- One command that builds the site, runs the privacy check, and only then uploads. A failed check never uploads.
- Fix the source audit's problems (`docs/source-audit.md`) before anything goes online.

## Non-goals
- Hosting the private dashboard. It stays on the Mac (`argus --serve`); FINRA, Tiingo, Finnhub, FRED, predictions,
  paper trading and the Bot Arena never leave it.
- Accounts, logins, analytics, cookies, a backend. The public site is static files.

## Anti-goals (a failure even if it works)
- Anything private in the public site, or a credit/licence missing from it.
- Buy/sell wording, forecasts, or "Argus says X will happen".
- Uploading without the privacy check passing, or uploading on a schedule the owner didn't turn on.

## Approaches considered
1. **GitHub Pages from a `gh-pages` branch** of the existing public repo, replaced with one fresh commit per publish
   (no growing history of 8 MB builds). Free, no new account, `gh` is already logged in. **Chosen.**
2. Cloudflare Pages: faster CDN, but needs a new account and token, and caps single files at 25 MiB.
3. Vercel: needs an account; no advantage for static files.

## Shape (builder's choices left open within this)
- Site layout: `/` landing page, `/app/` the public dashboard, `/credits/` licences and sources,
  `/media/argus-promo.mp4` the public cut (web-sized; the owner's copy is in their Movies folder, the build reads it
  from `data/video/` which is git-ignored, and leaves the video out with a note if it's missing).
- Landing page module owned by the front end: `dashboard/landing.py` with
  `write_landing(out_dir, *, counts, findings, sources, video)`; publish code owned by Python:
  `publish.py` (`python3 publish.py --build` builds into `site/` locally; `--upload` also pushes `gh-pages`).
- The daily job does not publish unless the owner turns it on later.

## Work split
- Codex: audit fixes (FINRA example out of docs, GDELT link, licence texts, record official terms for the gaps),
  `publish.py`, docs (CLAUDE.md/AGENTS.md/public-site.md) for the new rule.
- Gemini: `dashboard/landing.py` landing page, and a polish pass on the public dashboard (no empty price boxes or
  price controls where the public copy has no prices).
- Claude: plan, review, tests, browser checks, merge; enabling GitHub Pages only on "go live".
