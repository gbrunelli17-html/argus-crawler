"""
dashboard/landing.py: the public landing page for Argus (docs/superpowers/specs/2026-12-14-public-site-design.md).

Writes one self-contained index.html that uses Argus's obsidian palette, inlined Inter font and design tokens
(dashboard/design.py), with zero external requests (no CDN, no external fonts, no analytics, no cookies, no tracking).
Every piece of text and every number comes from the inputs passed to write_landing() and is HTML-escaped.
"""
import html
import pathlib

from dashboard import design

FAVICON = (
    "data:image/svg+xml,"
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'>"
    "<rect width='32' height='32' rx='7' fill='%23080b10'/>"
    "<rect x='0.75' y='0.75' width='30.5' height='30.5' rx='6.25' fill='none' stroke='%23252e3b' stroke-width='1.5'/>"
    "<path d='M5 16C8.5 10.2 12.2 8 16 8s7.5 2.2 11 8c-3.5 5.8-7.2 8-11 8s-7.5-2.2-11-8z' fill='none' stroke='%23f1f5f9' stroke-width='1.8' stroke-linejoin='round'/>"
    "<circle cx='16' cy='16' r='4.2' fill='none' stroke='%2300e5b0' stroke-width='1.8'/>"
    "<circle cx='16' cy='16' r='1.8' fill='%2300e5b0'/>"
    "<circle cx='5' cy='16' r='1.4' fill='%2338bdf8'/>"
    "<circle cx='27' cy='16' r='1.4' fill='%2338bdf8'/></svg>"
)

EYE_SVG = (
    '<svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">'
    '<path d="M2.5 12C5.4 7.3 8.6 5.5 12 5.5s6.6 1.8 9.5 6.5c-2.9 4.7-6.1 6.5-9.5 6.5S5.4 16.7 2.5 12z" '
    'fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>'
    '<circle cx="12" cy="12" r="3.4" fill="none" stroke="var(--brand)" stroke-width="1.5"/>'
    '<circle cx="12" cy="12" r="1.4" fill="var(--brand)"/>'
    '<circle cx="2.5" cy="12" r="1.1" fill="var(--brand2)"/>'
    '<circle cx="21.5" cy="12" r="1.1" fill="var(--brand2)"/></svg>'
)

# Subtle decorative web behind the hero: inline SVG so it works offline, with zero JS and zero motion.
HERO_WEB_SVG = (
    '<svg class="lp-web" viewBox="0 0 420 420" aria-hidden="true">'
    '<g fill="none" stroke="rgb(56 189 248 / .13)" stroke-width="1">'
    '<circle cx="210" cy="210" r="46"/><circle cx="210" cy="210" r="92"/>'
    '<circle cx="210" cy="210" r="142"/><circle cx="210" cy="210" r="192"/>'
    '<line x1="210" y1="18" x2="210" y2="402"/><line x1="18" y1="210" x2="402" y2="210"/>'
    '<line x1="74" y1="74" x2="346" y2="346"/><line x1="346" y1="74" x2="74" y2="346"/>'
    '<line x1="136" y1="32" x2="284" y2="388"/><line x1="284" y1="32" x2="136" y2="388"/>'
    '<line x1="32" y1="136" x2="388" y2="284"/><line x1="32" y1="284" x2="388" y2="136"/>'
    '</g>'
    '<circle cx="282" cy="138" r="3.5" fill="#2bb3a3"/>'
    '<circle cx="128" cy="264" r="3.5" fill="#f0703c"/>'
    '<circle cx="296" cy="248" r="4" fill="#fbbf24"/>'
    '</svg>'
)

NEVER_ITEMS = (
    ("No buy or sell advice", "Argus says what appeared in public filings and official data, never what to do."),
    ("No predictions", "No forecasts, price targets or directional calls appear on this site."),
    ("No simulated trading on this site", "Private data feeds and simulated research stay off the public site."),
    ("Never claims one thing caused another", "Events and numbers sit side by side without claiming cause and effect."),
    ("Missing data stays missing", "When a figure is not reported or a source did not answer, it is left out or marked missing."),
)

