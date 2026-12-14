"""
server.py: shows the dashboard at http://127.0.0.1:8000 and hands it fresh economy numbers from FRED.

Why a server at all: FRED's numbers may never be saved (the owner's rule, docs/plan-next-stages.md stage H),
so dashboard.html can't contain them. Instead, when the page opens it asks this server, and the server asks
FRED right then. The numbers live in this program's memory only and are gone when you stop it (Ctrl+C).

It also edits watchlist.txt for the page's Watchlist editor (/api/watchlist), and runs the crawler for the page's
Run buttons (/api/run): a check, keep checking, fill in news, rebuild the
page. Each one starts argus_crawler.py as its own program, exactly as if you'd typed the command, so the check's
lock (data/crawler.lock) still means two checks never run at once. What it prints is kept in memory only.

Safety:
  - Only this computer can reach it (127.0.0.1), not others on your Wi-Fi.
  - It serves the dashboard, /api/economy, /api/recession, /api/rates, /api/release-dates (FRED, in memory only) and /api/run. Nothing else in the folder (like .env).
  - The FRED key stays here. The page gets the numbers, never the key.
  - The Run buttons only take requests from this page: another website open in your browser can't press them
    (the request must come from this address, and carry a random token only this page can read).

Started by: python3 argus_crawler.py --serve (or: argus --serve)
"""

import collections
import gzip
import re
import json
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import schedule
import watchlist
from sources import macro

PORTS = range(8000, 8011)   # the first free one is used
HOLD_SECONDS = 600          # keep FRED's answer in memory for 10 minutes, so refreshing the page doesn't re-ask FRED
HOLD_FAILED_SECONDS = 60    # a failed answer is only kept a minute, so it tries again soon

_lock = threading.Lock()     # two page loads at once shouldn't both ask FRED
_held = {}                   # name -> {"at", "data"}: each FRED answer, in memory only (never a file)


def _hold(name, fetch):
    """FRED's answer for `name`, from memory if asked in the last few minutes, otherwise fetched fresh."""
    with _lock:
        held = _held.get(name) or {"at": 0.0, "data": None}
        data, age = held["data"], time.time() - held["at"]
        keep = HOLD_SECONDS if data and data["status"] == "ok" else HOLD_FAILED_SECONDS
        if data is None or age > keep:
            data = fetch()
            _held[name] = {"at": time.time(), "data": data}
        return {**data, "notice": macro.NOTICE, "terms": macro.TERMS}


def economy():
    return _hold("economy", lambda: macro.fetch(say=lambda msg: print(msg)))


def recession():
    """Recession watch: four measures with their history since 1990 (sources/macro.py)."""
    return _hold("recession", lambda: macro.fetch_recession(say=lambda msg: print(msg)))


def rates():
    """The fed funds rate by month and its direction (sources/macro.py), for the rates workflow."""
    return _hold("rates", lambda: macro.fetch_rates(say=lambda msg: print(msg)))


def release_dates():
    """FRED's release calendar for the next eight weeks."""
    from datetime import date, timedelta
    today = date.today()
    return _hold("releases", lambda: macro.fetch_release_dates(today.isoformat(), (today + timedelta(days=56)).isoformat(),
                                                               say=lambda msg: print(msg)))


def sec_full_text_search(query):
    """Live SEC EDGAR Full-Text Search (efts.sec.gov/LATEST/search-index). Read-only, uses SEC_USER_AGENT."""
    q = str(query or "").strip()[:160]
    if not q:
        return {"status": "empty", "hits": []}
    ua = (os.environ.get("ARGUS_SEC_USER_AGENT") or os.environ.get("SEC_USER_AGENT") or "").strip()
    if not ua:
        return {"status": "no_agent", "hits": []}
    try:
        import requests
        r = requests.get("https://efts.sec.gov/LATEST/search-index",
                         params={"q": q, "forms": "10-K,10-Q,8-K,4"},
                         headers={"User-Agent": ua}, timeout=12)
        if r.status_code != 200:
            return {"status": f"http_{r.status_code}", "hits": []}
        hits = []
        for h in ((r.json().get("hits") or {}).get("hits") or [])[:15]:
            s = h.get("_source") or {}
            hits.append({"entity": (s.get("display_names") or [""])[0], "form": s.get("form", ""),
                         "date": s.get("file_date", ""), "adsh": s.get("adsh", ""),
                         "ciks": s.get("ciks") or []})
        return {"status": "ok", "query": q, "hits": hits}
    except Exception as e:
        return {"status": "error", "detail": str(e)[:100], "hits": []}


