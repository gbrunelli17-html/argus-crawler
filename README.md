<p align="center">
  <img src="docs/brand/argus-wordmark.svg" width="260" alt="ARGUS">
</p>

# Argus

An SEC filing intelligence watcher, anomaly detector, and local research dashboard for 61 public companies across 11 sectors.

Argus ingests official SEC EDGAR filings (`10-K`, `10-Q`, `8-K`, `Form 4`, `Form 144`, `Schedule 13G/13D`, `Form 13F`, and XBRL company facts) alongside public macroeconomic, energy, FX, positioning, and attention datasets. It evaluates deterministic rules, surfaces unusual changes with exact underlying figures and source links, renders a self-contained offline-capable `dashboard.html`, and exports structured Markdown notes.

Argus reports what happened. It does not give investment advice or claim causation.

---

## Overview

Public companies submit thousands of regulatory filings each year, most of which are routine. Argus continuously monitors a configurable watchlist (`watchlist.txt`), parses both structured SEC APIs and raw filing documents, and flags high-signal events across:

- **Quarterly & Annual Reports (`10-K`, `10-Q`)**: Revenue, net income, margins, cash flow, receivables, debt/cash shifts, share count changes, impairments, and XBRL-to-document verification.
- **Current Reports (`8-K`)**: Earnings releases, leadership changes, material agreements, restatements, and unannounced events.
- **Insider Activity (`Form 4`, `Form 144`)**: Open-market buys/sales, planned sales, cluster trades, and comparisons against 12+ quarters of SEC insider history.
- **Ownership (`Schedule 13G/13D`, `Form 13F`)**: 5%+ beneficial ownership filings and institutional holdings changes.
- **Cross-Source Convergence**: Independent signals aligning around the same company and timeframe.

### Snapshot from Saved Checks

<!-- numbers:start -->
From the checks up to **December 13, 2026**, with 2,747 saved filings from 61 companies (including 561 Form 144s and
311 Schedule 13G / 13D filings):

- **201 findings** stood out: 35 high, 81 medium and 85 low strength.
- In **20 companies**, several independent kinds of source had findings around the same time.
- The crawler has read the actual documents for 1,813 saved filings. In the Form 4s, it checked
  **1,990 trade rows, and every one matched** the shares and price in the SEC's data.
<!-- numbers:end -->

---

## Features

- **Self-Contained Dashboard (`dashboard.html`)**: Hash-routed single-file web application (Markets, Research, Data, Tools, Crawler hubs) with dark/light modes, interactive uPlot charts, pop-out windows, command palette (`⌘K`), and live crawler controls.
- **Deterministic Findings Engine (`findings/`)**: Every finding includes ticker, date, plain-English summary, exact figures, source link, and strength (`low`, `medium`, `high`) with rule attribution. Logged append-only in `data/findings_log.jsonl`.
- **Local Server (`--serve`)**: Binds to `127.0.0.1` only. Provides live FRED macroeconomic data kept strictly in memory (never written to disk), Run controls, watchlist editing, and optional private Tailscale access (`docs/phone.md`).
- **Privacy-Checked Public Build (`--public`, `check_public.py`)**: Strips personal-use-only datasets (FINRA, Finnhub, Tiingo, FRED, paper predictions) and audits the output before saving to `public/index.html`.
- **Read-Only MCP Server (`mcp_server.py`)**: Standard-library stdio Model Context Protocol server exposing saved findings, company histories, insider trades, and filings to AI assistants.
- **Markdown Notes Export (`notes.py`)**: Syncs company and filing summaries between `<!-- crawler:start -->` and `<!-- crawler:end -->` markers without touching user notes outside them.
- **Daily macOS Scheduling (`schedule.py`)**: Installs and manages a `launchd` agent (`com.argus.daily`) for unattended daily checks.
- **Quantitative Research Lab (`quant.py`, `research/`, `paper/`)**: Point-in-time rule replay, frozen-rule event studies, simulated paper trading (`data/paper/`), and offline financial calculators.