LANDING_CSS = r"""
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font: 400 16px/1.6 var(--font);
  letter-spacing: .003em;
  font-variant-numeric: tabular-nums;
  -webkit-font-smoothing: antialiased;
  overflow-x: clip;
  background-image:
    radial-gradient(64rem 34rem at 78% -4%, rgb(56 189 248 / .08), transparent 62%),
    radial-gradient(52rem 28rem at 12% 8%, rgb(0 229 176 / .05), transparent 60%);
}
a { color: inherit; }
:focus-visible { outline: 2px solid var(--brand); outline-offset: 3px; border-radius: 3px; }
.skip {
  position: absolute; left: -9999px; top: 0;
  background: var(--brand); color: var(--bg); font-weight: 600;
  padding: 10px 16px; text-decoration: none; z-index: 50;
}
.skip:focus { left: 12px; top: 12px; }
.lp-wrap { max-width: 1180px; margin: 0 auto; padding: 0 var(--s6); }

/* ---------- top bar ---------- */
.lp-top {
  position: sticky; top: 0; z-index: 20;
  background: color-mix(in srgb, var(--bg) 90%, transparent);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--rule);
}
.lp-top .lp-wrap {
  display: flex; align-items: center; justify-content: space-between;
  gap: var(--s5); min-height: 60px; padding-top: 8px; padding-bottom: 8px;
}
.lp-mark {
  display: inline-flex; align-items: center; gap: 10px;
  text-decoration: none; font-size: 13px; font-weight: 600;
  letter-spacing: .28em; text-transform: uppercase; color: var(--text); white-space: nowrap;
}
.lp-mark svg { width: 24px; height: 24px; flex-shrink: 0; }
.lp-nav { display: flex; align-items: center; gap: var(--s5); }
.lp-nav a {
  font-size: 13.5px; color: var(--muted); text-decoration: none;
  padding: 4px 0; transition: color .15s;
}
.lp-nav a:hover { color: var(--text); }
.lp-top-cta {
  display: inline-flex; align-items: center; gap: 8px;
  font-size: 13px; font-weight: 600; text-decoration: none;
  color: var(--bg); background: var(--brand);
  padding: 8px 16px; border-radius: 7px; white-space: nowrap;
  transition: filter .15s;
}
.lp-top-cta:hover { filter: brightness(1.08); }

/* ---------- hero ---------- */
.lp-hero {
  position: relative;
  overflow: hidden;
  padding: 72px 0 64px;
  border-bottom: 1px solid var(--rule);
}
.lp-hero .lp-wrap { position: relative; }
.lp-hero-inner { position: relative; z-index: 2; max-width: 720px; }
.lp-web {
  position: absolute; right: 20px; top: 50%; transform: translateY(-50%);
  width: min(420px, 42vw); height: auto; pointer-events: none; z-index: 1; opacity: .9;
}
.lp-eyebrow {
  display: inline-flex; align-items: center; gap: 10px;
  font-size: 12px; font-weight: 600; letter-spacing: .2em; text-transform: uppercase;
  color: var(--brand2); margin-bottom: var(--s4);
}
.lp-eyebrow svg { width: 22px; height: 22px; color: var(--text); }
.lp-hero h1 {
  margin: 0; font-size: clamp(48px, 7.2vw, 88px); font-weight: 700;
  letter-spacing: -.04em; line-height: .96; color: var(--silver);
}
.lp-lede {
  margin: var(--s5) 0 0; font-size: clamp(18px, 2.2vw, 22px); line-height: 1.48;
  color: var(--muted); max-width: 54ch;
}
.lp-actions {
  display: flex; flex-wrap: wrap; gap: var(--s3); margin-top: var(--s6);
}
.lp-btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 10px;
  padding: 13px 24px; border-radius: 8px; font-size: 15px; font-weight: 600;
  text-decoration: none; border: 1px solid transparent;
  transition: background .15s, border-color .15s, color .15s, filter .15s;
}
.lp-btn-primary { background: var(--brand); color: var(--bg); }
.lp-btn-primary:hover { filter: brightness(1.08); }
.lp-btn-secondary {
  background: var(--surface); color: var(--text); border-color: var(--rule2);
}
.lp-btn-secondary:hover { border-color: var(--brand); color: var(--brand); }

/* ---------- sections ---------- */
.lp-sec { padding: 64px 0; border-bottom: 1px solid var(--rule); scroll-margin-top: 72px; }
.lp-sec-head {
  display: flex; justify-content: space-between; align-items: baseline;
  gap: var(--s4); flex-wrap: wrap; margin-bottom: var(--s5);
}
.lp-sec-head h2 {
  margin: 0; font-size: clamp(28px, 3.6vw, 42px); font-weight: 700;
  letter-spacing: -.03em; line-height: 1.08; color: var(--silver);
}
.lp-sec-sub { margin: 0; font-size: 15px; color: var(--muted); max-width: 56ch; }
.lp-updated {
  font-size: 13px; color: var(--muted);
  border: 1px solid var(--rule); background: var(--surface);
  padding: 4px 10px; border-radius: 999px; white-space: nowrap;
}

/* ---------- video ---------- */
.lp-video-frame {
  border: 1px solid var(--rule2); border-radius: 12px;
  background: var(--surface); overflow: hidden;
  box-shadow: 0 20px 56px rgb(0 0 0 / .45);
}
.lp-video-frame video {
  display: block; width: 100%; max-height: 620px; background: #000;
}

/* ---------- counts ---------- */
.lp-counts {
  display: grid; grid-template-columns: repeat(5, minmax(0, 1fr));
  border-top: 1px solid var(--rule2); border-bottom: 1px solid var(--rule);
  background: var(--surface); border-radius: 10px;
  border: 1px solid var(--rule); overflow: hidden;
}
.lp-stat {
  padding: 22px 20px; border-right: 1px solid var(--rule); min-width: 0;
}
.lp-stat:last-child { border-right: 0; }
.lp-stat-k {
  display: block; font-size: 12px; font-weight: 500;
  letter-spacing: .12em; text-transform: uppercase; color: var(--faint);
}
.lp-stat-v {
  display: block; margin-top: 8px; font-size: clamp(28px, 3.2vw, 38px);
  font-weight: 600; letter-spacing: -.02em; line-height: 1.1; color: var(--text);
}
.lp-stat-v.hi { color: var(--amber); }

/* ---------- findings cards ---------- */
.lp-cards {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--s5);
}
.lp-card {
  display: flex; flex-direction: column; min-width: 0;
  background: var(--surface); border: 1px solid var(--rule);
  border-radius: 10px; padding: 20px;
}
.lp-card.hi { border-top: 2px solid var(--amber); }
.lp-card-top {
  display: flex; align-items: center; justify-content: space-between;
  gap: var(--s2); flex-wrap: wrap; margin-bottom: var(--s3);
}
.lp-card-id { display: inline-flex; align-items: baseline; gap: 10px; }
.lp-ticker {
  font-size: 15px; font-weight: 700; letter-spacing: .04em; color: var(--text);
}
.lp-date { font-size: 13px; color: var(--muted); }
/* Strength mark: 3 bars + word (matches dashboard/static/base.css so colour is never alone) */
.str {
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 12.5px; font-weight: 500; color: var(--muted); white-space: nowrap;
}
.str i { display: inline-flex; gap: 2px; align-items: end; }
.str i::before, .str i b, .str i::after {
  content: ""; width: 3px; display: block; background: var(--rule2);
}
.str i::before { height: 6px; }
.str i b { height: 9px; }
.str i::after { height: 12px; }
.str[data-s=low] i::before,
.str[data-s=medium] i::before,
.str[data-s=medium] i b { background: var(--text); }
.str[data-s=high] { color: var(--amber); }
.str[data-s=high] i::before,
.str[data-s=high] i b,
.str[data-s=high] i::after { background: var(--amber); }

.lp-card h3 {
  margin: 0 0 8px; font-size: 17px; font-weight: 600;
  letter-spacing: -.015em; color: var(--silver);
}
.lp-card-text {
  margin: 0 0 var(--s4); font-size: 14.5px; line-height: 1.55; color: var(--muted);
  overflow-wrap: anywhere;
}
.lp-nums {
  margin: auto 0 var(--s4); padding: var(--s3) 0 0;
  border-top: 1px solid var(--rule);
  display: grid; gap: 6px;
}
.lp-num-row {
  display: flex; justify-content: space-between; align-items: baseline;
  gap: 12px; font-size: 13.5px;
}
.lp-num-row dt { color: var(--faint); min-width: 0; overflow-wrap: anywhere; }
.lp-num-row dd {
  margin: 0; font-weight: 600; color: var(--text); text-align: right;
  white-space: nowrap;
}
.lp-card-foot {
  padding-top: var(--s3); border-top: 1px solid var(--rule);
  font-size: 13.5px;
}
.lp-link {
  color: var(--brand2); text-decoration: none; font-weight: 500;
}
.lp-link:hover { text-decoration: underline; text-underline-offset: 3px; }

/* ---------- sources ---------- */
.lp-sources {
  list-style: none; margin: 0; padding: 0;
  border-top: 1px solid var(--rule);
}
.lp-src-row {
  display: grid; grid-template-columns: minmax(180px, 1fr) minmax(0, 1.4fr) minmax(0, 1.2fr) minmax(150px, 220px);
  gap: var(--s3) var(--s5); align-items: baseline;
  padding: 16px 0; border-bottom: 1px solid var(--rule);
}
.lp-src-name { font-weight: 600; color: var(--text); overflow-wrap: anywhere; }
.lp-src-what { font-size: 14.5px; color: var(--silver); overflow-wrap: anywhere; }
.lp-src-credit { font-size: 13.5px; color: var(--muted); overflow-wrap: anywhere; }
.lp-licence {
  display: inline-block; font-size: 12px; color: var(--muted);
  border: 1px solid var(--rule2); border-radius: 5px;
  padding: 2px 8px; justify-self: end; text-align: right; max-width: 100%;   /* long licence lines wrap in their own column */
}

/* ---------- what it never does ---------- */
.lp-never {
  list-style: none; margin: 0; padding: 0;
  display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--s4) var(--s6);
}
.lp-never li {
  border-top: 1px solid var(--rule); padding-top: var(--s4); min-width: 0;
}
.lp-never strong {
  display: flex; align-items: center; gap: 10px;
  font-size: 16px; font-weight: 600; color: var(--silver); margin-bottom: 6px;
}
.lp-never strong::before {
  content: ""; width: 8px; height: 8px; border-radius: 50%;
  background: var(--down); flex-shrink: 0;
}
.lp-never p { margin: 0; font-size: 14.5px; color: var(--muted); }

/* ---------- closing CTA & footer ---------- */
.lp-close { padding: 56px 0; }
.lp-close-inner {
  display: flex; align-items: center; justify-content: space-between;
  gap: var(--s5); flex-wrap: wrap;
}
.lp-close h2 {
  margin: 0 0 6px; font-size: clamp(24px, 3vw, 34px); font-weight: 700;
  letter-spacing: -.03em; color: var(--silver);
}
.lp-close p { margin: 0; font-size: 15px; color: var(--muted); }
.lp-foot {
  border-top: 1px solid var(--rule); padding: 28px 0 44px;
  font-size: 13.5px; color: var(--muted);
}
.lp-foot .lp-wrap {
  display: flex; justify-content: space-between; align-items: center;
  gap: var(--s4); flex-wrap: wrap;
}
.lp-foot-links { display: flex; gap: var(--s5); flex-wrap: wrap; }
.lp-foot-links a { text-decoration: none; color: var(--muted); }
.lp-foot-links a:hover { color: var(--text); }

@media (max-width: 960px) {
  .lp-nav { display: none; }
  .lp-web { opacity: .45; width: 320px; }
  .lp-counts { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .lp-stat { border-bottom: 1px solid var(--rule); }
  .lp-stat:nth-child(3n) { border-right: 0; }
  .lp-cards { grid-template-columns: minmax(0, 1fr); }
  .lp-src-row { grid-template-columns: minmax(0, 1fr); gap: 6px; }
  .lp-licence { justify-self: start; text-align: left; margin-top: 4px; }
}
@media (max-width: 600px) {
  .lp-wrap { padding: 0 var(--s4); }
  .lp-hero { padding: 48px 0 44px; }
  .lp-web { display: none; }
  .lp-sec { padding: 44px 0; }
  .lp-counts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .lp-stat { padding: 16px 14px; }
  .lp-stat:nth-child(even) { border-right: 0; }
  .lp-stat:last-child { grid-column: 1 / -1; border-right: 0; border-bottom: 0; }
  .lp-never { grid-template-columns: minmax(0, 1fr); }
  .lp-actions { flex-direction: column; align-items: stretch; }
  .lp-btn { width: 100%; }
  .lp-top-cta { padding: 7px 12px; font-size: 12.5px; }
}
@media (prefers-reduced-motion: reduce) {
  html { scroll-behavior: auto; }
  *, *::before, *::after { transition: none !important; animation: none !important; }
}
"""


