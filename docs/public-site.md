# Publishing the public copy

The owner approved public hosting of the filtered copy on 2026-12-14. It is live at https://gbrunelli17-html.github.io/argus-crawler/ (GitHub Pages, `gh-pages` branch). The private dashboard never goes online.
The dashboard, landing page and credits say “publication date not recorded” for EIA. Its API examples give observation dates, and the calendar lists upcoming releases. Neither tells us when EIA published the source. See the [source audit](source-audit.md).

Nothing runs on a schedule. Review the local build before going live.

```bash
python3 publish.py --build
```

This rebuilds the dashboard offline from saved data. It replaces the ignored `site/` directory with a landing
page from `dashboard/landing.py`, the filtered dashboard in `app/` and source credits in `credits/`.
Keep the whole folder together. The credits include the TradingView notice and the licences for
Lightweight Charts, uPlot and Inter. The dashboard by itself leaves those texts out.

If the public video is available, the build copies it and its optional poster to `media/` as
`argus-promo.mp4` and `argus-promo.jpg`. The gate rejects symlinks, checks text files and compares both
media files byte for byte with the originals in `data/video/`. Review the images and audio separately.
The build compares all nonempty local `.env` values when that file exists.
Use the owner's checkout with those settings for the final check. A match stops publication.

Only when the owner runs the upload or says “go live”, `python3 publish.py --upload --yes` rebuilds and checks
again, then force-replaces `origin/gh-pages` with a single new root commit in a temporary repository.
It does not enable GitHub Pages or change main. See [the audit](source-audit.md) for credits and open questions.

## Dashboard alone

```bash
python3 argus_crawler.py --public
```

This builds `public/index.html` from your saved data (no SEC requests). It's the same dashboard, with these
differences:

| Left out | Why |
| --- | --- |
| FINRA short volume and short interest (charts, findings, company panels) | FINRA's terms allow personal, non-commercial use and don't allow passing the data on |
| The FRED economy box | FRED's numbers are never saved; the box only works with the local server (`--serve`) |
| Licensed prices and headlines, Bank of England data | Private use only |
| Predictions, simulated accounts and price-based research | Local research only |
| Auto-refresh | a public page doesn't run checks |

The public company page has 11 tabs. Price and risk, Short selling and the simulated account stay private.
The public Workspace shows the findings timeline without price controls.

Because FINRA findings are left out, the "several sources lined up" scores are worked out without them, so a few
companies can score lower than on your own copy.

Before saving, the build looks for anything FINRA-specific (links to FINRA's files, the short volume and short
interest labels). If it finds any, it stops and saves nothing. Filings that just *name* FINRA (it regulates
brokers, so Robinhood's risk factors mention it) are fine: that's SEC filing text.

`public/` is git-ignored, so the built page never goes into the repo. `python3 check_public.py` builds it and
checks it again for anything private (a `.env` value, a personal email, a local home directory, FINRA, FRED, the Run
panel). It never uploads or pushes anything.

## Selected sources

See the [source audit](source-audit.md) for the full inventory and the December 14 follow-up.

| Source | On the public page | Reuse notes |
| --- | --- | --- |
| BLS | monthly CPI-U, unemployment, nonfarm payrolls and final-demand PPI on both copies | US public domain |
| Treasury Fiscal Data | daily public debt and Treasury cash balance on both copies | US public domain |
| openFDA | recent drug recall reports on both copies | US public domain |
| USAspending | federal contract obligations by fiscal year for LMT, BA and PLTR on both copies | US public domain |
| SEC EDGAR | filings, numbers, insider trades, quoted lines from filings | [SEC reuse FAQ](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| SEC frames | where each company sits among all large companies | same |
| GDELT | news counts per company, and headline links | Dataset reuse with a citation and a link to gdeltproject.org (the footer has both). The terms don't name the news API specifically, and the headlines and links belong to the news sites they point to |
| FINRA | nothing | personal use only |
| FRED | nothing | live local server only |