---

## Architecture

```text
watchlist.txt ──▶ argus_crawler.py (file-locked, <10 req/s SEC gateway)
                       │
                       ├── sources/      (SEC EDGAR, XBRL, 13F, Treasury, ECB, CFTC, EIA, Wikimedia, GDELT, FINRA*)
                       ├── findings/     (rules, accounting checks, news flags, convergence, alerts, append-only log)
                       ├── page.py + dashboard/  ──▶ dashboard.html (and public/index.html)
                       ├── notes.py              ──▶ Markdown notes
                       ├── server.py             ──▶ http://127.0.0.1:8000 (live FRED in memory + Run panel)
                       └── mcp_server.py         ──▶ stdio MCP interface (read-only)
```

- **Single SEC Gateway**: All SEC requests flow through `argus_crawler.get()` with strict rate limiting (< 10 requests/second), exponential backoff, and `Retry-After` handling.
- **Concurrency Safety**: `check()` acquires `data/crawler.lock` via `fcntl`, preventing overlapping checks from manual runs and scheduled jobs.
- **Fault Isolation**: Every external data source catches its own errors and logs a concise `[ARGUS]` line without aborting the run.

See [docs/how-it-works.md](docs/how-it-works.md) for a detailed walkthrough.

---

## Installation

Requires Python 3.10+ and an internet connection.

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt  # installs requests
```

Optional editable install to put the `argus` command on your `PATH`:

```bash
pip install --no-build-isolation -e .
```

You can also invoke `./argus` or `python3 argus_crawler.py` directly from the repository root.

---

## Configuration

Copy `.env.example` to `.env` (git-ignored) and set your SEC contact header (required by SEC EDGAR):

```ini
ARGUS_SEC_USER_AGENT=Your Name you@example.com
```

Legacy variable names (`SEC_USER_AGENT`, `ALERTS`, `NOTES_FOLDER`) remain fully supported for backward compatibility.

| Variable | Required | Purpose |
| --- | --- | --- |
| `ARGUS_SEC_USER_AGENT` / `SEC_USER_AGENT` | Yes | Name and email sent to SEC EDGAR |
| `ARGUS_ALERTS` / `ALERTS` | No | Set to `off` to disable macOS notifications |
| `ARGUS_NOTES_FOLDER` / `NOTES_FOLDER` | No | Destination folder for Markdown notes (or `off`) |
| `FRED_API_KEY` | No | Live FRED macro data in `--serve` mode (memory only) |
| `EIA_API_KEY` | No | EIA energy prices, inventories, and US grid demand |
| `FINNHUB_API_KEY` | No | Personal-use headlines and daily closes (private only) |
| `TIINGO_API_KEY` | No | Historical daily prices (private only) |
| `WIKIMEDIA_CONTACT` | No | Contact string for higher Wikimedia pageview rate limits |
| `PHONE_HOST` | No | Allowed `.ts.net` hostname for private Tailscale access |

---

## Usage

```bash
# Run one check and open dashboard.html
argus                                     # or: python3 argus_crawler.py

# Serve dashboard locally at http://127.0.0.1:8000 with live FRED data and Run controls
argus --serve                             # or double-click Argus.command on macOS

# Keep checking continuously on an interval
argus --loop
argus --serve --loop

# Rebuild dashboard.html from saved data (offline)
argus --rebuild

# Print findings from saved data (offline)
python3 -m findings

# Build and audit the privacy-filtered public copy (public/index.html)
python3 check_public.py

# Fetch non-SEC datasets (grid, pageviews, Treasury, CFTC COT, ECB FX/rates)
argus --grid-views