def _esc(value) -> str:
    """Escape any input text for safe HTML inclusion."""
    return html.escape("" if value is None else str(value), quote=True)


def _fmt_count(value) -> str:
    """Format an integer count with thousands separators, or leave missing values blank."""
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return _esc(value)
    if isinstance(value, int):
        return f"{value:,}"
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return _esc(value)


def _safe_http_url(url) -> str | None:
    """Allow only http(s) links from external source/finding inputs (never javascript: or data:)."""
    if not url:
        return None
    text = str(url).strip()
    if text.startswith(("https://", "http://")):
        return text
    return None


def _safe_media_path(video: str | None) -> str | None:
    """Allow only a relative local media path for the bundled video (never external URLs or schemes)."""
    if not video:
        return None
    text = str(video).strip()
    if not text or "://" in text or text.startswith(("//", "javascript:", "data:")):
        return None
    return text


def _strength_badge(strength: str | None) -> str:
    raw = str(strength or "").strip().lower()
    level = raw if raw in ("high", "medium", "low") else "low"
    label = _esc(raw or "low")
    return f'<span class="str" data-s="{level}"><i><b></b></i>{label}</span>'


def _finding_card(item: dict) -> str:
    strength = str(item.get("strength") or "").strip().lower()
    cls = "lp-card hi" if strength == "high" else "lp-card"
    ticker = _esc(item.get("ticker", ""))
    day = _esc(item.get("date", ""))
    title = _esc(item.get("title", ""))
    text = _esc(item.get("text", ""))
    nums = item.get("numbers") or []
    nums_html = ""
    if nums:
        rows = "".join(
            f'<div class="lp-num-row"><dt>{_esc(pair[0])}</dt><dd>{_esc(pair[1])}</dd></div>'
            for pair in nums
            if isinstance(pair, (list, tuple)) and len(pair) >= 2
        )
        if rows:
            nums_html = f'<dl class="lp-nums">{rows}</dl>'
    href = _safe_http_url(item.get("link"))
    foot = (
        f'<div class="lp-card-foot"><a class="lp-link" href="{_esc(href)}" target="_blank" '
        f'rel="noopener noreferrer">Source filing ↗</a></div>'
        if href else ""
    )
    title_html = f"<h3>{title}</h3>" if title else ""
    return (
        f'<article class="{cls}">'
        f'<div class="lp-card-top">'
        f'<div class="lp-card-id"><span class="lp-ticker">{ticker}</span><time class="lp-date">{day}</time></div>'
        f'{_strength_badge(strength)}'
        f'</div>'
        f'{title_html}'
        f'<p class="lp-card-text">{text}</p>'
        f'{nums_html}'
        f'{foot}'
        f'</article>'
    )


