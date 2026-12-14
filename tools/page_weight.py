"""
tools/page_weight.py: measure how heavy dashboard.html (and public/index.html) is, and where the bytes go.

Run by hand from the repo folder:
    python3 tools/page_weight.py                   # measures dashboard.html, and public/index.html if present
    python3 tools/page_weight.py path/to/page.html # measures the file(s) you pass

Standard library only. Prints total size, gzipped size, every <script> and <style> block, every legacy
HTML block (.blk), and the biggest top-level keys inside each embedded JSON payload (such as siteData
and wsData). Nothing is modified.
"""
import gzip
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Regexes for the main embedded sections in dashboard.html.
SCRIPT_RE = re.compile(r"<script([^>]*)>(.*?)</script>", re.S | re.I)
STYLE_RE = re.compile(r"<style([^>]*)>(.*?)</style>", re.S | re.I)
BLK_START_RE = re.compile(r'<div\s+class="blk"\s+data-blk="([^"]+)">', re.I)
ATTR_RE = re.compile(r'([a-zA-Z0-9_-]+)\s*=\s*"([^"]*)"')
TAG_RE = re.compile(r"<[a-zA-Z][^>]*>")


def fmt_bytes(n):
    """Human-readable byte count alongside exact bytes, e.g. '4.40 MB (4,402,831 B)'."""
    if n >= 1_000_000:
        return f"{n / 1_000_000:6.2f} MB ({n:>10,} B)"
    if n >= 1_000:
        return f"{n / 1_000:6.1f} KB ({n:>10,} B)"
    return f"{n:6d} B  ({n:>10,} B)"