# ---------------- the Run buttons ----------------

HERE = Path(__file__).resolve().parent
# what each button runs: the same flags you could type yourself (README, "Commands")
JOBS = {
    "check": (["--daily"], "Checking the SEC for new filings"),
    "news": (["--news"], "Filling in news from GDELT (up to an hour)"),
    "newsall": (["--news-all"], "Filling in news for every company (up to 6 hours)"),
    "rebuild": (["--rebuild"], "Rebuilding the page from saved data"),
}


EVERY_CHOICES = {"5", "15", "30", "60"}   # minutes between checks that Settings offers


class Runner:
    """Runs one job at a time and remembers what it printed (in memory only)."""

    def __init__(self, every_minutes):
        self.lock = threading.Lock()
        self.token = secrets.token_urlsafe(24)   # the page reads it from /api/run; other websites can't
        self.every = every_minutes
        self.proc, self.job, self.started = None, None, 0.0
        self.lines = collections.deque(maxlen=300)
        self.last = None          # the last finished job: name, whether it worked, when
        self.done = None          # the process whose result is in self.last
        self.loop_on, self.next_at = False, 0.0
        threading.Thread(target=self._loop, daemon=True).start()

    def busy(self):
        """A job counts as running until its result is written down, not just until its process ends: otherwise a
        status asked in between shows "not running" next to the job before's result."""
        return bool(self.proc) and self.done is not self.proc

    def start(self, job):
        with self.lock:
            if self.busy():
                return False, f"Already running: {JOBS[self.job][1].lower()}."
            flags, _ = JOBS[job]
            self.lines.clear()
            env = {**os.environ, "PYTHONUNBUFFERED": "1"}   # print each line as it happens
            self.proc = subprocess.Popen([sys.executable, str(HERE / "argus_crawler.py"), *flags], cwd=HERE, env=env,
                                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
            self.job, self.started = job, time.time()
            threading.Thread(target=self._read, args=(self.proc, job), daemon=True).start()
            return True, "Started."

    def _read(self, proc, job):
        for line in proc.stdout:
            self.lines.append(line.rstrip())
        code = proc.wait()
        with self.lock:
            self.last = {"job": job, "ok": code == 0, "code": code, "ended": time.time()}
            self.done = proc

    def stop(self):
        with self.lock:
            if not (self.proc and self.proc.poll() is None):
                return False, "Nothing is running."
            # Ctrl+C, like in a terminal: news saves what it has; a check stops without saving that check
            self.proc.send_signal(signal.SIGINT)
            return True, "Stopping."

    def set_loop(self, on, every=None):
        if every is not None:
            self.every = every
        self.loop_on = on
        self.next_at = time.time() if on else 0.0   # turning it on checks right away
        return True, "Keep checking is on." if on else "Keep checking is off."

    def _loop(self):
        while True:
            time.sleep(2)
            if self.loop_on and time.time() >= self.next_at:
                ok, _ = self.start("check")
                # if something else was running, try again shortly; otherwise wait the usual gap
                self.next_at = time.time() + (self.every * 60 if ok else 30)

    def status(self):
        running = self.busy()
        return {"token": self.token, "running": self.job if running else None,
                "label": JOBS[self.job][1] if running else "", "started": self.started if running else None,
                "lines": list(self.lines)[-60:], "last": self.last, "loop": self.loop_on,
                "next_at": self.next_at if self.loop_on else None, "every": self.every, "now": time.time()}


WATCHLIST = HERE / "watchlist.txt"

# The page is about 10 MB of text, which squeezes to about 1 MB. Browsers unpack it by themselves (when they say they
# can, with "Accept-Encoding: gzip"), so it reaches a phone much faster. Squeezing takes a moment, so the squeezed copy
# is kept until the page file changes.
_packed = {"key": None, "body": b""}


def packed_page(dashboard):
    st = dashboard.stat()
    key = (st.st_mtime_ns, st.st_size)
    if _packed["key"] != key:
        _packed["body"], _packed["key"] = gzip.compress(dashboard.read_bytes(), 6), key
    return _packed["body"]


def watchlist_status():
    sectors, names = watchlist.parse(WATCHLIST.read_text(encoding="utf-8"))
    return {"sectors": sectors, "names": names}


def edit_watchlist(action, body, runner):
    """Add or remove one company. Returns (ok, message). The crawler reads the list when a check starts, so a
    change shows up from the next check."""
    if runner.status()["running"]:
        return False, "Wait for the current run to finish, then change the list."
    ticker = str(body.get("ticker", ""))[:12]
    text = WATCHLIST.read_text(encoding="utf-8")
    try:
        if action == "add":
            known = HERE / "data" / "tickers_cache.json"   # the SEC's own ticker list, saved by earlier checks
            if known.exists() and ticker.strip().upper() not in json.loads(known.read_text()):
                return False, f"The SEC's company list has no {ticker.strip().upper()!r}. Check the spelling (share classes use a dash: BRK-B)."
            new = watchlist.add_ticker(text, ticker, str(body.get("sector", ""))[:40], str(body.get("name", ""))[:40])
            done = f"Added {ticker.strip().upper()}. Press Check now to fetch its filings."
        else:
            new = watchlist.remove_ticker(text, ticker)
            done = f"Removed {ticker.strip().upper()}. Its saved filings stay in data/; Rebuild the page to update it."
    except watchlist.WatchlistError as e:
        return False, str(e)[0].upper() + str(e)[1:] + "."
    # write a new file and swap it in, so a check starting at that moment never reads half a file
    tmp = WATCHLIST.with_suffix(".txt.tmp")
    tmp.write_text(new, encoding="utf-8")
    os.replace(tmp, WATCHLIST)
    return True, done


# Your phone, privately (docs/phone.md): Tailscale's "serve" passes the page on to your own devices only, under a
# name like my-mac.tail1234.ts.net. Put that name in .env as PHONE_HOST to let the server answer to it. Only a
# .ts.net name is accepted, so this can't be pointed at an ordinary website address by mistake.
TS_NAME = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)*\.ts\.net")