def _source_row(src: dict) -> str:
    name = _esc(src.get("name", ""))
    what = _esc(src.get("what", ""))
    credit = _esc(src.get("credit", ""))
    licence = _esc(src.get("licence", ""))
    href = _safe_http_url(src.get("url"))
    name_html = (
        f'<a class="lp-link" href="{_esc(href)}" target="_blank" rel="noopener noreferrer">{name} ↗</a>'
        if href else name
    )
    licence_html = f'<span class="lp-licence">{licence}</span>' if licence else "<span></span>"
    return (
        f'<li class="lp-src-row">'
        f'<span class="lp-src-name">{name_html}</span>'
        f'<span class="lp-src-what">{what}</span>'
        f'<span class="lp-src-credit">{credit}</span>'
        f'{licence_html}'
        f'</li>'
    )


def _tokens_css() -> str:
    """Read Argus's design tokens so landing colours always match dashboard/static/tokens.css."""
    return design._read(design.STATIC / "tokens.css")


def write_landing(
    out_dir: pathlib.Path,
    *,
    counts: dict,
    findings: list[dict],
    sources: list[dict],
    video: str | None,
    poster: str | None = None,
) -> pathlib.Path:
    """Build the self-contained public landing page at out_dir/index.html and return its path."""
    out_path = pathlib.Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    target = out_path / "index.html"

    counts = counts or {}
    updated = _esc(counts.get("updated", ""))
    companies_txt = _fmt_count(counts.get("companies"))
    hero_line = (
        f"Reads public SEC filings and official data for {companies_txt} companies, and says what stands out."
        if counts.get("companies") not in (None, "")
        else "Reads public SEC filings and official data, and says what stands out."
    )

    video_src = _safe_media_path(video)
    # A still from the video shown before it plays, so the box isn't an empty dark frame.
    poster_src = _safe_media_path(poster) if video_src else None
    poster_attr = f' poster="{_esc(poster_src)}"' if poster_src else ""
    video_section = ""
    if video_src:
        video_section = (
            '\n  <section class="lp-sec" id="overview" aria-labelledby="video-h">'
            '\n    <div class="lp-wrap">'
            '\n      <div class="lp-sec-head">'
            '\n        <div>'
            '\n          <h2 id="video-h">See Argus</h2>'
            '\n          <p class="lp-sec-sub">A short look at the public dashboard, built from saved SEC filings and official data.</p>'
            '\n        </div>'
            '\n      </div>'
            '\n      <div class="lp-video-frame">'
            f'\n        <video controls playsinline preload="metadata" src="{_esc(video_src)}"{poster_attr}></video>'
            '\n      </div>'
            '\n    </div>'
            '\n  </section>'
        )

    stat_cells = "".join(
        f'<div class="lp-stat"><span class="lp-stat-k">{label}</span>'
        f'<b class="lp-stat-v{cls}">{_fmt_count(counts.get(key))}</b></div>'
        for key, label, cls in (
            ("companies", "Companies", ""),
            ("filings", "Filings read", ""),
            ("findings", "Findings", ""),
            ("high", "High strength", " hi"),
            ("sources", "Public sources", ""),
        )
    )

    findings_html = (
        f'<div class="lp-cards">{"".join(_finding_card(f) for f in findings)}</div>'
        if findings
        else '<p class="lp-sec-sub">No public findings listed in this build.</p>'
    )

    sources_html = (
        f'<ul class="lp-sources">{"".join(_source_row(s) for s in sources)}</ul>'
        if sources
        else '<p class="lp-sec-sub">No data sources listed in this build.</p>'
    )

    never_html = "".join(
        f"<li><strong>{_esc(head)}</strong><p>{_esc(body)}</p></li>"
        for head, body in NEVER_ITEMS
    )

    updated_pill = f'<span class="lp-updated">Updated {updated}</span>' if updated else ""
    updated_foot = f"<span>Updated {updated}</span>" if updated else ""

    css = design.font_css() + "\n" + _tokens_css() + "\n" + LANDING_CSS

    doc = f"""<!DOCTYPE html>
<html lang="en" data-mode="dark">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ARGUS — Public SEC filings and official data</title>
<link rel="icon" type="image/svg+xml" href="{FAVICON}">
<style>
{css}
</style>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="lp-top">
  <div class="lp-wrap">
    <a class="lp-mark" href="#top" aria-label="ARGUS">{EYE_SVG}<span>ARGUS</span></a>
    <nav class="lp-nav" aria-label="Page sections">
      <a href="#watches">What it watches</a>
      <a href="#finds">What it finds</a>
      <a href="#sources">Sources</a>
      <a href="#boundaries">What it never does</a>
    </nav>
    <a class="lp-top-cta" href="app/">Open the dashboard</a>
  </div>
</header>
<main id="main">
  <section class="lp-hero" id="top">
    <div class="lp-wrap">
      {HERO_WEB_SVG}
      <div class="lp-hero-inner">
        <div class="lp-eyebrow">{EYE_SVG}<span>Public filings monitor</span></div>
        <h1>ARGUS</h1>
        <p class="lp-lede">{hero_line}</p>
        <div class="lp-actions">
          <a class="lp-btn lp-btn-primary" href="app/">Open the dashboard</a>
          <a class="lp-btn lp-btn-secondary" href="credits/">Credits and licences</a>
        </div>
      </div>
    </div>
  </section>{video_section}
  <section class="lp-sec" id="watches" aria-labelledby="watches-h">
    <div class="lp-wrap">
      <div class="lp-sec-head">
        <div>
          <h2 id="watches-h">What it watches</h2>
          <p class="lp-sec-sub">Every number below comes from this build&rsquo;s saved public filings and official data feeds.</p>
        </div>
        {updated_pill}
      </div>
      <div class="lp-counts" role="region" aria-label="Watchlist counts">{stat_cells}</div>
    </div>
  </section>
  <section class="lp-sec" id="finds" aria-labelledby="finds-h">
    <div class="lp-wrap">
      <div class="lp-sec-head">
        <div>
          <h2 id="finds-h">What it finds</h2>
          <p class="lp-sec-sub">Written rules check each company&rsquo;s filings and report what stood out, with the numbers and a link to the source.</p>
        </div>
      </div>
      {findings_html}
    </div>
  </section>
  <section class="lp-sec" id="sources" aria-labelledby="sources-h">
    <div class="lp-wrap">
      <div class="lp-sec-head">
        <div>
          <h2 id="sources-h">Where the data comes from</h2>
          <p class="lp-sec-sub">Official APIs and public data files only. No scraping, no paywalls, and no saved news article text.</p>
        </div>
        <a class="lp-link" href="credits/">Full credits and licences →</a>
      </div>
      {sources_html}
    </div>
  </section>
  <section class="lp-sec" id="boundaries" aria-labelledby="never-h">
    <div class="lp-wrap">
      <div class="lp-sec-head">
        <div>
          <h2 id="never-h">What it never does</h2>
          <p class="lp-sec-sub">Clear boundaries kept on every page of this public site.</p>
        </div>
      </div>
      <ul class="lp-never">{never_html}</ul>
    </div>
  </section>
  <section class="lp-close" aria-label="Open Argus">
    <div class="lp-wrap lp-close-inner">
      <div>
        <h2>Read the full public dashboard</h2>
        <p>Self-contained static pages built from official public filings and data sets.</p>
      </div>
      <div class="lp-actions" style="margin-top:0">
        <a class="lp-btn lp-btn-primary" href="app/">Open the dashboard</a>
        <a class="lp-btn lp-btn-secondary" href="credits/">Credits and licences</a>
      </div>
    </div>
  </section>
</main>
<footer class="lp-foot">
  <div class="lp-wrap">
    <span>Public data · not advice</span>
    {updated_foot}
    <div class="lp-foot-links">
      <a href="app/">Open the dashboard</a>
      <a href="credits/">Credits and licences</a>
    </div>
  </div>
</footer>
</body>
</html>
"""
    target.write_text(doc, encoding="utf-8")
    return target