def gzip_size(data):
    """Size in bytes after standard gzip compression (level 6, matching typical web servers)."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    return len(gzip.compress(raw, compresslevel=6))


def _attrs(attr_text):
    return dict(ATTR_RE.findall(attr_text))


def _script_label(idx, attrs, body):
    """Give each <script> tag a plain label so the report is easy to scan."""
    if attrs.get("type") == "application/json":
        if attrs.get("id"):
            return f"json#{attrs['id']}"
        if attrs.get("class"):
            return f"json.{attrs['class']}"
        return f"json#{idx}"
    head = body.lstrip()[:200]
    if "uPlot" in head or "Lightweight Charts" in head:
        return "js: vendor (uPlot + Lightweight Charts)"
    if "argus:mode" in head or "data-mode" in head or "crawler-mode" in head or len(body) < 10_000 and "localStorage" in head:
        return "js: head/settings init"
    if "FDOCS" in body or "SITE_DATA" in body or "siteData" in body:
        return "js: main app bundle (design + crawler + settings + site)"
    return f"js: inline script #{idx}"


def _js_blob_hints(body):
    """Spot big JSON literals baked directly into inline JS (e.g. `const FDOCS = {...}`)."""
    hints = []
    # Look for assignments like `const FDOCS = {...};` or `const STAGE = [...];`
    for name in ("FDOCS", "STAGE", "SPIDERS"):
        m = re.search(rf"\b(?:const|let|var)\s+{name}\s*=\s*", body)
        if not m:
            continue
        start = m.end()
        try:
            _, end = json.JSONDecoder().raw_decode(body, start)
        except json.JSONDecodeError:
            continue
        raw = body[start:end]
        hints.append((name, len(raw.encode("utf-8")), gzip_size(raw)))
    return hints


def _block_sizes(text):
    """Measure each <div class="blk" data-blk="..."> section, both total and HTML-only (minus scripts)."""
    starts = [(m.start(), m.group(1)) for m in BLK_START_RE.finditer(text)]
    if not starts:
        return []
    main_end = text.find("</main>", starts[-1][0])
    if main_end == -1:
        main_end = len(text)
    out = []
    for i, (pos, name) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else main_end
        chunk = text[pos:end]
        total_b = len(chunk.encode("utf-8"))
        # Strip <script> tags to show pure HTML markup size separately from JSON payloads inside the block.
        html_only = SCRIPT_RE.sub("", chunk)
        html_b = len(html_only.encode("utf-8"))
        out.append({"name": name, "total": total_b, "html_only": html_b, "gzip": gzip_size(html_only)})
    return out


def _json_key_breakdown(raw_json, top_n=15):
    """Parse a JSON object and rank its top-level keys by serialized UTF-8 byte size."""
    try:
        obj = json.loads(raw_json)
    except json.JSONDecodeError as ex:
        return None, f"could not parse JSON: {ex}"
    if not isinstance(obj, dict):
        return [], None
    rows = []
    for k, v in obj.items():
        # Compact serialization matches how site_data/workspace embed JSON.
        enc = json.dumps(v, separators=(",", ":")).encode("utf-8")
        rows.append((k, len(enc), gzip_size(enc), type(v).__name__, len(v) if hasattr(v, "__len__") else None))
    rows.sort(key=lambda r: r[1], reverse=True)
    return rows[:top_n], None


def measure_html(text):
    """Return a structured breakdown of an HTML page string."""
    raw = text.encode("utf-8")
    styles = []
    for i, m in enumerate(STYLE_RE.finditer(text), 1):
        body = m.group(2)
        b = len(body.encode("utf-8"))
        label = "css: uPlot" if ".uplot" in body[:500] else f"css: main bundle #{i}"
        styles.append({"label": label, "bytes": b, "gzip": gzip_size(body)})

    scripts = []
    json_payloads = []
    for i, m in enumerate(SCRIPT_RE.finditer(text), 1):
        attrs = _attrs(m.group(1))
        body = m.group(2)
        b = len(body.encode("utf-8"))
        gz = gzip_size(body)
        label = _script_label(i, attrs, body)
        hints = [] if attrs.get("type") == "application/json" else _js_blob_hints(body)
        scripts.append({"label": label, "bytes": b, "gzip": gz, "hints": hints})
        if attrs.get("type") == "application/json":
            keys, err = _json_key_breakdown(body)
            json_payloads.append({"label": label, "bytes": b, "gzip": gz, "keys": keys, "error": err})

    blocks = _block_sizes(text)
    return {
        "total_bytes": len(raw),
        "gzip_bytes": gzip_size(raw),
        "start_tags": len(TAG_RE.findall(text)),
        "styles": styles,
        "scripts": scripts,
        "blocks": blocks,
        "json_payloads": json_payloads,
    }


def print_report(path, info):
    """Print a readable breakdown for one HTML file."""
    total = info["total_bytes"]
    print("=" * 84)
    print(f"FILE: {path}")
    print(f"  Total size : {fmt_bytes(total)}")
    print(f"  Gzip size  : {fmt_bytes(info['gzip_bytes'])}  ({info['gzip_bytes'] / max(total, 1) * 100:.1f}% of raw)")
    print(f"  HTML tags  : ~{info['start_tags']:,} start tags")

    print("\n  <style> blocks:")
    for s in sorted(info["styles"], key=lambda x: x["bytes"], reverse=True):
        print(f"    {s['label']:<42} {fmt_bytes(s['bytes'])}  | gzip {fmt_bytes(s['gzip'])}")

    print("\n  <script> blocks (largest first):")
    for s in sorted(info["scripts"], key=lambda x: x["bytes"], reverse=True):
        pct = s["bytes"] / max(total, 1) * 100
        print(f"    {s['label']:<42} {fmt_bytes(s['bytes'])} ({pct:4.1f}%) | gzip {fmt_bytes(s['gzip'])}")
        for name, nb, ngz in s["hints"]:
            print(f"      └─ embedded {name:<28} {fmt_bytes(nb)}        | gzip {fmt_bytes(ngz)}")

    if info["blocks"]:
        print("\n  HTML .blk sections (HTML markup only, excluding embedded <script>, largest first):")
        for b in sorted(info["blocks"], key=lambda x: x["html_only"], reverse=True):
            if b["html_only"] < 1_000:
                continue
            pct = b["html_only"] / max(total, 1) * 100
            print(f"    blk[data-blk={b['name']!r:<12}]               {fmt_bytes(b['html_only'])} ({pct:4.1f}%) | gzip {fmt_bytes(b['gzip'])}")

    for p in info["json_payloads"]:
        print(f"\n  JSON payload: {p['label']} — {fmt_bytes(p['bytes'])} | gzip {fmt_bytes(p['gzip'])}")
        if p["error"]:
            print(f"    ({p['error']})")
            continue
        for k, kb, kgz, ktype, klen in p["keys"]:
            if kb < 500:
                continue
            pct = kb / max(p["bytes"], 1) * 100
            meta = f"{ktype}({klen})" if klen is not None else ktype
            print(f"    {k:<18} {meta:<12} {fmt_bytes(kb)} ({pct:4.1f}%) | gzip {fmt_bytes(kgz)}")


def main(argv=None):
    args = sys.argv[1:] if argv is None else list(argv)
    if args:
        paths = [Path(a) for a in args]
    else:
        paths = [ROOT / "dashboard.html"]
        pub = ROOT / "public" / "index.html"
        if pub.exists():
            paths.append(pub)
    for path in paths:
        if not path.exists():
            print(f"[page_weight] Missing file: {path}", file=sys.stderr)
            continue
        info = measure_html(path.read_text(encoding="utf-8"))
        print_report(path, info)


if __name__ == "__main__":
    main()
