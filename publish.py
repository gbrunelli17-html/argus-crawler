"""Build the public site offline. Only --upload --yes can replace origin/gh-pages."""
import argparse
import filecmp
from html import escape
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

import check_public

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
VIDEO = "media/argus-promo.mp4"
POSTER = "media/argus-promo.jpg"   # first frame people see before pressing play
LICENCES = ("Inter-OFL.txt", "lightweight-charts-LICENSE", "uPlot-LICENSE")
NOTICE = "TradingView Lightweight Charts™\nCopyright (с) 2024 TradingView, Inc. https://www.tradingview.com/"

# Group related feeds by publisher. Keep the same credits on both pages.
def source(name, what, credit, url, licence="US government data"):
    return dict(name=name, what=what, credit=credit, url=url, licence=licence)


SOURCES = [
    source("SEC EDGAR", "Filings, excerpts, XBRL facts and frames, insider transactions and Form 13F holdings",
           "U.S. Securities and Exchange Commission, EDGAR", "https://www.sec.gov/edgar/search/",
           "Public EDGAR filing content is free to access and reuse"),
    source("GDELT", "Company news counts and topic headlines", "The GDELT Project",
           "https://www.gdeltproject.org/", "Credit and link required. Publishers retain rights to their headlines."),
    source("Federal Reserve", "Press releases, speeches and FOMC calendar", "Board of Governors of the Federal Reserve System",
           "https://www.federalreserve.gov/", "Public domain unless otherwise indicated"),
    source("EIA", "Oil and gas prices, stocks, electricity demand and release dates",
           "Source: U.S. Energy Information Administration (EIA)", "https://www.eia.gov/", "Public domain"),
    source("Treasury", "Daily Par Yield Curve Rates", "U.S. Department of the Treasury, Daily Par Yield Curve Rates",
           "https://home.treasury.gov/resource-center/data-chart-center/interest-rates"),
    source("Fiscal Data", "Public debt and Treasury cash balance", "U.S. Department of the Treasury, Fiscal Data",
           "https://fiscaldata.treasury.gov/"),
    source("BLS", "Consumer and producer prices, unemployment and payrolls", "U.S. Bureau of Labor Statistics",
           "https://www.bls.gov/"),
    source("openFDA", "Drug recall enforcement reports", "U.S. Food and Drug Administration, openFDA",
           "https://open.fda.gov/"),
    source("USAspending", "Federal contract obligations", "USAspending.gov", "https://www.usaspending.gov/"),
    source("CFTC", "Commitments of Traders", "Source: U.S. Commodity Futures Trading Commission",
           "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm", "Public domain"),
    source("ECB", "Key rates, meeting dates and euro reference rates. Argus calculates per-dollar rates.",
           "Source: European Central Bank", "https://www.ecb.europa.eu/", "Cite the ECB and identify changes"),
    source("Wikimedia", "Wikipedia article pageviews", "Wikimedia Analytics API",
           "https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/", "CC0 1.0"),
    source("Wikidata", "Article matching by SEC identifier", "Wikidata", "https://www.wikidata.org/", "CC0 1.0"),
    source("Natural Earth", "State outlines converted to dots", "Made with Natural Earth",
           "https://www.naturalearthdata.com/", "Public domain"),
]


def landing_data(page):
    # Use the dashboard's already filtered and rescored findings, never the private cache.
    match = re.search(r'<script[^>]*id="siteData"[^>]*>(.*?)</script>', page, re.S)
    data = json.loads(match[1]) if match else {}
    if data.get("public") is not True or "error" in data:
        raise SystemExit("Stopped: missing or invalid public dashboard data.")
    high = [f for f in data["findings"] if f["s"] == "high"]
    counts = dict(companies=len(data["cos"]), filings=data["filingCount"], findings=len(data["findings"]),
                  high=len(high), sources=len(SOURCES), updated=data["made"])
    # Quotes cut from a filing's text can start mid-word, so the three examples prefer findings that are
    # whole sentences; a quote is used only if there aren't three others.
    high_sorted = [f for f in high if f["rule"] != "red_flag"] + [f for f in high if f["rule"] == "red_flag"]
    first, rest = {}, []
    for f in high_sorted:
        if f["rule"] in first:
            rest.append(f)
        else:
            first[f["rule"]] = f
    examples = [dict(ticker=f["t"], date=f["d"], title=f["title"], text=f["text"],
                     numbers=f["nums"], link=f["link"], strength=f["s"])
                for f in (list(first.values()) + rest)[:3]]
    return counts, examples