# Manage daily macOS launchd schedule (com.argus.daily)
python3 schedule.py install 7:00
python3 schedule.py status
python3 schedule.py remove
```

### MCP Server (Read-Only)

Connect Argus's saved dataset to any MCP-compatible assistant:

```bash
claude mcp add argus -- python3 /full/path/to/mcp_server.py
# Include personal-use FINRA and price tools (private local use only):
claude mcp add argus-private -- python3 /full/path/to/mcp_server.py --private
```

---

## Data Pipeline

| Source | Coverage | Key Required | Public Copy |
| --- | --- | --- | --- |
| SEC EDGAR & XBRL | Filings, company facts, frames, insider datasets, 13F | Contact header | Yes |
| US Treasury | Daily Par Yield Curve (since 2016) | None | Yes |
| ECB Data Portal | Euro FX reference rates & key policy rates | None | Yes |
| CFTC | Weekly Commitments of Traders (8 futures markets) | None | Yes |
| Wikimedia / Wikidata | Daily Wikipedia pageviews via CIK (`P5531`) | Optional contact | Yes |
| Federal Reserve RSS | Press releases & speeches | None | Yes |
| GDELT | News volume & topic headlines | None | Yes |
| EIA | Oil/gas prices, stocks & lower-48 electricity demand | `EIA_API_KEY` | Yes |
| FINRA | Off-exchange short volume & short interest | None | No (personal use) |
| FRED | Macro series, recession watch, release calendar | `FRED_API_KEY` | No (in memory only) |
| Finnhub / Tiingo | Daily closes, headlines & historical prices | API keys | No (private only) |

---

## Project Structure

```text
argus-crawler/
├── argus                      # Executable CLI wrapper
├── argus_crawler.py           # Main crawler, SEC gateway, check loop, CLI entry point
├── sec_crawler.py             # Backward-compatibility shim aliasing argus_crawler
├── Argus.command              # macOS Finder launcher (--serve)
├── pyproject.toml             # Package metadata and `argus` console script
├── .env.example               # Environment variable template
├── page.py                    # Dashboard HTML builder and formatters
├── server.py                  # Local 127.0.0.1 HTTP server (FRED live + Run panel)
├── schedule.py                # macOS launchd daily scheduler (com.argus.daily)
├── mcp_server.py              # Read-only stdio MCP server (stdlib only, auto-refreshing cache)
├── notes.py                   # Markdown notes exporter
├── check_public.py            # Public build generator and privacy auditor
├── readme_numbers.py          # Refreshes README counts from saved data
├── watchlist.txt              # Watched companies grouped by sector
├── dashboard/                 # Dashboard layout, charts, themes, and static assets
├── findings/                  # Rule engine, accounting checks, convergence, alerts, log
├── sources/                   # Data source adapters (SEC, Treasury, ECB, CFTC, EIA, etc.)
├── research/                  # Point-in-time replay and event study scripts
├── paper/                     # Simulated paper trading engine and weekly summaries
├── docs/                      # Architecture docs, quant math, and brand SVGs (docs/brand/)
├── data/                      # Local JSON/JSONL caches (git-ignored)
└── tests/                     # 707 tests, all on made-up data
```

---

## Development

- Keep dependencies minimal (`requests` is the only third-party Python package; `mcp_server.py` and `quant.py` use the Python standard library only).
- Route all SEC requests through `argus_crawler.get()` and hold `data/crawler.lock` for any SEC-fetching entry point.
- Never commit `.env`, `data/`, `logs/`, or `public/`.
- Preserve `<!-- crawler:start -->` and `<!-- crawler:end -->` markers in `notes.py` for existing Markdown notes.

---

## Testing

All tests run offline against synthetic data:

```bash
python3 -m unittest discover tests -v   # run the tests (707 of them, all on made-up data)
```

---

## License

This project is intended for personal research and educational use. Third-party datasets retain their respective official terms (SEC EDGAR, US Treasury, CFTC, and EIA are US government public domain; ECB requires attribution; Wikimedia is CC0; FINRA, Finnhub, Tiingo, and FRED are restricted to personal/non-commercial local use).