def phone_host():
    name = os.environ.get("PHONE_HOST", "").strip().lower()
    return name if TS_NAME.fullmatch(name) else None


def schedule_state():
    if sys.platform != "darwin":
        return {"on": False, "unsupported": True}
    try:
        return schedule.state()
    except Exception as e:   # a broken settings file shouldn't break the page
        return {"on": False, "error": str(e)[:200]}


def set_schedule(on, at):
    """The "Check every day" switch: install or remove the Mac's daily job (schedule.py)."""
    if sys.platform != "darwin":
        return False, "The daily check uses macOS's scheduler, so it only works on a Mac."
    if on:
        try:
            hour, minute = schedule.parse_time(at)
        except ValueError:
            return False, "That isn't a time of day (like 7:00)."
    try:
        if on:
            schedule.install(f"{hour}:{minute:02d}")
            return True, f"On: a check every day at {hour}:{minute:02d}, or when the Mac wakes up after that."
        schedule.remove()
        return True, "Off: no more checks by themselves."
    except SystemExit as e:   # schedule.py stops with a plain message when macOS refuses
        return False, str(e)
    except Exception as e:
        return False, f"Couldn't change the schedule: {str(e)[:200]}"


def make_handler(dashboard, port, runner=None):
    """The code that answers each request. dashboard: the path of dashboard.html."""
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    allowed_origins = {f"http://{h}" for h in allowed_hosts}
    phone = phone_host()
    if phone:   # Tailscale serves it over https, on the usual port
        allowed_hosts.add(phone)
        allowed_origins.add(f"https://{phone}")

    class Handler(BaseHTTPRequestHandler):
        def send(self, code, body, kind, packed=False):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            if packed:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Cache-Control", "no-store")   # the browser shouldn't keep a copy either
            self.send_header("Content-Length", str(len(body)))
            try:
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass   # the browser left (a reload, a closed tab) before the answer arrived: nothing to do

        def do_GET(self):
            # a web page from another site can't pretend to be this one (a trick called DNS rebinding)
            if self.headers.get("Host") not in allowed_hosts:
                return self.send(403, b"Forbidden", "text/plain")
            path = self.path.split("?")[0]
            if path in ("/", "/dashboard.html"):
                try:   # read the file fresh each time, so a new check shows up on refresh
                    if "gzip" in self.headers.get("Accept-Encoding", ""):
                        return self.send(200, packed_page(dashboard), "text/html; charset=utf-8", packed=True)
                    return self.send(200, dashboard.read_bytes(), "text/html; charset=utf-8")
                except OSError:
                    return self.send(503, b"[ARGUS] No dashboard yet: run python3 argus_crawler.py once first.", "text/plain")
            if path == "/api/economy":
                return self.send(200, json.dumps(economy()).encode(), "application/json")
            if path == "/api/recession":
                return self.send(200, json.dumps(recession()).encode(), "application/json")
            if path == "/api/rates":
                return self.send(200, json.dumps(rates()).encode(), "application/json")
            if path == "/api/release-dates":
                return self.send(200, json.dumps(release_dates()).encode(), "application/json")
            if path == "/api/sec-search":
                qs = self.path.partition("?")[2]
                params = dict(p.split("=", 1) for p in qs.split("&") if "=" in p)
                from urllib.parse import unquote_plus
                return self.send(200, json.dumps(sec_full_text_search(unquote_plus(params.get("q", "")))).encode(), "application/json")
            if path == "/api/schedule" and runner:
                return self.send(200, json.dumps(schedule_state()).encode(), "application/json")
            if path == "/api/watchlist" and runner:
                return self.send(200, json.dumps(watchlist_status()).encode(), "application/json")
            if path == "/api/run" and runner:
                return self.send(200, json.dumps(runner.status()).encode(), "application/json")
            self.send(404, b"Not found", "text/plain")

        def do_POST(self):
            # the Run buttons: same address, this page's own origin, and the token from /api/run
            if self.headers.get("Host") not in allowed_hosts or runner is None:
                return self.send(403, b"Forbidden", "text/plain")
            if self.headers.get("Origin") not in allowed_origins:
                return self.send(403, b"Forbidden", "text/plain")
            if not secrets.compare_digest(self.headers.get("X-Run-Token", ""), runner.token):
                return self.send(403, b"Forbidden", "text/plain")
            path = self.path.split("?")[0]
            if path in ("/api/schedule/on", "/api/schedule/off"):
                query = dict(p.split("=", 1) for p in self.path.partition("?")[2].split("&") if "=" in p)
                ok, msg = set_schedule(path.endswith("/on"), query.get("at", "7:00").replace("%3A", ":"))
                return self.send(200 if ok else 409, json.dumps({"ok": ok, "message": msg}).encode(), "application/json")
            if path in ("/api/watchlist/add", "/api/watchlist/remove"):
                size = int(self.headers.get("Content-Length") or 0)
                if size > 2000:
                    return self.send(413, b"Too large", "text/plain")
                try:
                    body = json.loads(self.rfile.read(size) or b"{}")
                    assert isinstance(body, dict)
                except (ValueError, AssertionError):
                    return self.send(400, b"Bad request", "text/plain")
                ok, msg = edit_watchlist(path.rsplit("/", 1)[1], body, runner)
                return self.send(200 if ok else 409, json.dumps({"ok": ok, "message": msg}).encode(), "application/json")
            action = path.removeprefix("/api/run/")
            if action in JOBS:
                ok, msg = runner.start(action)
            elif action == "stop":
                ok, msg = runner.stop()
            elif action in ("loop-on", "loop-off"):
                # how often, from Settings: only these choices, so a bad value can't make it check every second
                query = dict(p.split("=", 1) for p in self.path.partition("?")[2].split("&") if "=" in p)
                every = int(query["every"]) if query.get("every") in EVERY_CHOICES else None
                ok, msg = runner.set_loop(action == "loop-on", every)
            else:
                return self.send(404, b"Not found", "text/plain")
            self.send(200 if ok else 409, json.dumps({"ok": ok, "message": msg}).encode(), "application/json")

        def log_message(self, *args):   # don't print a line for every request
            pass

    return Handler


def start(dashboard, every_minutes=5, loop=False):
    """Start the server in the background. Returns its address, like http://127.0.0.1:8000/.
    loop=True: "Keep checking" starts switched on."""
    runner = Runner(every_minutes)
    if loop:
        runner.set_loop(True)
    for port in PORTS:
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(dashboard, port, runner))
        except OSError:   # that port is taken: try the next one
            continue
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{port}/"
    raise SystemExit(f"Ports {PORTS.start}-{PORTS.stop - 1} are all in use; close another server and try again.")