def credits(folder):
    folder.mkdir()
    parts = ['<!doctype html><meta charset="utf-8"><title>Argus credits</title>',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<style>body{margin:3rem auto;padding:0 1rem;max-width:76ch;background:#080B10;color:#eef2fa;font:16px/1.6 system-ui}a{color:#2bb3a3}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>',
             '<a href="../">Argus</a> / <a href="../app/">Dashboard</a><h1>Sources and licences</h1>']
    for row in SOURCES:
        parts.append('<h2>{name}</h2><p>{what}</p><a href="{url}">{credit}</a> · {licence}'.format(
            **{k: escape(v) for k, v in row.items()}))
    parts.append(f'<h2>Chart attribution</h2><pre>{NOTICE}</pre><a href="https://www.tradingview.com/">TradingView</a>')
    for name in LICENCES:
        body = (ROOT / "dashboard/vendor" / name).read_text(encoding="utf-8")
        parts.append(f"<h2>{name}</h2><pre>{escape(body, quote=False)}</pre>")
    (folder / "index.html").write_text("\n".join(parts), encoding="utf-8")


def landing(folder, counts, findings, video, poster=None):
    try:
        from dashboard.landing import write_landing
    except ModuleNotFoundError as error:
        if error.name != "dashboard.landing":
            raise
        (folder / "index.html").write_text(
            '<!doctype html><title>Argus</title><h1>Temporary landing page</h1>'
            '<a href="app/">Dashboard</a> · <a href="credits/">Credits</a>', encoding="utf-8")
        print("[ARGUS] Temporary landing page (dashboard.landing missing).")
        return
    write_landing(folder, counts=counts, findings=findings, sources=SOURCES, video=video, poster=poster)


def build():
    check_public.main()
    counts, examples = landing_data(check_public.PAGE.read_text(encoding="utf-8"))
    # Rebuild from scratch so stale assets cannot ride along on the next upload.
    if SITE.exists():
        shutil.rmtree(SITE)
    (SITE / "app").mkdir(parents=True)
    shutil.copyfile(check_public.PAGE, SITE / "app/index.html")
    credits(SITE / "credits")
    video = ROOT / "data/video/argus-promo-public.mp4"
    has_video = video.is_file()
    if has_video:
        (SITE / "media").mkdir()
        shutil.copyfile(video, SITE / VIDEO)
    else:
        print("[ARGUS] Public promo video missing. Building without video.")
    poster = ROOT / "data/video/argus-promo-public.jpg"
    has_poster = has_video and poster.is_file()
    if has_poster:
        shutil.copyfile(poster, SITE / POSTER)
    landing(SITE, counts, examples, VIDEO if has_video else None, POSTER if has_poster else None)


def gate(folder, env_file):
    secrets = check_public.env_values(env_file, all_values=True)
    failures = []
    checked = 0
    for path in folder.rglob("*"):
        relative = path.relative_to(folder)
        if path.is_symlink():
            failures.append(f"{relative}: unexpected symlink")
            continue
        if path.is_dir():
            continue
        # The only binary files allowed are the video and its poster, and each must be byte-for-byte the
        # owner's own copy in data/video/ (so nothing else can ride along unread).
        binaries = {VIDEO: "argus-promo-public.mp4", POSTER: "argus-promo-public.jpg"}
        if relative.as_posix() in binaries:
            original = ROOT / "data/video" / binaries[relative.as_posix()]
            if not original.is_file() or not filecmp.cmp(path, original, shallow=False):
                failures.append(f"{relative}: unexpected media file")
            continue
        body = path.read_text(encoding="utf-8")
        checked += 1
        hits = check_public.problems(body, secrets)
        for term in ("FINRA short", "simulated position", "Bot Arena"):
            if term.lower() in body.lower():
                hits.append(term)
        failures.extend(f"{relative}: {hit}" for hit in hits)
    if failures:
        raise SystemExit("[ARGUS] Stopped before upload.\n" + "\n".join(failures))
    print(f"[ARGUS] Privacy gate passed for {checked} text files.")


def upload(folder):
    # A new repository has no parent commit and cannot change the local branch or index.
    def setting(key):
        return subprocess.check_output(["git", "config", "--get", key], cwd=ROOT, text=True).strip()

    with TemporaryDirectory() as temp:
        checkout = Path(temp) / "publish"
        shutil.copytree(folder, checkout, symlinks=True)
        # Check the exact snapshot being committed before calling git.
        gate(checkout, ROOT / ".env")
        remote = subprocess.check_output(["git", "remote", "get-url", "--push", "origin"],
                                         cwd=ROOT, text=True).strip()
        env = os.environ.copy()
        for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"):
            env.pop(key, None)

        def git(*args):
            subprocess.run(["git", *args], cwd=checkout, check=True, env=env)

        git("init", "-q", "-b", "gh-pages")
        git("add", "-f", "--", ".")
        git("-c", "user.name=" + setting("user.name"), "-c", "user.email=" + setting("user.email"),
            "commit", "-q", "-m", "Publish Argus public site")
        git("push", "--force", remote, "HEAD:refs/heads/gh-pages")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", action="store_true")
    action.add_argument("--upload", action="store_true")
    parser.add_argument("--yes", action="store_true")
    args = parser.parse_args(argv)
    if args.upload and not args.yes:
        parser.error("--upload requires --yes to replace origin/gh-pages")
    build()
    if args.upload:
        upload(SITE)
    else:
        gate(SITE, ROOT / ".env")


if __name__ == "__main__":
    main()
