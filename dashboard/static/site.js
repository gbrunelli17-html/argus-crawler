/* dashboard/static/site.js: the new site's pages (Stage 1 Step C, docs/quant-plan.md), drawn from real saved data.
   The data is one JSON object (#siteData, built by dashboard/site_data.py). The sections built in Python before the
   redesign stay in the page as .blk elements; the router shows the ones each page holds (ROUTES below).
   Nothing here is sample data: a number that isn't saved shows as missing, never made up. */
(() => {
function unpackSiteData(D) {
  // Unpack wire-packed sections from site_data.pack() back into the plain shapes every page reads.
  if (D.attn && Array.isArray(D.attn.d) && D.attn.cos) {
    const cal = D.attn.d;
    for (const v of Object.values(D.attn.cos)) {
      if (Array.isArray(v.v) && !v.s) {
        v.s = [];
        for (let i = 0; i < cal.length; i++) if (v.v[i] != null) v.s.push([cal[i], v.v[i]]);
        delete v.v;
      }
    }
    delete D.attn.d;
  }
  if (D.pos && Array.isArray(D.pos.d) && Array.isArray(D.pos.markets)) {
    const cal = D.pos.d;
    for (const m of D.pos.markets) {
      if (Array.isArray(m.nets) && m.nets.length && !Array.isArray(m.nets[0])) {
        const pts = [];
        for (let i = 0; i < cal.length; i++) if (m.nets[i] != null) pts.push([cal[i], m.nets[i]]);
        m.nets = pts;
      }
    }
    delete D.pos.d;
  }
  if (D.rates && Array.isArray(D.rates.sd)) {
    const cal = D.rates.sd;
    for (const k of ["s3m", "s2y"]) {
      const a = D.rates[k];
      if (Array.isArray(a) && a.length && !Array.isArray(a[0])) {
        const pts = [];
        for (let i = 0; i < cal.length; i++) if (a[i] != null) pts.push([cal[i], a[i]]);
        D.rates[k] = pts;
      }
    }
    delete D.rates.sd;
  }
  if (D.trades) {
    const SEC = "https://www.sec.gov/Archives/edgar/data/";
    for (const [t, xs] of Object.entries(D.trades)) {
      if (Array.isArray(xs) && xs.length && Array.isArray(xs[0])) {
        D.trades[t] = xs.map(([d, who, role, buy, sh, px, v, plan, link]) => ({
          d, who, role, buy, sh, px, v, plan,
          link: link && link[0] === "^" ? SEC + link.slice(1) : (link || ""),
        }));
      }
    }
  }
  if (D.stats && D.stats.co && Array.isArray(D.stats.days)) {
    const wsPx = window.wsD && window.wsD.px;
    for (const [t, co] of Object.entries(D.stats.co)) {
      if (co.px) continue;
      const wp = wsPx && wsPx[t];
      if (wp && wp.d && wp.c) {
        const byDay = new Map();
        for (let i = 0; i < wp.d.length; i++) byDay.set(wp.d[i], wp.c[i]);
        co.px = D.stats.days.map(d => (byDay.has(d) ? byDay.get(d) : null));
      } else {
        co.px = D.stats.days.map(() => null);
      }
    }
  }
  return D;
}
const D = unpackSiteData(JSON.parse(document.getElementById("siteData").textContent));
const $ = (q, r = document) => r.querySelector(q), $$ = (q, r = document) => [...r.querySelectorAll(q)];
const REDUCE = Web.REDUCE || !(window.SETTINGS || {}).motion;
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const root = document.documentElement;
const PRIVATE = !D.public;
const coBy = Object.fromEntries(D.cos.map(c => [c.t, c]));
const ST = D.stats || null;   // private: licensed prices and the stats built on them
// the price and news providers' names come with the private copy's data only (the public copy never names them)
const PX = D.names?.px || "", NEWS2 = D.names?.news || "";
const size = (v, d = 1) => v == null ? "–" : (v * 100).toFixed(d) + "%";   // a size (volatility, a fall), no sign
const pct = (v, d = 1) => v == null ? "–" : (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v * 100).toFixed(d) + "%";
const dirc = v => v == null ? "" : v > 0 ? "up" : v < 0 ? "down" : "";
const missing = what => `<p class="note">${what}</p>`;
const privateOnly = what => `<p class="note"><span class="private">Private copy only</span> ${what}</p>`;
const daysAgo = n => { const d = new Date(); d.setDate(d.getDate() - n); return d.toISOString().slice(0, 10); };
const fmt = {
  usd: (v, d = 2) => "$" + v.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }),
  signed: (v, d = 2, unit = "%") => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v).toFixed(d) + unit,
  signedUsd: v => (v > 0 ? "+" : v < 0 ? "−" : "") + "$" + Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: 0 }),
  day: iso => new Date(iso + "T12:00:00Z").toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" }),
};
const dirClass = v => v > 0 ? "up" : v < 0 ? "down" : "flat";

// ---- one small SVG line chart with an optional event lane and a hover readout ----
// opts: { dates, series: [{ name, values, cls, dash }], events, height, yRight, money, labelEnds }
function lineChart(host, opts) {
  const draw = () => {
    const W = Math.max(280, host.clientWidth), H = opts.height || 240, lane = opts.events ? 30 : 0;
    // with names at the line ends, the y labels move to the left so the two never collide
    const yRight = opts.yRight ?? !opts.labelEnds;
    const m = { t: 10, r: yRight ? 52 : (opts.labelEnds ? 70 : 12), b: 22 + lane, l: yRight ? 8 : 56 };
    opts = { ...opts, yRight };
    const n = opts.dates.length;
    if (n < 2) return;
    const all = opts.series.flatMap(s => s.values).filter(v => v != null && isFinite(v));
    if (!all.length) return;
    let lo = Math.min(...all), hi = Math.max(...all);
    const pad = hi === lo ? (Math.abs(lo) * 0.05 || 1) : (hi - lo) * 0.08;
    lo -= pad; hi += pad;
    const x = i => m.l + (W - m.l - m.r) * i / (n - 1), y = v => m.t + (H - m.t - m.b) * (1 - (v - lo) / (hi - lo));
    const NS = "http://www.w3.org/2000/svg", el = (tag, a) => { const e = document.createElementNS(NS, tag); for (const k in a) e.setAttribute(k, a[k]); return e; };
    const svg = el("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, class: "chart", role: "img",
      "aria-label": opts.label || "Line chart" });
    // recessive grid and y labels
    const smallMoney = opts.money && (hi - lo) < 4000;
    for (let k = 0; k <= 3; k++) {
      const v = lo + (hi - lo) * (k + 0.5) / 4, yy = y(v);
      svg.append(el("line", { x1: m.l, x2: W - m.r, y1: yy, y2: yy, class: "grid" }));
      const t = el("text", { x: opts.yRight === false ? m.l - 6 : W - m.r + 6, y: yy + 4, class: "axis",
        "text-anchor": opts.yRight === false ? "end" : "start" });
      t.textContent = opts.money ? "$" + (smallMoney ? (v / 1000).toFixed(1) : Math.round(v / 1000)) + "k" : v.toFixed(0); svg.append(t);
    }
    // ticks along the bottom: years on a chart over four years long (spaced so labels never touch), else months
    let last = "";
    const years = (new Date(opts.dates[n - 1]) - new Date(opts.dates[0])) / 3.156e10;
    if (years > 4) { const step = Math.max(1, Math.ceil(years * 44 / (W - m.l - m.r)));
      opts.dates.forEach((d, i) => { const yr = d.slice(0, 4); if (yr !== last && i > 0 && +yr % step === 0) {
        const t = el("text", { x: x(i), y: H - m.b + 15, class: "axis", "text-anchor": "middle" }); t.textContent = yr; svg.append(t); } last = yr; });
    } else
    opts.dates.forEach((d, i) => { const mo = d.slice(0, 7); if (mo !== last && i > 3) {
      const every = n > 400 ? 6 : 2; if (+d.slice(5, 7) % every === 1 || every === 1) {
        const t = el("text", { x: x(i), y: H - m.b + 15, class: "axis", "text-anchor": "middle" });
        t.textContent = new Date(d + "T12:00:00Z").toLocaleDateString("en-US", { month: "short", year: n > 400 ? "2-digit" : undefined, timeZone: "UTC" });
        svg.append(t); } } last = mo; });
    // lines (skip null gaps cleanly so series with later start dates never drop to zero)
    const ends = [];
    opts.series.forEach(s => {
      let dPath = "", pen = false, lastV = null;
      s.values.forEach((v, i) => {
        if (v == null || !isFinite(v)) { pen = false; return; }
        dPath += (pen ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1);
        pen = true; lastV = v;
      });
      if (dPath) {
        const attrs = { d: dPath, class: "series" + (s.cls ? " " + s.cls : "") };
        if (s.dash) attrs["stroke-dasharray"] = s.dash === true ? "4 3" : s.dash;
        if (s.color) attrs.stroke = s.color;
        if (s.width) attrs["stroke-width"] = String(s.width);
        if (s.opacity != null) attrs["stroke-opacity"] = String(s.opacity);
        svg.append(el("path", attrs));
      }
      if (opts.labelEnds && lastV != null) {
        const t = el("text", { x: W - m.r + 8, y: y(lastV) + 4, class: "endlab", ...(s.color ? { fill: s.color } : {}) });
        t.textContent = s.name; svg.append(t); ends.push(t);
      }
    });
    // end names closer than 14px are pushed apart, so both stay readable
    ends.sort((a, b) => a.getAttribute("y") - b.getAttribute("y"));
    for (let k = 1; k < ends.length; k++) { const prev = +ends[k - 1].getAttribute("y"), cur = +ends[k].getAttribute("y");
      if (cur - prev < 14) ends[k].setAttribute("y", prev + 14); }
    // event lane: shape AND colour say what each mark is
    if (opts.events) {
      const ly = H - lane + 8;
      svg.append(el("line", { x1: m.l, x2: W - m.r, y1: ly - 12, y2: ly - 12, class: "grid" }));
      const seen = {};
      opts.events.forEach(e => {
        const k = seen[e.i] = (seen[e.i] || 0) + 1;   // two marks on one day sit side by side, not on top of each other
        const cx = x(e.i) + (k - 1) * 13, g = el("g", { class: "ev ev-" + e.kind });
        const shape = { buy: `M${cx} ${ly - 6}L${cx + 6} ${ly + 5}L${cx - 6} ${ly + 5}Z`,
          sell: `M${cx} ${ly + 6}L${cx + 6} ${ly - 5}L${cx - 6} ${ly - 5}Z`,
          filing: `M${cx - 5} ${ly - 5}h10v10h-10Z`, news: null, finding: `M${cx} ${ly - 7}L${cx + 7} ${ly}L${cx} ${ly + 7}L${cx - 7} ${ly}Z` }[e.kind];
        g.append(shape ? el("path", { d: shape }) : el("circle", { cx, cy: ly, r: 5 }));
        if (e.label) { const tt = el("title", {}); tt.textContent = e.label; g.append(tt); }
        svg.append(g);
      });
    }
    // hover: a crosshair and a readout in text colours
    const hair = el("line", { y1: m.t, y2: H - m.b, class: "hair", visibility: "hidden" }); svg.append(hair);
    const hit = el("rect", { x: m.l, y: 0, width: W - m.l - m.r, height: H, fill: "transparent" }); svg.append(hit);
    host.replaceChildren(svg);
    const tip = document.createElement("div"); tip.className = "tip"; tip.hidden = true; host.append(tip);
    hit.addEventListener("mousemove", ev => {
      const r = svg.getBoundingClientRect(), i = Math.max(0, Math.min(n - 1, Math.round((ev.clientX - r.left - m.l) / (W - m.l - m.r) * (n - 1))));
      hair.setAttribute("x1", x(i)); hair.setAttribute("x2", x(i)); hair.setAttribute("visibility", "visible");
      const evs = (opts.events || []).filter(e => Math.abs(e.i - i) <= 1);
      tip.innerHTML = `<b>${fmt.day(opts.dates[i])} ${opts.dates[i].slice(0, 4)}</b>` + opts.series.map(s => {
        const v = s.values[i], txt = v == null || !isFinite(v) ? "–" : (opts.money ? fmt.usd(v, 0) : v.toFixed(2));
        return `<div><span class="key ${s.cls || ""}"${s.color ? ` style="background:${s.color}"` : ""}></span>${esc(s.name)} <span class="num">${txt}</span></div>`;
      }).join("") + evs.map(e => `<div class="tip-ev">${e.label}</div>`).join("");
      tip.hidden = false; const tx = x(i) + 14; tip.style.left = Math.max(4, tx + 235 > W ? x(i) - 244 : tx) + "px"; tip.style.top = "8px";
    });
    hit.addEventListener("mouseleave", () => { hair.setAttribute("visibility", "hidden"); tip.hidden = true; });
  };
  const chartCleanups = lineChart._cleanups || (lineChart._cleanups = []);
  if (host._lcStop) host._lcStop();
  draw();
  const ro = new ResizeObserver(() => {
    if (!host.isConnected) { ro.disconnect(); return; }
    clearTimeout(host._t); host._t = setTimeout(draw, 60);
  });
  ro.observe(host);
  const onResize = () => {
    if (!host.isConnected) { removeEventListener("resize", onResize); return; }
    if (host.clientWidth && host.clientWidth !== +host.dataset.w) { host.dataset.w = host.clientWidth; draw(); }
  };
  addEventListener("resize", onResize);
  const stop = () => { clearTimeout(host._t); ro.disconnect(); removeEventListener("resize", onResize); host._lcStop = null; };
  host._lcStop = stop;
  chartCleanups.push(stop);
}

const rets = v => v.slice(1).map((x, i) => x / v[i] - 1);
const mean = a => a.reduce((s, x) => s + x, 0) / a.length;
const sd = a => { const m = mean(a); return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1)); };
const corr = (a, b) => { const ma = mean(a), mb = mean(b); let n = 0, da = 0, db = 0;
  for (let i = 0; i < a.length; i++) { n += (a[i] - ma) * (b[i] - mb); da += (a[i] - ma) ** 2; db += (b[i] - mb) ** 2; } return n / Math.sqrt(da * db); };
const spark = (vals, cls = "l", vals2, H = 64) => { const W = 300, all = vals.concat(vals2 || []), lo = Math.min(...all), hi = Math.max(...all);
  const path = v => v.map((y, i) => (i ? "L" : "M") + (i / (v.length - 1) * W).toFixed(1) + " " + (H - 3 - (y - lo) / (hi - lo || 1) * (H - 6)).toFixed(1)).join("");
  return `<svg class="mini" style="height:${H}px" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><path class="${cls}" d="${path(vals)}" vector-effect="non-scaling-stroke"/>${vals2 ? `<path class="l2" d="${path(vals2)}" vector-effect="non-scaling-stroke"/>` : ""}</svg>`; };
const bars = (vals, signed, H = 64) => { const W = 300, m = Math.max(...vals.map(Math.abs)) || 1, bw = W / vals.length;
  return `<svg class="mini" style="height:${H}px" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><line class="base" x1="0" x2="${W}" y1="${signed ? H / 2 : H - .5}" y2="${signed ? H / 2 : H - .5}" vector-effect="non-scaling-stroke"/>` +
    vals.map((v, i) => { const h = Math.max(1, Math.abs(v) / m * (signed ? H / 2 - 3 : H - 4)), x = i * bw + bw * .12, y = signed ? (v >= 0 ? H / 2 - h : H / 2) : H - h;
      return `<rect class="${signed ? (v >= 0 ? "b-up" : "b-down") : "b"}" x="${x}" y="${y}" width="${bw * .76}" height="${h}"/>`; }).join("") + `</svg>`; };
// where today sits against its own past: the track is the 3-year range, the tick its normal, the dot today
const histBar = (lo, hi, normal, now, far) => { const x = v => 4 + (v - lo) / (hi - lo || 1) * 152;
  return `<svg class="hist" viewBox="0 0 160 14" aria-hidden="true"><line class="trk" x1="4" x2="156" y1="7" y2="7"/><line class="nrm" x1="${x(normal)}" x2="${x(normal)}" y1="2" y2="12"/><circle class="now ${far ? "far" : ""}" cx="${x(now)}" cy="7" r="4"/></svg>`; };
const strength = s => s ? `<span class="str" data-s="${s}"><i><b></b></i>${s}</span>` : `<span class="note">none</span>`;
// a headline that comes in word by word; with reduced motion (or ?still, for screenshots) it is simply there
const words = text => REDUCE ? text : `<span class="words">${text.split(" ").map((w, i) => `<span class="w" style="animation-delay:${i * 70}ms">${w}</span>`).join(" ")}</span>`;
const legal = (src, extra = "") => `<p class="src">${src}</p><p class="legal">${extra ? extra + " " : ""}Says what happened. Not investment advice.</p>`;
// a heat colour: teal for up, orange for down, stronger with size (the sign is always in the text too)
const heat = (v, max) => `background:color-mix(in srgb, var(${v >= 0 ? "--up" : "--down"}) ${Math.round(18 + 62 * Math.min(1, Math.abs(v) / max))}%, var(--bg))`;


// ===================== the web on a page =====================
const silkNow = tint => tint || getComputedStyle(root).getPropertyValue("--silk").trim();
function webScene(canvas, o) {
  return Web.spin(canvas, (c, W, H, t) => {
    const glow = +getComputedStyle(root).getPropertyValue("--glow"), small = W < 680, silk = silkNow(o.tint);
    if (o.vals && o.vals.length > 1) { c.globalAlpha = Math.min(1, t * 1.6); Web.line(c, o.vals, W * .04, W * .96, small ? H * .55 : H * .52, small ? H * .4 : H * .3, silk, glow); c.globalAlpha = 1; }
    Web.draw(c, { cx: W * o.corner[0], cy: H * o.corner[1], R: Math.min(W, H) * (small ? .5 : .42), spokes: 14, rings: 10, seed: o.seed, t,
      tint: o.tint, rot: .3, drops: o.drops || [] });
  });
}
// a real line for each hub's glow: SPY on the private copy, the count of findings by week on both
const weekly = (() => { const by = {}; D.findings.forEach(f => { const d = new Date(f.d + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() - d.getUTCDay()); const k = d.toISOString().slice(0, 10); by[k] = (by[k] || 0) + 1; });
  const ks = Object.keys(by).sort().slice(-40); return ks.map(k => by[k]); })();
const spyLine = ST ? ST.spy.filter(v => v != null) : null;

// ===================== router =====================
const PAGES = {}, HUB_OF = {}, BLOCKS_OF = {};
function page(path, hub, fn, blocks) { PAGES[path] = fn; HUB_OF[path] = hub; BLOCKS_OF[path] = blocks || []; }
const ALIAS = { "": "home", cortex: "crawler", bigPicture: "today", bigpicture: "today", findings: "library", tapeSec: "insiders", stageWrap: "crawler",
  readDoc: "reader", filingsSec: "filings", coverageSec: "coverage", compareSec: "compare", workspace: "company", ws: "company" };
const FILTERED = ["library", "insiders", "filings", "crawler", "companies"];   // pages where the sector filter applies
let current = null, lastCo = null;
function route() {
  // Old research bookmarks (#study/20, #league, ...) redirect via replaceState so the Back button never loops.
  const redir = Routes.redirect(location.hash);
  if (redir) { try { history.replaceState(null, "", redir); } catch {} }
  const hash = redir || location.hash;
  const parts = decodeURIComponent(hash.slice(1)).split("/"); let path = ALIAS[parts[0]] ?? parts[0], arg = parts.slice(1);
  if (["lab", "sim", "data", "research"].includes(path) && arg[0] && PAGES[path + "/" + arg[0]]) { path = path + "/" + arg[0]; arg = arg.slice(1); }
  if (!PAGES[path]) path = "home";
  if (path !== "company") lastCo = null;   // a tab switch on one company keeps the place on the page; anything else starts at the top
  if (current?.stop) current.stop();
  while (lineChart._cleanups?.length) lineChart._cleanups.pop()();
  const out = PAGES[path](...arg) || {}; current = out;
  $("#app").innerHTML = out.html || "";
  const blocks = out.blocks || BLOCKS_OF[path];
  $$("#blocks > .blk").forEach(b => b.classList.toggle("cur", blocks.includes(b.dataset.blk)));
  // the blocks a page holds come in the page's own order
  blocks.forEach(k => { const b = $(`#blocks > .blk[data-blk="${k}"]`); if (b) $("#blocks").appendChild(b); });
  $("#secBar").hidden = !FILTERED.includes(path);
  $$("[data-nav]").forEach(a => a.setAttribute("aria-current", a.dataset.nav === HUB_OF[path] ? "page" : "false"));
  $("#pal").hidden = true;
  if (!out.keepScroll) scrollTo(0, 0);
  document.title = (out.title ? out.title + " · " : "") + document.title.replace(/^.* · /, "");
  out.after?.();
  dispatchEvent(new Event("resize"));   // charts in a section just shown measure their width again
}
const later = fn => requestAnimationFrame(() => requestAnimationFrame(fn));
let wrapHead = false;   // true while a research group wraps an existing inner page, suppressing its own .page-head
const head = (crumb, title, lede, extra = "") => wrapHead ? "" : `<div class="page-head">${crumb ? `<p class="crumb">${crumb}</p>` : ""}<h1 class="display d1">${esc(title)}</h1>${lede ? `<p class="lede">${lede}</p>` : ""}${extra}</div>`;
const crumbOf = (hub, name) => `<a href="#${hub}">${hub[0].toUpperCase() + hub.slice(1)}</a> / ${name}`;

// ===================== hubs =====================
const HUBS = {
  markets: { title: "Markets", line: "The watchlist today, and everything around it.", tint: "226 230 238", corner: [.9, .92], seed: 5, vals: () => spyLine ? spyLine.slice(-160) : weekly,
    subs: [["Today", "#today", "New, pinned, where to look first", 20, 42], ["Dashboards", "#dashboards", "One figure per panel", 50, 44], ["Calendar", "#calendar", "Reports due, our checks", 79, 41],
      ["Companies", "#companies", `${D.cos.length} companies on one web`, 18, 64], ["FX", "#fx", "What a dollar buys, daily (ECB)", 50, 64], ["Compare", "#compare", "Two companies side by side", 80, 66],
      ["Fed and rates", "#fed", "The yield curve, the Fed's meetings and releases", PRIVATE ? 35 : 50, 84], ...(PRIVATE ? [["Recession watch", "#recession", "Four measures against their own past", 65, 84]] : [])],
    note: () => spyLine ? `The line: SPY's last ${Math.min(160, spyLine.length)} closes` : "The line: findings per week" },
  research: { title: "Research", line: "What each check found, and what came after.", tint: "200 190 245", corner: [.08, .95], seed: 8, vals: () => weekly,
    subs: [...(PRIVATE ? [["Daily note", "#notes", "Each check's new findings", 20, 42]] : []),
      ["Findings library", "#library", `All ${D.findings.length} findings`, PRIVATE ? 50 : 25, PRIVATE ? 44 : 44],
      ...(PRIVATE ? [["Past-data research", "#research/past", "Event study, backtest, replay", 80, 41]] : []),
      ["Filing reader", "#reader", "Drop a filing, the spider reads it", PRIVATE ? 23 : 75, PRIVATE ? 66 : 44],
      ["Chart of the day", "#chart", "One chart, one sentence", 50, PRIVATE ? 76 : 64],
      ["Insider history", "#insiders", "Every saved buy and sale", PRIVATE ? 78 : 22, PRIVATE ? 66 : 82],
      ["Ask Argus", "#ask", "A question in plain words", PRIVATE ? 22 : 50, PRIVATE ? 92 : 86],
      ["Workflows", "#workflows", PRIVATE ? "Three ready-made questions" : "Two ready-made questions", PRIVATE ? 50 : 78, PRIVATE ? 92 : 82],
      // PRIVATE BEGIN
      ...(PRIVATE ? [["Live simulated", "#research/live", "Paper account, predictions and the Bot Arena", 78, 92]] : [])
      // PRIVATE END
    ],
    note: () => "The line: findings per week" },
  data: { title: "Data", line: "Where every number comes from, and how much of it is saved.", tint: "245 215 160", corner: [.1, .1], seed: 11, vals: () => filedPerDay().length > 1 ? filedPerDay() : weekly,
    note: () => filedPerDay().length > 1 ? `The line: SEC filings saved per day, the last ${D.web.days} days` : "The line: findings per week",
    subs: [["Sources", "#sources", "Each source and its terms", 20, 42], ["Coverage", "#coverage", "What each source saved", 50, 44], ["Filings", "#filings", "Everything the crawler read", 80, 41],
      ["Power", "#data/power", "US electricity use against usual", 22, 70], ["Attention", "#data/attention", "Wikipedia readers per company", 78, 70], ["Positioning", "#data/positioning", "Who holds futures, weekly", PRIVATE ? 36 : 50, 84],
      ...(PRIVATE ? [["Prices", "#data/prices", "Days saved per company", 64, 84]] : [])] },
  tools: { title: "Tools", line: PRIVATE ? "Calculators on the watchlist's own prices, and quizzes on real filings." : "Financial calculators and quizzes built on real SEC filings.", tint: "170 205 245", corner: [.92, .1], seed: 13,
    vals: () => spyLine ? spyLine.slice(-200) : bigRevenue()?.vals || weekly,
    note: () => spyLine ? `The line: SPY's last ${Math.min(200, spyLine.length)} closes` : bigRevenue() ? `The line: ${bigRevenue().t}'s quarterly revenue (SEC XBRL)` : "The line: findings per week",
    subs: PRIVATE
      ? [["Risk and correlation", "#lab/risk", "Which companies move together", 20, 44], ["Drawdown and volatility", "#lab/drawdown", "How far and how often it fell", 50, 46], ["Position size", "#lab/size", "How the paper strategy sizes", 80, 44],
         ["Calculators", "#lab", "Options, DCF, growth, real return", 34, 74], ["Games", "#games", "Higher or lower, name the filing", 66, 74]]
      : [["Calculators", "#lab", "Options, DCF, bonds, growth, real return", 24, 48], ["Discounted cash flow", "#lab/dcf", "A company's own cash flow, your assumptions", 74, 48],
         ["Options pricer", "#lab/options", "Black-Scholes price and Greeks", 26, 76], ["Games", "#games", "Higher or lower, name the filing", 74, 76]] },
};
// FRED, asked from this Mac's own server (python3 argus_crawler.py --serve): the private copy only, kept in memory.
// Any failure (a file:// page, no server, no key) comes back as a status, never an error on the page
const FRED_NOTICE = "This product uses the FRED® API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.";
const live = url => !PRIVATE ? Promise.resolve({ status: "not here" }) : fetch(url, { cache: "no-store" }).then(r => r.ok ? r.json() : { status: "failed" }).catch(() => ({ status: "no server" }));
const liveWhy = d => d.status === "no key" ? "there's no FRED key in .env" : d.status === "no server" ? "the page isn't served by python3 argus_crawler.py --serve (FRED is only asked live, by this Mac)" : "FRED didn't answer just now";
// what some hub lines draw: filings saved per day (Data) and the largest company's quarterly revenue (Tools, public)
const filedPerDay = () => { const w = D.web; if (!w?.rows.length) return []; const by = {}; w.rows.forEach(r => by[r[2]] = (by[r[2]] || 0) + 1);
  const out = []; for (let k = w.days - 1; k >= 0; k--) { const d = new Date(D.made + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() - k); out.push(by[d.toISOString().slice(0, 10)] || 0); } return out; };
const bigRevenue = () => { const rows = Object.entries(D.q || {}).map(([t, q]) => [t, q.s.Revenue]).filter(([, r]) => r?.length > 3);
  if (!rows.length) return null; rows.sort((a, b) => b[1][b[1].length - 1][1] - a[1][a[1].length - 1][1]); return { t: rows[0][0], vals: rows[0][1].map(x => x[1]) }; };
// the KPI strip (Markets): six figures from saved data, each with its last 12 weeks; built in site_data.kpis
const compactUsd = v => (v < 0 ? "−" : "") + "$" + (Math.abs(v) >= 1e12 ? (Math.abs(v) / 1e12).toFixed(2) + "T" : Math.abs(v) >= 1e9 ? (Math.abs(v) / 1e9).toFixed(1) + "B" : Math.abs(v) >= 1e6 ? (Math.abs(v) / 1e6).toFixed(1) + "M"
  : Math.abs(v) >= 1e3 ? (Math.abs(v) / 1e3).toFixed(0) + "K" : Math.abs(v).toFixed(0));
const kpiStrip = () => !(D.kpis || []).length ? "" : `<div class="kpis" aria-label="Key figures from saved data">${D.kpis.map(k =>
  `<div class="kpi"><span class="lab">${esc(k.label)}</span><b>${k.unit === "$" ? compactUsd(k.v) : k.v.toLocaleString("en-US")}</b>
   ${k.spark ? bars(k.id === "net" ? k.spark.map(v => -v) : k.spark, k.id === "net", 30) : `<span class="nospark">${esc(k.nospark || "")}</span>`}<small>${esc(k.cap)}</small></div>`).join("")}
  <p class="note kpi-note">Each small chart: the last 12 weeks, one bar a week${D.kpis.some(k => k.id === "net") ? "; in net selling, a bar below the line is a week with more selling than buying" : ""}. Counts of what was saved, not a full record.</p></div>`;
function hubPage(key) {
  const h = HUBS[key];
  const html = `<section class="hub"><canvas id="hubCv" aria-hidden="true"></canvas>
    <div class="title"><h1 class="display d1">${h.title}</h1><p>${h.line}</p>${h.note ? `<p class="hub-note">${esc(h.note())}</p>` : ""}</div>
    ${h.subs.map(([n, href, d, x, y]) => `<a class="sub" href="${href}" style="left:${x}%;top:${y}%"><b>${n}</b><span>${esc(d)}</span></a>`).join("")}</section>
    ${key === "markets" ? kpiStrip() : ""}
    <div class="hub-list"><ul class="rows">${h.subs.map(([n, href, d]) => `<li class="click" data-go="${href}"><span class="t">${n}</span><span class="note">${esc(d)}</span></li>`).join("")}</ul></div>`;
  let sp;
  return { title: h.title, html, stop: () => sp?.stop(), after: () => { sp = webScene($("#hubCv"), { ...h, vals: h.vals() }); } };
}
["markets", "research", "data", "tools"].forEach(k => page(k, k, () => hubPage(k)));
document.addEventListener("click", e => { const g = e.target.closest("[data-go]"); if (g && g.dataset.go.startsWith("#")) location.hash = g.dataset.go; });

// ===================== home =====================
const counts = { high: D.findings.filter(f => f.s === "high").length, all: D.findings.length };
const topCos = [...D.cos].sort((a, b) => (b.top === "high") - (a.top === "high") || b.n - a.n).slice(0, 6);
// ---- home: a scroll story, one full-screen scene per section. One web stays behind them all and changes shape
// as you scroll (where it sits, its size, its tilt and tint), so each section's scene has its own picture.
const fresh = D.checks?.[0];   // the newest check day (private copy only: the findings log)
const okSources = (D.sources || []).filter(x => x.status === "ok").length;
const SCENES = [
  { id: "start", kicker: `${D.cos.length} companies · SEC filings, insider trades, public data`,
    h: counts.all ? `${counts.all} things stand out` : `Watching ${D.cos.length} companies`,
    p: `${counts.high} of them high strength. Each one says what happened and how strong it is, never why or what to do.`,
    go: [["Today", "#today"], ["Every finding", "#library"]],
    web: { cx: .72, cy: .58, R: .46, rot: .2, tilt: 1, tint: "226 230 238", drops: 0, line: 1, agents: 0 } },
  { id: "markets", kicker: "Markets", h: "Every company on one web",
    p: `${D.cos.length} companies in ${D.sectors.length} sectors. ${D.cos.filter(c => c.top === "high").length} have a high finding; ${D.cos.filter(c => c.due && c.due >= daysAgo(0) && c.due <= daysAgo(-14)).length} are expected to file a report in the next two weeks.`,
    go: [["Companies", "#companies"], ["Calendar", "#calendar"], ["Dashboards", "#dashboards"]],
    web: { cx: .3, cy: .52, R: .4, rot: .9, tilt: 1, tint: "226 230 238", drops: 1, line: 0, agents: 0 } },
  { id: "research", kicker: "Research", h: "What each check found",
    p: PRIVATE
      ? (fresh ? `The last check, on ${fmt.day(fresh.day)}, saw ${fresh.new.length} finding${fresh.new.length === 1 ? "" : "s"} for the first time. The event study measures what usually came after each kind.`
               : "Every finding in one library, and an event study of what usually came after each kind.")
      : "Every finding in one library, plain-English search over saved data, and saved insider history.",
    go: PRIVATE ? [["Daily note", "#notes"], ["Findings library", "#library"], ["Past-data research", "#research/past"]]
                : [["Findings library", "#library"], ["Ask Argus", "#ask"], ["Insider history", "#insiders"]],
    web: { cx: .72, cy: .6, R: .42, rot: 1.6, tilt: .55, tint: "200 190 245", drops: 0, line: 1, agents: 0 } },
  { id: "data", kicker: "Data", h: "Every source, one web",
    p: `${(D.sources || []).length} sources: the SEC's filings and data sets, news, energy and more. ${okSources} answered on the last fetch. Official APIs and public files only.`,
    go: [["Sources", "#data"], ["Coverage", "#coverage"], ["Filings", "#filings"]],
    web: { cx: .3, cy: .68, R: .34, rot: 2.2, tilt: .38, tint: "170 205 245", drops: 0, line: 0, agents: 1 } },
  { id: "tools", kicker: "Tools", h: "A lab for the watchlist",
    p: PRIVATE ? "Risk and correlation, drawdown, two companies from 100, and simulated paper trading with written rules and fake money."
               : "Financial calculators (options, DCF, bonds, compound growth) and filing quizzes built on saved SEC filings.",
    go: PRIVATE ? [["Risk and correlation", "#lab/risk"], ["Compare from 100", "#lab/compare"]]
                : [["Calculators", "#lab"], ["Games", "#games"]],
    web: { cx: .74, cy: .42, R: .4, rot: 2.9, tilt: .8, tint: "240 200 140", drops: 0, line: 1, agents: 0 } },
  { id: "crawler", kicker: "Argus Cortex", h: "Into the brain",
    p: (D.web?.rows.length ? `${D.web.rows.length} filings ingested in the last ${D.web.days} days (latest ${fmt.day(D.web.newest)}) stream through Argus Cortex alongside macro, energy, and positioning feeds. ` : "")
       + "Inspect the neural pipeline, watch Live crawl verify filings line by line against SEC data, or drop your own document to parse.",
    go: [["Open Cortex", "#crawler"], ["Read your own filing", "#reader"]],
    web: { cx: .3, cy: .52, R: .36, rot: 3.6, tilt: 1, tint: "0 229 176", drops: 0, line: 0, agents: 0, strands: 1 } },
];
const lerp = (a, b, f) => a + (b - a) * f;
const mixTint = (a, b, f) => { const x = a.split(" ").map(Number), y = b.split(" ").map(Number); return x.map((v, k) => Math.round(lerp(v, y[k], f))).join(" "); };
page("home", "home", () => {
  const html = `<canvas id="storyWeb" aria-hidden="true"></canvas>
  <nav class="ladder" aria-label="Scenes">${SCENES.map((x, i) => `<a href="#home" data-scene="${i}" aria-label="${x.kicker && i ? x.kicker : "Start"}"></a>`).join("")}</nav>
  ${SCENES.map((x, i) => `<section class="scene" data-i="${i}"><div class="wrap" style="width:100%"><div class="copy${i % 2 ? " right" : ""}">
    ${i ? `<div class="kicker">${x.kicker}</div>` : `<div class="kicker">${x.kicker}</div>`}<h${i ? 2 : 1} class="display ${i ? "d1" : "d0"}">${i ? esc(x.h) : words(esc(x.h))}</h${i ? 2 : 1}>
    <p class="lede">${esc(x.p)}</p><div class="acts">${x.go.map(([l, h]) => `<a class="act" href="${h}">${l}</a>`).join("")}</div></div></div></section>`).join("")}
  <section class="closing"><div><h2 class="display d1">Says what happened.<br>Never what to do.</h2>
    <div class="acts" style="justify-content:center"><a class="act" href="#method">Methodology</a><a class="act" href="#sources">Sources</a></div></div></section>`;
  // the companies as drops (amber: a high finding), the sources as "agents" hanging over the web, a real line
  const secs = D.sectors.filter(x => D.cos.some(c => c.sector === x));
  const drops = []; secs.forEach((x, i) => D.cos.filter(c => c.sector === x).forEach((c, j, all) =>
    drops.push({ spoke: Math.round(i * 16 / secs.length), at: .3 + .62 * (j + 1) / (all.length + 1), colour: c.top === "high" ? "#f0b45a" : "#8d9396", r: 3.4 })));
  const agents = (D.sources || []).slice(0, 10);
  const vals = spyLine ? spyLine.slice(-250) : weekly;
  let raf = 0, alive = true, spun = Web.REDUCE ? 1 : 0, t0 = null;
  const paint = now => {
    raf = 0; if (!alive) return; const cv = $("#storyWeb"); if (!cv) return;
    if (spun < 1 && now) { t0 ??= now; spun = Math.min(1, (now - t0) / 2200); if (spun < 1) raf = requestAnimationFrame(paint); }
    const { c, W, H } = Web.fit(cv);
    // which scene the middle of the screen is in, and how far it is toward the next one
    const els = $$(".scene"), mid = scrollY + innerHeight / 2; let i = 0, f = 0;
    els.forEach((el, k) => { if (el.offsetTop <= mid) i = k; });
    const a = els[i], next = els[i + 1];
    if (next) f = Math.max(0, Math.min(1, (mid - a.offsetTop - a.offsetHeight * .5) / (a.offsetHeight * .6)));
    const A = SCENES[i].web, B = (SCENES[i + 1] || SCENES[i]).web, m = k => lerp(A[k] ?? 0, B[k] ?? 0, f);
    const tint = mixTint(A.tint, B.tint, f);
    const glow = +getComputedStyle(root).getPropertyValue("--glow"), silk = silkNow(tint);
    const o = { cx: W * m("cx"), cy: H * m("cy"), R: Math.min(W, H) * m("R"), rot: m("rot"), tilt: m("tilt"), spokes: 16, rings: 11, seed: 11, tint, t: spun };
    if (W < 680) { o.cx = W * .5; o.cy = H * .28; o.R = W * .44; }   // a phone: the web above the words
    const lineA = m("line"), dropsA = m("drops"), agentsA = m("agents");
    if (lineA > .02) { c.globalAlpha = lineA * Math.min(1, spun * 1.6); Web.line(c, vals, o.cx - o.R * 1.7, o.cx + o.R * 1.7, o.cy, o.R * .9, silk, glow); c.globalAlpha = 1; }
    Web.draw(c, { ...o, drops: dropsA > .05 ? drops : null, alpha: 1 });
    if (dropsA > .05 && dropsA < .95) { /* the drops come in with the Markets scene */ }
    if (agentsA > .02) agents.forEach((ag, k) => {
      // each source hangs over the web on three threads, a small glowing body with a ring; gray when it failed
      const ax = o.cx + (k - (agents.length - 1) / 2) * o.R * .34, ay = o.cy - o.R * (.9 + (k % 3) * .17);
      const col = ag.status === "ok" ? "56 189 248" : "251 191 36";
      c.globalAlpha = agentsA; c.strokeStyle = `rgb(${col} / .3)`; c.lineWidth = 1;
      for (let q = 0; q < 3; q++) { const ang = -Math.PI / 2 + o.rot + ((k * 2 + q * 5) % 16) * Math.PI / 8, fr = .3 + q * .22;
        c.beginPath(); c.moveTo(ax, ay); c.lineTo(o.cx + Math.cos(ang) * o.R * fr, o.cy + Math.sin(ang) * o.R * fr * o.tilt); c.stroke(); }
      c.shadowColor = `rgb(${col})`; c.shadowBlur = glow * 1.6; c.fillStyle = `rgb(${col})`; c.beginPath(); c.arc(ax, ay, 3.5, 0, 7); c.fill(); c.shadowBlur = 0;
      c.strokeStyle = `rgb(${col} / .6)`; c.beginPath(); c.ellipse(ax, ay, 11, 4, -.3, 0, 7); c.stroke();
      if (W >= 680) { c.font = "12px " + getComputedStyle(root).getPropertyValue("--font"); c.fillStyle = `rgb(${col} / .8)`; c.textAlign = "center"; c.fillText(ag.name.replace(/^SEC /, ""), ax, ay - 14); }
      c.globalAlpha = 1; });
    // the last scene: one strand per kind of SEC filing, a node for each filing of the last 30 days (further out =
    // newer; bigger = more that day), the newest day's lit amber. A spider walks out to the newest one as you scroll
    // in, if no other spider is moving (web.js token); with motion off it is simply standing there.
    const strandsA = m("strands");
    if (strandsA > .02 && D.web?.rows.length) {
      const { at } = Web.draw(c, { ...o, alpha: 0, drops: null });   // the same web's geometry
      // the five spokes furthest left (away from the words on the right), top to bottom, spaced one apart
      const left = [...Array(16).keys()].sort((p, q) => at(p, 1)[0] - at(q, 1)[0]).slice(0, 9).sort((p, q) => at(p, 1)[1] - at(q, 1)[1]);
      const SP = [0, 2, 4, 6, 8].map(k => left[k]);
      const today = new Date(D.made + "T12:00:00"), ago = d => (today - new Date(d + "T12:00:00")) / 864e5;
      const groups = {}; D.web.rows.forEach(([t, sid, d]) => { const k = sid + "|" + d; (groups[k] ??= { sid, d, n: 0, ts: [] }).n++; groups[k].ts.push(t); });
      const font = getComputedStyle(root).getPropertyValue("--font");
      c.globalAlpha = strandsA;
      D.web.strands.forEach(([sid, name, n], k) => { const [x, y] = at(SP[k], 1.1), cs = Math.cos(Math.atan2(y - o.cy, x - o.cx));
        c.font = "12px " + font; c.fillStyle = "rgb(203 213 225 / .88)"; c.textAlign = Math.abs(cs) < .2 ? "center" : cs > 0 ? "left" : "right";
        c.fillText(`${name} · ${n}`, x, y + 4); });
      let goal = null;
      Object.values(groups).forEach(g => { const k = D.web.strands.findIndex(x => x[0] === g.sid), fr = .18 + .78 * (1 - Math.min(30, ago(g.d)) / 30);
        const [x, y] = at(SP[k], fr), lit = g.d === D.web.newest, col = lit ? "#00e5b0" : "#8d9396";
        c.fillStyle = col; c.shadowColor = col; c.shadowBlur = lit ? 8 : 0;
        c.beginPath(); c.arc(x, y, Math.min(7, 1.6 + Math.sqrt(g.n) * .9), 0, 7); c.fill(); c.shadowBlur = 0;
        if (lit && (!goal || g.n > goal.n)) goal = { k, fr, n: g.n }; });
      c.globalAlpha = 1;
      if (goal) {
        const walking = strandsA < .999 && !Web.reduce() && Web.spider.take("home");
        if (!walking) Web.spider.give("home");
        const p = walking ? strandsA : 1, fr = (goal.fr - .05) * p,   /* it stops just short, so the lit node shows */ [x, y] = at(SP[goal.k], Math.max(.02, fr)), [x0, y0] = at(SP[goal.k], 0);
        Web.walker(c, x, y, Math.atan2(y - y0, x - x0), p * 40, 1.1, false);
      }
    }
    const cur = f > .5 && next ? i + 1 : i;
    $$(".ladder a").forEach((l, k) => l.setAttribute("aria-current", k === cur));
  };
  const onScroll = () => { if (!raf) raf = requestAnimationFrame(paint); };
  const mo = new MutationObserver(onScroll);
  return { title: "", html, stop: () => { alive = false; Web.spider.give("home"); removeEventListener("scroll", onScroll); removeEventListener("resize", onScroll); mo.disconnect(); },
    after: () => {
      addEventListener("scroll", onScroll, { passive: true }); addEventListener("resize", onScroll);
      mo.observe(root, { attributes: true, attributeFilter: ["data-mode"] });
      requestAnimationFrame(paint);
      const sy = +new URLSearchParams(location.search).get("scroll"); if (sy) later(() => scrollTo(0, sy * innerHeight));   // ?scroll=2: open at the third scene (screenshots)
      $$(".ladder a").forEach(l => l.addEventListener("click", e => { e.preventDefault(); $$(".scene")[+l.dataset.scene].scrollIntoView({ behavior: REDUCE ? "auto" : "smooth" }); }));
    } };
});

// ===================== Markets =====================
// ---- Today: what the rest of the site shows, in one screen: counts, what is far from its own normal, the largest
// companies, the newest research. Then the Big picture block (new since you looked, pins, where to look first).
function farFromNormal() {
  // the latest quarter's operating margin, in standard deviations from the company's own earlier quarters (8+ needed)
  const out = [];
  D.cos.forEach(c => { const q = QS(c.t), r = q["Revenue"], o = q["Operating income"]; if (!r || !o) return;
    const m = r.map(([e, v]) => { const x = o.find(p => p[0] === e); return x && v > 0 ? [e, x[1] / v * 100] : null; }).filter(Boolean);
    if (m.length < 9 || m.some(p => Math.abs(p[1]) > 100)) return;   // a margin past ±100%: revenue too small for the ratio to mean anything
    const past = m.slice(0, -1).map(p => p[1]), last = m[m.length - 1], z = (last[1] - mean(past)) / (sd(past) || 1);
    out.push({ t: c.t, z, what: `operating margin ${last[1].toFixed(1)}% in the quarter to ${fmt.day(last[0])}, against ${mean(past).toFixed(1)}% on average in its ${past.length} quarters before`, link: `#company/${c.t}/income` }); });
  return out.sort((a, b) => Math.abs(b.z) - Math.abs(a.z)).slice(0, 6);
}
function movesFromNormal() {
  // private: the last day's price move, in units of the company's own daily moves over the 90 days before
  if (!ST) return [];
  return D.cos.map(c => { const px = ST.co[c.t]?.px; if (!px || px.length < 92) return null;
    const r = []; for (let i = px.length - 91; i < px.length; i++) if (px[i] != null && px[i - 1] != null) r.push(px[i] / px[i - 1] - 1);
    if (r.length < 60) return null; const last = r[r.length - 1], z = last / (sd(r.slice(0, -1)) || 1);
    return { t: c.t, z, what: `${pct(last)} on ${fmt.day(ST.days[ST.days.length - 1])}, ${Math.abs(z).toFixed(1)} times its usual daily move`, link: `#company/${c.t}/risk` }; })
    .filter(Boolean).sort((a, b) => Math.abs(b.z) - Math.abs(a.z)).slice(0, 6);
}
page("today", "markets", () => {
  const last = D.checks?.[0], wkHigh = D.findings.filter(f => f.s === "high" && f.d >= daysAgo(7)).length;
  const due = D.cos.filter(c => c.due && c.due >= daysAgo(0) && c.due <= daysAgo(-14)).length;
  const storiesWk = Object.values(D.stories || {}).flat().filter(s => s.first.slice(0, 10) >= daysAgo(7)).length;
  const far = farFromNormal(), moves = movesFromNormal();
  const biggest = D.cos.map(c => ({ c, r: ttm(QS(c.t)["Revenue"]), pts: QS(c.t)["Revenue"] })).filter(x => x.r).sort((a, b) => b.r - a.r).slice(0, 8);
  const zRow = x => `<li class="click" data-go="${x.link}"><span class="d">${x.t}</span><span class="t">${esc(x.what)}</span><span class="num ${x.z > 0 ? "up" : "down"}">${x.z > 0 ? "+" : "−"}${Math.abs(x.z).toFixed(1)}σ</span></li>`;
  const cod = chartCandidates(), day = Math.floor(Date.now() / 864e5), pick = cod.length ? cod[day % cod.length] : null;
  const hmHtml = (() => {
    const bySec = {};
    D.cos.forEach(c => (bySec[c.sector] = bySec[c.sector] || []).push(c));
    return `<div class="section-head"><h2 class="display d2">Sector heatmap</h2><span class="note">Click any company to open its Argus Workspace${PRIVATE ? " · coloured by 1Y return" : " · amber dot = high finding"}</span></div>` +
      Object.entries(bySec).map(([sec, list]) => `<div class="hm-sec"><h4>${esc(sec)} (${list.length})</h4><div class="hm-grid">${list.map(c => {
        const ret = ST?.co?.[c.t]?.return_1y;
        const bg = ret != null ? `background:color-mix(in srgb, var(${ret >= 0 ? "--up" : "--down"}) ${Math.round(12 + 34 * Math.min(1, Math.abs(ret) / 0.5))}%, var(--surface))` : "background:var(--surface)";
        const val = ret != null ? `<span class="hm-v ${ret >= 0 ? "up" : "down"}">${ret >= 0 ? "+" : "−"}${Math.abs(ret * 100).toFixed(1)}%</span>` : `<span class="hm-v flat">${c.n} sig</span>`;
        return `<a class="hm-tile" href="#company/${esc(c.t)}" style="${bg}" title="${esc(c.name)}"><span class="hm-t"><span>${esc(c.t)}</span>${c.top === "high" ? '<i class="hm-dot" title="High-strength finding"></i>' : ""}</span>${val}</a>`;
      }).join("")}</div></div>`).join("");
  })();
  const html = head(crumbOf("markets", "Today"), "Today", "What the rest of the site shows, on one screen. Then: new since you last looked, your pinned companies and where to look first.") +
    askBox("", "askToday") + `<div class="counts">${PRIVATE ? `<a href="#notes"><b>${last ? last.new.length : 0}</b><span>new in the last check${last ? `, ${fmt.day(last.day)}` : ""}</span></a>` : ""}
      <a href="#library"><b>${wkHigh}</b><span>high findings this week</span></a><a href="#calendar"><b>${due}</b><span>reports due in 14 days</span></a>
      <a href="#company/${D.cos[0].t}/news"><b>${storiesWk}</b><span>news stories this week</span></a></div>
    ${hmHtml}
    <div class="two-col" style="margin-top:var(--s7)"><div>
      <div class="block"><h3>Furthest from their own normal</h3>${far.length ? `<ul class="rows">${far.map(zRow).join("")}</ul>` : missing("Not enough quarters saved yet.")}
        <p class="note">σ: how many standard deviations the latest quarter sits from the company's own earlier quarters. Unusual, not good or bad. Companies with a margin past ±100% in any quarter are left out (their revenue is too small for the ratio to mean anything).</p></div>
      ${PRIVATE && moves.length ? `<div class="block"><h3>The last day's moves, against each company's usual</h3><ul class="rows">${moves.map(zRow).join("")}</ul>
        <p class="note">The last close's change ÷ the standard deviation of its daily changes over the 90 days before. ${PX} closes, private copy.</p></div>` : ""}
    </div><aside>
      <h3>Largest by revenue, last 4 quarters</h3><ul class="rows bigco">${biggest.map(x => `<li class="click" data-go="#company/${x.c.t}/income"><span class="d">${x.c.t}</span><span class="t">${big(x.r)}</span><span class="sp">${spark(x.pts.map(p => p[1]), "l", null, 22)}</span></li>`).join("")}</ul>
      <h3 style="margin-top:var(--s6)">Latest research</h3><ul class="rows">${(D.checks || []).slice(0, 3).map(c => `<li class="click" data-go="#notes/${c.day}"><span class="d">${fmt.day(c.day)}</span><span class="t">Daily note: ${c.new.length} new</span></li>`).join("")}
        ${pick ? `<li class="click" data-go="#chart"><span class="d">Today</span><span class="t">Chart of the day: ${esc(pick.title)}</span></li>` : ""}</ul>
    </aside></div>` + legal("SEC XBRL company facts and the crawler's findings" + (PRIVATE ? `; ${PX} closes (private)` : "") + ".") +
    `<div class="section-head"><h2 class="display d2">Where to look</h2></div>`;
  return { title: "Today", html };
}, ["big"]);

// each panel's kind, for the Dashboards filter row
const panelKind = title => /Insider/.test(title) ? "Insiders" : /Reports due/.test(title) ? "Filings" : /News/.test(title) ? "News"
  : /SPY|Paper|Event study/.test(title) ? "Prices and research" : "Findings";
function panel(title, fig, sub, sentence, chart, src) {
  return `<div class="pnl dash-p" data-k="${panelKind(title)}"><h3>${title}</h3><div class="fig">${fig}${sub ? ` <small>${sub}</small>` : ""}</div><p>${sentence}</p>${chart || ""}<p class="src">${src}</p></div>`;
}
page("dashboards", "markets", () => {
  const wk = D.findings.filter(f => f.d >= daysAgo(7)).length, prev = D.findings.filter(f => f.d >= daysAgo(14) && f.d < daysAgo(7)).length;
  const buys = D.cos.reduce((s, c) => s + c.buys, 0), sales = D.cos.reduce((s, c) => s + c.sales, 0);
  const due = D.cos.filter(c => c.due && c.due >= daysAgo(0) && c.due <= daysAgo(-14));
  const kinds = {}; D.findings.forEach(f => kinds[f.kind] = (kinds[f.kind] || 0) + 1);
  const ks = Object.entries(kinds).sort((a, b) => b[1] - a[1]);
  const storiesWk = Object.values(D.stories).flat().filter(s => s.first.slice(0, 10) >= daysAgo(7)).length;
  const ps = [
    panel("Findings this week", wk, (wk - prev >= 0 ? "+" : "−") + Math.abs(wk - prev), `${wk} findings dated in the last 7 days, against ${prev} the 7 days before.`, bars(weekly.slice(-20), false), "Findings, by the date of the event."),
    panel("High strength", counts.high, `of ${counts.all}`, "Findings the rules rate high. Each one names the rule and the numbers that set it.", "", "Findings."),
    panel("Insider trades, 12 months", `${buys} <small class="up">buys</small> · ${sales} <small class="down">sales</small>`, "", "Open-market Form 4 lines saved across the watchlist. Saved Form 4s are capped per company, so not a complete history.", `<div class="split" role="img" aria-label="${buys} buys and ${sales} sales"><span class="up-bg" style="flex:${buys}"></span><span class="down-bg" style="flex:${sales}"></span></div><p class="note">Buys ${(100 * buys / ((buys + sales) || 1)).toFixed(1)}% of the trades, sales ${(100 * sales / ((buys + sales) || 1)).toFixed(1)}%.</p>`, "SEC Form 4."),
    panel("Reports due in 14 days", due.length, "", due.length ? due.slice(0, 6).map(c => c.t).join(", ") + (due.length > 6 ? " …" : "") : "No 10-Q or 10-K is expected in the next two weeks.", "", "Estimated from each company's last report and its filer category."),
    panel("Kinds of finding", ks.length, "", ks.slice(0, 4).map(([k, n]) => `${esc(k)} ${n}`).join(" · "), bars(ks.map(k => k[1]), false, 40), "Findings, grouped by the source they read."),
    panel("News stories this week", storiesWk, "", "Headlines about watched companies, copies of one story counted once. Titles and links only.", "", sourceCredit("GDELT") + (NEWS2 ? ` and ${NEWS2} (private)` : "") + "."),
  ];
  if (ST) {
    const spy = ST.spy.filter(v => v != null), r1 = spy.length > 1 ? spy[spy.length - 1] / spy[0] - 1 : null;
    ps.push(panel("SPY, 1 year", pct(r1), "", "The benchmark every return here is measured against.", spark(spy), `${PX} daily closes (private copy only).`));
  }
  // PRIVATE BEGIN
  if (D.paper?.backtest?.summary?.days > 1) { const s = D.paper.backtest.summary;
    ps.push(panel('Paper backtest <span class="sim bt">Simulated, past data</span>', pct(s.return), `SPY ${pct(s.spy_return)}`, `${s.opened} simulated positions over ${s.first} to ${s.last}, by written rules.`, spark(D.paper.backtest.equity.map(e => e.equity)), "data/paper/backtest (private copy only).")); }
  // PRIVATE END
  if (D.study?.development) { const ok = Object.values(D.study.development).filter(w => w[5] && !w[5].too_small).length;
    ps.push(panel("Event study", ok, `of ${Object.keys(D.study.development).length} kinds`, "Kinds of finding with 30+ events in the development years (5-day window).", "", "research/event_study.py (private copy only).")); }
  return { title: "Dashboards", html: `<div class="page-head center"><p class="crumb">${crumbOf("markets", "Dashboards")}</p><h1 class="display d1">Dashboards</h1><p class="lede">${ps.length} panels. Each one shows one figure, says what happened, and names its source.</p></div>
    <div class="wall-stage"><div class="wall">${ps.slice(0, 9).join("")}</div></div><p class="note center">Hover the wall to straighten it.</p>
    <div class="section-head"><h2 class="display d2">All dashboards</h2></div>
    <div class="filters" id="dashF">${[["All", ps.length], ...Object.entries(ps.reduce((m, p) => { const k = p.match(/data-k="([^"]+)"/)[1]; m[k] = (m[k] || 0) + 1; return m; }, {}))].map(([k, n]) =>
      `<button type="button" data-k="${k}" aria-pressed="${k === "All"}">${k === "All" ? "Every kind" : k}<b>${n}</b></button>`).join("")}</div>
    <div class="grid3" id="dashAll">${ps.join("")}</div>`, after: () => {
      $("#dashF").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; $$("#dashF button").forEach(x => x.setAttribute("aria-pressed", x === b));
        $$("#dashAll .pnl").forEach(p => p.hidden = b.dataset.k !== "All" && p.dataset.k !== b.dataset.k); }); } };
});

// ---- Calendar: the watched companies' expected reports (SEC deadlines) and the official release calendars (Fed,
// EIA; FINRA on the private copy), with a live countdown to the next one and a strip of the coming weeks
// a New York wall-clock time as a moment: the offset (EST or EDT) is read from the browser's own time-zone data
function nyTime(d, hhmm) {
  const [h, m] = hhmm.split(":").map(Number), guess = Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10), h + 5, m);
  const nyHour = +new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", hour: "numeric", hourCycle: "h23" }).format(guess);
  return new Date(guess - (nyHour - h) * 36e5);
}
const CAL_KINDS = [["all", "Everything"], ["10-Q", "10-Q"], ["10-K", "10-K"], ["fed", "The Fed"], ["eia", "Energy"], ...(PRIVATE ? [["fred", "Data releases"], ["finra", "FINRA"]] : [])];
// FRED's release calendar: asked from this Mac's server when the Calendar opens (private copy), kept in memory only
let fredDates = null, calRedraw = false;   // null: not asked yet; {status, rows}
page("calendar", "markets", (wk) => {
  const today = daysAgo(0), until = daysAgo(-56);
  const filings = D.cos.filter(c => c.due && c.due >= today && c.due <= until).map(c => ({ d: c.due, time: null, kind: c.dueForm, t: c.t,
    what: `${esc(coBy[c.t]?.name || c.t)}: ${c.dueForm} expected`, note: `for the period ending ${c.duePeriod ? fmt.day(c.duePeriod) : "?"}; the SEC deadline, by the end of the day`, label: c.sector }));
  const sched = (D.sched || []).filter(e => e.d >= today).map(e => ({ ...e, what: esc(e.what), label: { fed: "Federal Reserve", ecb: "ECB", boe: "Bank of England", eia: D.eiaCredit, finra: "FINRA" }[e.kind] }));
  const fred = (fredDates?.rows || []).filter(r => r.date >= today && r.date <= until).map(r => ({ d: r.date, time: null, kind: "fred", what: esc(r.name),
    note: "the day FRED lists for it (dates come from each agency and can move; no time listed)", label: "FRED", src: `https://fred.stlouisfed.org/release?rid=${r.id}` }));
  const items = [...filings, ...sched, ...fred].sort((a, b) => a.d.localeCompare(b.d) || (a.time || "99").localeCompare(b.time || "99"));
  // when each one happens: a published time in New York; a filing deadline at the end of its day; otherwise the day's start
  const at = e => e.time ? nyTime(e.d, e.time) : nyTime(e.d, e.t ? "23:59" : "00:00");
  const next = items.find(e => at(e) > Date.now());
  const monday = d => { const x = new Date(d + "T12:00:00Z"); x.setUTCDate(x.getUTCDate() - ((x.getUTCDay() + 6) % 7)); return x.toISOString().slice(0, 10); };
  const weeks = []; for (let k = 0; k < 8; k++) { const x = new Date(monday(today) + "T12:00:00Z"); x.setUTCDate(x.getUTCDate() + 7 * k); weeks.push(x.toISOString().slice(0, 10)); }
  const endOf = w => { const e = new Date(w + "T12:00:00Z"); e.setUTCDate(e.getUTCDate() + 6); return e.toISOString().slice(0, 10); };
  let week = weeks.includes(wk) ? wk : next && weeks.includes(monday(next.d)) ? monday(next.d) : weeks[0], kind = "all";   // opens on the next event's week
  const list = () => { const xs = items.filter(i => i.d >= week && i.d <= endOf(week) && (kind === "all" || i.kind === kind));
    return xs.map(i => `<li${i.t ? ` class="click" data-go="#company/${i.t}/ahead"` : ""}><span class="d when">${fmt.day(i.d)}${i.time ? `<br><span class="note">${i.time} ET</span>` : ""}</span>
      <div><span class="t">${i.t ? `<b>${i.t}</b> ` : ""}${i.what}</span><span class="note"> ${esc(i.note)}</span></div>
      <span class="note">${i.src ? `<a href="${esc(i.src)}" target="_blank" rel="noopener">${esc(i.label)} ↗</a>` : esc(i.label)}</span></li>`).join("")
      || `<li><span></span><span class="note">Nothing of this kind that week.</span></li>`; };
  const html = `<div class="page-head center"><p class="crumb">${crumbOf("markets", "Calendar")}</p><h1 class="display d1">Calendar</h1>
      <p class="lede">What's due in the next eight weeks: the watched companies' expected reports, the Fed's meetings and EIA's weekly releases${D.names?.shorts?.cal || ""}. Times in New York.</p>
      ${next ? `<p class="cap" style="margin-top:var(--s6)">Next</p><div class="count" id="countdown">–</div>
      <h2 class="next-ev">${next.t ? `<b>${next.t}</b> ` : ""}${next.what}</h2><p class="note">${fmt.day(next.d)}${next.time ? `, ${next.time} ET` : ""}. ${esc(next.note)}</p>` : ""}
      ${D.daily ? `<p class="note">Our own check runs every day at ${D.daily} on this Mac.</p>` : ""}
      ${PRIVATE ? `<p class="note" id="fredNote">${fredDates === null ? "Asking FRED for the data release dates…" : fredDates.status === "ok" ? `Data releases from FRED's release calendar, fetched ${fmt.day(fredDates.fetched.slice(0, 10))} and kept in memory only. ${FRED_NOTICE}`
        : `No data release dates: ${fredDates.status === "no key" ? "there's no FRED key in .env" : "FRED didn't answer, or the page isn't served by python3 argus_crawler.py --serve"}.`}</p>` : ""}</div>
    ${items.length ? `<div class="week" id="week">${weeks.map(w => { const n = items.filter(i => i.d >= w && i.d <= endOf(w)).length;
        return `<button type="button" data-w="${w}" aria-pressed="${w === week}">Week of<b>${fmt.day(w)}</b><span class="note">${n} event${n === 1 ? "" : "s"}</span></button>`; }).join("")}</div>
    <div class="filters" id="calF" style="margin:var(--s5) 0 var(--s4)">${CAL_KINDS.map(([k, l]) => `<button type="button" data-k="${k}" aria-pressed="${k === kind}">${l}<b>${k === "all" ? items.length : items.filter(i => i.kind === k).length}</b></button>`).join("")}</div>
    <ul class="rows cal" id="calList">${list()}</ul>` : missing("Nothing scheduled in the next eight weeks.")}` +
    legal(`Company reports: the SEC's deadline worked out from each company's last report and filer category (40 days after the quarter for a 10-Q, 60 after the year for a 10-K for large accelerated filers, longer for smaller ones); a company can file earlier, and none of these dates were announced by the companies. The Fed, EIA${PRIVATE ? " and FINRA" : ""} dates are copied from their own published calendars (checked 2026-12-12, each row links to its page); past the last date they publish, nothing is shown.`);
  let timer;
  const redraw = calRedraw; calRedraw = false;   // only the redraw when FRED's dates arrive keeps the scroll
  return { title: "Calendar", html, keepScroll: redraw, stop: () => clearInterval(timer), after: () => {
    if (PRIVATE && fredDates === null) live("/api/release-dates").then(d => { fredDates = d; if (location.hash.startsWith("#calendar")) { calRedraw = true; route(); } });
    if (next) { const end = at(next);
      const tick = () => { const left = Math.max(0, Math.floor((end - Date.now()) / 1000)), d = Math.floor(left / 86400), h = Math.floor(left % 86400 / 3600), m = Math.floor(left % 3600 / 60), sec = left % 60;
        const el = $("#countdown"); if (el) el.textContent = `${d}d ${String(h).padStart(2, "0")}h ${String(m).padStart(2, "0")}m ${String(sec).padStart(2, "0")}s`; };
      tick(); if (!Web.STILL) timer = setInterval(tick, 1000); }
    $("#week")?.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; week = b.dataset.w; $$("#week button").forEach(x => x.setAttribute("aria-pressed", x === b)); $("#calList").innerHTML = list(); });
    $("#calF")?.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; kind = b.dataset.k; $$("#calF button").forEach(x => x.setAttribute("aria-pressed", x === b)); $("#calList").innerHTML = list(); });
  } };
});
// ---- Companies: the watchlist web, then a sortable table ----
let coColour = null;
const dayMove = t => { const px = ST?.co[t]?.px; if (!px || px.length < 2) return null; const a = px[px.length - 2], b = px[px.length - 1]; return a && b ? b / a - 1 : null; };
const dot = v => `<svg width="10" height="10" aria-hidden="true"><circle cx="5" cy="5" r="4" fill="${v}"/></svg>`;
const coLegend = () => (coColour ??= ST ? "move" : "findings") === "move"
  ? `<span>${dot("var(--up)")}Up on ${fmt.day(ST.days[ST.days.length - 1])} (+)</span><span>${dot("var(--down)")}Down (−)</span><span>${dot("#6b7075")}No close saved</span><span class="note">${PX} closes, private copy</span>`
  : `<span>${dot("var(--amber)")}Has a high finding</span><span>${dot("#a3a8aa")}Has findings</span><span>${dot("#555b60")}None</span>`;
let coSort = { k: "n", dir: -1 }, coSec = "All", coQ = "";
function coTable() {
  const rows = D.cos.filter(c => (coSec === "All" || c.sector === coSec) && (!coQ || (c.t + " " + c.name).toLowerCase().includes(coQ))).sort((a, b) => { const k = coSort.k, x = a[k] ?? -Infinity, y = b[k] ?? -Infinity; return (x > y ? 1 : x < y ? -1 : 0) * coSort.dir || a.t.localeCompare(b.t); });
  const r1 = t => ST?.co[t]?.return_1y;
  const th = (k, label, n) => `<th data-sort="${k}" class="${n ? "n" : ""}" aria-sort="${coSort.k === k ? (coSort.dir > 0 ? "ascending" : "descending") : "none"}">${label}</th>`;
  return `<p class="note">Showing ${rows.length} of ${D.cos.length} companies</p><table class="co-table"><thead><tr><th></th>${th("t", "Company")}${th("sector", "Sector")}${th("n", "Findings", 1)}${th("buys", "Insider buys", 1)}${th("sales", "Sales", 1)}${th("due", "Next report")}${ST ? th("r1", "1 year", 1) : ""}</tr></thead><tbody>` +
    rows.map((c, i) => `<tr class="click" data-go="#company/${c.t}"><td class="idx">${i + 1}</td><td><span class="tk">${c.t}</span> ${esc(c.name)}</td><td>${esc(c.sector)}</td><td class="n">${c.n} ${c.top ? strength(c.top) : ""}</td><td class="n up">${c.buys}</td><td class="n down">${c.sales}</td><td>${c.due ? fmt.day(c.due) + " " + (c.dueForm || "") : "unknown"}</td>${ST ? `<td class="n ${dirc(r1(c.t))}">${pct(r1(c.t))}</td>` : ""}</tr>`).join("") + "</tbody></table>";
}
page("companies", "markets", () => {
  D.cos.forEach(c => c.r1 = ST?.co[c.t]?.return_1y ?? null);
  const html = head(crumbOf("markets", "Companies"), "Companies", `The ${D.cos.length} watched companies on one web: each spoke a sector, each drop a company${ST ? ", coloured by the last day's move or by its findings (switch below the web)" : ", amber when it has a high finding"}.`) +
    `<section class="hub co-web"><canvas id="coCv" aria-label="The watchlist as a web: one spoke per sector"></canvas><div class="tip web-tip" id="webLabels" hidden></div></section>
     ${ST ? `<div class="filters center-row" id="coColour"><button type="button" data-k="move" aria-pressed="${coColour === "move"}">The last day's move</button><button type="button" data-k="findings" aria-pressed="${coColour === "findings"}">Findings</button></div>` : ""}
     <div class="legend center-row" id="coLegend">${coLegend()}</div>
     <div class="section-head"><h2 class="display d2">Every company</h2><span class="note">Click a heading to sort. Insider lines are the last 12 months of saved Form 4s.</span></div>
     <div class="searchbox"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></svg><input id="coSearch" placeholder="Search by ticker or name" aria-label="Search companies" value="${esc(coQ)}"></div>
     <div class="filters" id="secF">${["All", ...D.sectors.filter(x => D.cos.some(c => c.sector === x))].map(x => `<button type="button" aria-pressed="${x === coSec}" data-s="${esc(x)}">${x === "All" ? "All sectors" : esc(x)}<b>${x === "All" ? D.cos.length : D.cos.filter(c => c.sector === x).length}</b></button>`).join("")}</div>
     <div id="coTable">${coTable()}</div>
     <div class="section-head"><h2 class="display d2">As cards</h2><span class="note">Click a card to filter the filings by it.</span></div>`;
  let sp;
  return { title: "Companies", html, stop: () => sp?.stop(), after: () => {
    $("#coTable").addEventListener("click", e => { const th = e.target.closest("th[data-sort]"); if (!th) return; e.stopPropagation();
      coSort = { k: th.dataset.sort, dir: coSort.k === th.dataset.sort ? -coSort.dir : -1 }; $("#coTable").innerHTML = coTable(); });
    $("#coSearch").addEventListener("input", e => { coQ = e.target.value.trim().toLowerCase(); $("#coTable").innerHTML = coTable(); });
    $("#secF").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; coSec = b.dataset.s; $$("#secF button").forEach(x => x.setAttribute("aria-pressed", x === b)); $("#coTable").innerHTML = coTable(); });
    const secs = D.sectors.filter(s => D.cos.some(c => c.sector === s));
    const spokes = Math.max(secs.length, 3), drops = [];
    secs.forEach((s, i) => D.cos.filter(c => c.sector === s).forEach((c, j, all) => drops.push({ spoke: i, at: .3 + .65 * (j + 1) / (all.length + 1), t: c.t })));
    // the drops' colour: findings (amber for a high one) or, on the private copy, the last day's move (teal up, orange down)
    const colour = () => { const css = getComputedStyle(root), up = css.getPropertyValue("--up").trim(), down = css.getPropertyValue("--down").trim(), amber = css.getPropertyValue("--amber").trim();
      drops.forEach(dp => { const c = coBy[dp.t], m = dayMove(dp.t);
        dp.colour = coColour === "move" ? (m == null ? "#6b7075" : m >= 0 ? up : down) : c.top === "high" ? amber : c.n ? "#a3a8aa" : "#555b60"; }); };
    colour();
    $("#coColour")?.addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; coColour = b.dataset.k;
      $$("#coColour button").forEach(x => x.setAttribute("aria-pressed", x === b)); $("#coLegend").innerHTML = coLegend(); colour(); sp?.redo(); });
    let hits = [];
    sp = Web.spin($("#coCv"), (c, W, H, t) => {
      colour();   // each draw: a switch of colouring or of dark/light mode takes effect at once
      const res = Web.draw(c, { cx: W / 2, cy: H / 2, R: Math.min(W, H) * .4, spokes, rings: 9, seed: 21, t, tint: "56 189 248", rot: 0, drops, labels: secs });
      hits = res.hits;
    });
    const cv = $("#coCv"), lab = $("#webLabels");
    const near = ev => { const r = cv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
      return hits.map(h => ({ h, d: Math.hypot(h.x - x, h.y - y) })).filter(o => o.d < 10).sort((a, b) => a.d - b.d)[0]?.h; };
    cv.addEventListener("mousemove", ev => { const h = near(ev); cv.style.cursor = h ? "pointer" : "";
      if (!h) { lab.hidden = true; return; } const c = coBy[h.dp.t];
      lab.hidden = false; lab.style.left = h.x + 12 + "px"; lab.style.top = h.y - 10 + "px";
      const m = dayMove(c.t);
      lab.innerHTML = `<b>${c.t}</b> ${esc(c.name)}<br>${m != null ? `<span class="${dirc(m)}">${pct(m)}</span> on ${fmt.day(ST.days[ST.days.length - 1])}<br>` : ""}<span class="note">${c.n} finding${c.n === 1 ? "" : "s"}${c.top ? ", strongest " + c.top : ""}</span>`; });
    cv.addEventListener("mouseleave", () => lab.hidden = true);
    cv.addEventListener("click", ev => { const h = near(ev); if (h) location.hash = "#company/" + h.dp.t; });
  } };
}, ["companies"]);

// ---- one company: header, then one row of tabs. Overview holds the Workspace (chart, findings rail, signal timeline) ----
const TABS = Routes.companyTabs(PRIVATE);
// Deep-dive blocks tagged with data-ws="<tab>" in view.py, parsed once per company into a <template> so switching
// tabs never re-parses the whole company HTML.
const _wsTpl = new Map();
function wsBlocks(t, key) {
  if (!window.deepDiveHtml) return "";
  let tpl = _wsTpl.get(t);
  if (!tpl) {
    tpl = document.createElement("template");
    tpl.innerHTML = window.deepDiveHtml(t) || "";
    _wsTpl.set(t, tpl);
  }
  const nodes = tpl.content.querySelectorAll(`[data-ws="${CSS.escape(key)}"]`);
  if (!nodes.length) return "";
  return `<div class="dd-grid">${[...nodes].map(b => b.outerHTML).join("")}</div>`;
}
// money of any size: $1.2B, $34M, $560K, $900
const usd = v => v == null ? "–" : Math.abs(v) >= 1e6 ? big(v) : (v < 0 ? "−" : "") + "$" + (Math.abs(v) >= 1e3 ? (Math.abs(v) / 1e3).toFixed(0) + "K" : Math.abs(v).toFixed(0));
const shares = v => v == null ? "–" : v >= 1e9 ? (v / 1e9).toFixed(2) + "B" : v >= 1e6 ? (v / 1e6).toFixed(1) + "M" : v >= 1e3 ? (v / 1e3).toFixed(1) + "K" : String(Math.round(v));
// ---- insiders: every open-market buy and sale in the last year, by month and one by one
function insidersTab(t) {
  const xs = D.trades?.[t] || [];
  if (!xs.length) return missing(`No open-market insider buys or sales saved for ${t} in the last year. Grants, option exercises and gifts aren't counted.`) + legal("SEC Form 4.");
  const buys = xs.filter(x => x.buy), sales = xs.filter(x => !x.buy), sum = a => a.reduce((s, x) => s + (x.v || 0), 0);
  const planned = sales.filter(x => x.plan).length, people = new Set(xs.map(x => x.who)).size;
  // twelve months of bars: sales hang down in the "down" colour, buys stand up in the "up" colour
  const months = []; for (let k = 11; k >= 0; k--) { const d = new Date(); d.setUTCDate(1); d.setUTCMonth(d.getUTCMonth() - k); months.push(d.toISOString().slice(0, 7)); }
  const per = months.map(m => ({ m, b: sum(buys.filter(x => x.d.startsWith(m))), s: sum(sales.filter(x => x.d.startsWith(m))) }));
  const top = Math.max(1, ...per.map(p => Math.max(p.b, p.s))), W = 560, H = 190, mid = 95, bw = W / 12;
  const svg = `<svg class="qchart" viewBox="0 0 ${W} ${H + 18}" role="img" aria-label="Insider buys and sales by month, by value"><line class="zero" x1="0" x2="${W}" y1="${mid}" y2="${mid}"/>${per.map((p, i) => {
    const x = i * bw + bw * .2, w = bw * .6, hb = (mid - 12) * p.b / top, hs = (mid - 12) * p.s / top, lab = new Date(p.m + "-15").toLocaleDateString("en-US", { month: "short", timeZone: "UTC" });
    return (p.b ? `<rect class="qb up" x="${x}" y="${mid - hb}" width="${w}" height="${Math.max(1, hb)}"><title>${lab}: bought ${usd(p.b)}</title></rect>` : "") +
      (p.s ? `<rect class="qb neg" x="${x}" y="${mid}" width="${w}" height="${Math.max(1, hs)}"><title>${lab}: sold ${usd(p.s)}</title></rect>` : "") +
      (i % 2 === 1 ? `<text class="axis" x="${x + w / 2}" y="${H + 14}" text-anchor="middle">${lab}</text>` : ""); }).join("")}</svg>`;
  const shown = xs.slice(0, 100);
  const left = `<div class="block"><h3>By month, by value</h3>${svg}<p class="note">Buys above the line, sales below, each month's total value.</p></div>
    <div class="block"><h3>Each trade</h3><table><thead><tr><th>Traded</th><th>Who</th><th></th><th class="n">Shares</th><th class="n">Price</th><th class="n">Value</th><th></th></tr></thead><tbody>${shown.map(x =>
      `<tr><td>${fmt.day(x.d)}</td><td>${esc(x.who)}<div class="note">${esc(x.role || "")}</div></td><td class="${x.buy ? "up" : "down"}">${x.buy ? "Buy" : "Sale"}${x.plan && !x.buy ? ' <span class="note">plan</span>' : ""}</td>
       <td class="n">${shares(x.sh)}</td><td class="n">${x.px ? "$" + x.px.toFixed(2) : "–"}</td><td class="n">${usd(x.v)}</td><td>${x.link ? `<a href="${esc(x.link)}" target="_blank" rel="noopener">Form 4 ↗</a>` : ""}</td></tr>`).join("")}</tbody></table>
      ${xs.length > shown.length ? `<p class="note">The newest ${shown.length} of ${xs.length}.</p>` : ""}</div>`;
  const right = `<h3>Key figures</h3>` + kf([["Open-market buys", `<b class="up">${buys.length}</b>`], ["Bought", usd(sum(buys))], ["Sales", `<b class="down">${sales.length}</b>`], ["Sold", usd(sum(sales))],
      ["People trading", people], ["Sales under a 10b5-1 plan", sales.length ? `${planned} of ${sales.length}` : "–"]]) +
    `<p class="note">A 10b5-1 plan is a schedule of trades set up in advance; the filing says when a sale was made under one. The last 12 months of saved Form 4s, which are capped per company: never a complete history.</p>`;
  return `<div class="two-col"><div>${left}</div><aside>${right}</aside></div>` + legal("SEC Form 4, as filed. Trade dates, not filing dates.");
}
// ---- funds: what the big investment managers reported holding at the last two quarter ends (Form 13F)
function ownersTab(t) {
  const o = D.owners?.[t];
  if (!o || !o.filers) return missing(`No Form 13F holdings matched for ${t}: its CUSIP wasn't found in the saved quarters.`) + legal("SEC Form 13F data sets.");
  const ch = (a, b) => a != null && b ? a / b - 1 : null, topMax = Math.max(...o.top.map(h => h.shares));
  const left = `<div class="block"><h3>The ten largest holders at ${fmt.day(o.period)}</h3><table><thead><tr><th>Fund</th><th class="n">Shares</th><th></th><th class="n">Value</th><th class="n">Since ${fmt.day(o.before)}</th></tr></thead><tbody>${o.top.map(h =>
      `<tr><td>${esc(h.name)}</td><td class="n">${shares(h.shares)}</td><td style="width:22%"><span class="hbar" style="width:${(100 * h.shares / topMax).toFixed(1)}%"></span></td><td class="n">${usd(h.value)}</td>
       <td class="n ${dirc(ch(h.shares, h.shares_before))}">${h.shares_before ? pct(ch(h.shares, h.shares_before)) : "new"}</td></tr>`).join("")}</tbody></table>
      <p class="note">"New": not reported at the quarter before. Value as the fund reported it, at the quarter end.</p></div>`;
  const right = `<h3>Key figures</h3>` + kf([["Funds reporting it", o.filers.toLocaleString()], [`At ${fmt.day(o.before)}`, (o.filers_before || 0).toLocaleString()],
      ["Shares they held", shares(o.shares)], ["Change in a quarter", pct(ch(o.shares, o.shares_before))]]) +
    `<p class="note">Form 13F is filed by managers with $100M+ in US stocks, up to 45 days after each quarter, so it shows the quarter end, not today. Long positions only. ${o.left_out ? `${o.left_out} filings whose value per share was far from everyone else's were left out as likely typing errors.` : ""}</p>`;
  return `<div class="two-col"><div>${left}</div><aside>${right}</aside></div>` + legal("SEC Form 13F data sets; the company's CUSIP from its own 13G/13D filings.");
}
// ---- short selling (private only): two different measures, never mixed up. Their words come from D.names.shorts,
// which only the private copy has, so the public page never names them.
function shortsTab(t) {
  const N = D.names?.shorts;
  if (!PRIVATE || !N) return privateOnly("This data's terms allow personal use only, so it shows on the private copy only.");
  const s = D.shorts?.[t];
  if (!s || (!s.vol.length && !s.si.length)) return missing(N.none);
  const v = s.vol, si = s.si, lastSi = si[si.length - 1], avg = v.length ? mean(v.map(p => p[1])) : null;
  const left = `<div class="block"><h3>${N.vol}</h3>${v.length > 1 ? `<div class="chart-host" id="svChart"></div>` : missing("Fewer than two days saved.")}<p class="note">${N.volNote}</p></div>
    <div class="block"><h3>${N.si}</h3>${si.length ? `<table><thead><tr><th>Settlement date</th><th class="n">Shares sold short</th><th class="n">Change</th><th class="n">Days to cover</th></tr></thead><tbody>${[...si].reverse().map(([d, n, b, dtc]) =>
      `<tr><td>${fmt.day(d)}</td><td class="n">${shares(n)}</td><td class="n">${b ? pct(n / b - 1) : "–"}</td><td class="n">${dtc == null ? "–" : dtc.toFixed(1)}</td></tr>`).join("")}</tbody></table>` : missing(N.noSi)}<p class="note">${N.siNote}</p></div>`;
  const right = `<h3>Key figures</h3>` + kf([[N.volShare, v.length ? size(v[v.length - 1][1]) : "–"], [`Average, ${v.length} days`, size(avg)],
      [N.siLatest, lastSi ? shares(lastSi[1]) : "–"], ["Days to cover", lastSi?.[3] == null ? "–" : lastSi[3].toFixed(1)]]);
  return { html: `<div class="two-col"><div>${left}</div><aside>${right}</aside></div>` + legal(N.src),
    after: () => v.length > 1 && lineChart($("#svChart"), { dates: v.map(p => p[0]), series: [{ name: t, values: v.map(p => p[1] * 100), cls: "price" }], height: 220, label: `${t}: ${N.vol}, %` }) };
}


// ---- the quarterly numbers (SEC XBRL): one bar per quarter; a quarter worked out as the year minus nine months is
// drawn hollow and footnoted, a loss in the "down" colour with its sign. Values in billions or millions.
const QS = t => D.q?.[t]?.s || {};
const big = v => v == null ? "–" : (v < 0 ? "−" : "") + "$" + (Math.abs(v) >= 1e9 ? (Math.abs(v) / 1e9).toFixed(Math.abs(v) >= 1e11 ? 0 : 1) + "B" : (Math.abs(v) / 1e6).toFixed(0) + "M");
const qLabel = e => { const d = new Date(e + "T12:00:00Z"); return d.toLocaleDateString("en-US", { month: "short", timeZone: "UTC" }) + " ’" + String(d.getUTCFullYear()).slice(2); };
// the quarterly bars as one SVG. opts.hi: share a top with another chart; opts.line: points [[end, value]] drawn as a
// silver line over the bars, matched to the bars by quarter end (a quarter without a value leaves a gap)
function qSvg(pts, label, opts = {}) {
  const W = 560, H = 170, m = { t: 18, b: 26, l: 4, r: 4 }, vals = pts.map(p => p[1]), hi = Math.max(0, opts.hi ?? 0, ...vals), lo = Math.min(0, ...vals);
  const y = v => m.t + (H - m.t - m.b) * (hi - v) / ((hi - lo) || 1), bw = (W - m.l - m.r) / pts.length;
  const bars = pts.map((p, i) => { const x = m.l + i * bw + bw * .18, w = bw * .64, y0 = y(0), y1 = y(p[1]), last = i === pts.length - 1;
    const cls = p[1] < 0 ? "neg" : last ? "last" : "";
    return `<rect class="qb ${cls} ${p[2] ? "der" : ""}" x="${x.toFixed(1)}" y="${Math.min(y0, y1).toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(1, Math.abs(y1 - y0)).toFixed(1)}"><title>${qLabel(p[0])}: ${big(p[1])}${p[2] ? " (year minus nine months)" : ""}</title></rect>` +
      (i % 2 === pts.length % 2 || last ? `<text class="axis" x="${(x + w / 2).toFixed(1)}" y="${H - 8}" text-anchor="middle">${qLabel(p[0])}</text>` : "") +
      (last && !opts.line ? `<text class="vlab" x="${(x + w / 2).toFixed(1)}" y="${(Math.min(y0, y1) - 5).toFixed(1)}" text-anchor="middle">${big(p[1])}</text>` : ""); }).join("");
  let line = "";
  if (opts.line) {
    const at = Object.fromEntries(opts.line.map(p => [p[0], p[1]]));
    const segs = []; let cur = [];
    pts.forEach((p, i) => { const v = at[p[0]], x = m.l + (i + .5) * bw;
      if (v == null) { if (cur.length) segs.push(cur); cur = []; } else cur.push([x, y(v), p[0], v]); });
    if (cur.length) segs.push(cur);
    line = segs.map(sg => `<polyline class="invl" points="${sg.map(q => q[0].toFixed(1) + "," + q[1].toFixed(1)).join(" ")}"/>` +
      sg.map(q => `<circle class="invd" cx="${q[0].toFixed(1)}" cy="${q[1].toFixed(1)}" r="3"><title>${qLabel(q[2])}: inventory ${big(q[3])}</title></circle>`).join("")).join("");
  }
  return `<svg class="qchart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}"><line class="zero" x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}"/>${bars}${line}</svg>`;
}
function qBars(pts, title, note = "") {
  if (!pts || pts.length < 2) return `<div class="block"><h3>${title}</h3>${missing("Not in the company's XBRL data.")}</div>`;
  return `<div class="block"><h3>${title}</h3>${qSvg(pts, title + " by quarter")}${note ? `<p class="note">${note}</p>` : ""}</div>`;
}
// Revenue with a divider: left of it, revenue alone; right of it, the same bars with inventory as a line, on one
// shared scale. The divider is a native range input stretched over the chart, so mouse, touch and arrow keys all move it
function revenueSplit(rev, inv, note) {
  if (!rev || rev.length < 2) return qBars(rev, "Revenue", note);
  const matched = (inv || []).filter(p => rev.some(r => r[0] === p[0]));
  if (matched.length < 2) return qBars(rev, "Revenue", (note ? note + " " : "") + "No quarterly inventory in the company's XBRL data, so there's no split view.");
  const hi = Math.max(...rev.map(p => p[1]), ...matched.map(p => p[1]));
  return `<div class="block"><h3>Revenue, and revenue with inventory</h3>
    <div class="split-view" style="--cut:50%">
      <div class="sv-a">${qSvg(rev, "Revenue by quarter", { hi })}</div>
      <div class="sv-b" aria-hidden="true">${qSvg(rev, "Revenue by quarter with inventory", { hi, line: matched })}</div>
      <span class="sv-line" aria-hidden="true"></span><span class="sv-tag a" aria-hidden="true">Revenue alone</span><span class="sv-tag b" aria-hidden="true">With inventory</span>
      <input class="sv-range" type="range" min="0" max="100" value="50" aria-label="Move the divider: left shows revenue alone, right adds inventory">
    </div>
    <p class="note">Bars: revenue each quarter. Line: inventory at each quarter's end, on the same dollar scale. Drag the divider, or use the arrow keys.${note ? " " + note : ""}</p></div>`;
}
// trailing twelve months: the last four quarters added up (flows only), and the four before them
const ttm = (pts, back = 0) => { if (!pts || pts.length < 4 + back) return null; const xs = pts.slice(pts.length - 4 - back, pts.length - back); return xs.reduce((a, p) => a + p[1], 0); };
const lastV = pts => pts?.length ? pts[pts.length - 1][1] : null;
const ratio = (a, b) => a == null || !b ? null : a / b;
const derivedNote = t => Object.values(QS(t)).some(ps => ps.some(p => p[2])) ? "Hollow bars: the quarter worked out as the full year minus the first nine months." : "";
const xbrlSrc = t => legal(`SEC XBRL company facts, as filed${D.q?.[t]?.filed ? `; newest report filed ${D.q[t].filed}` : ""}. ${D.q?.[t]?.link ? `<a href="${esc(D.q[t].link)}" target="_blank" rel="noopener">The filing ↗</a>` : ""}`);
function kf(rows) { return `<div class="kf">${rows.map(([l, v]) => `<div><span>${l}</span>${v}</div>`).join("")}</div>`; }
function incomeTab(t) {
  const q = QS(t), rev = q["Revenue"];
  if (!rev) return missing("The SEC's XBRL data has no quarterly revenue for this company (banks and some others report it under other names).");
  const r4 = ttm(rev), r4b = ttm(rev, 4), gp = ttm(q["Gross profit"]), op = ttm(q["Operating income"]), ni = ttm(q["Net income"]);
  const left = revenueSplit(rev, q["Inventory"], derivedNote(t)) + qBars(q["Operating income"], "Operating income") + qBars(q["Net income"], "Net income");
  const right = `<h3>Key figures</h3>` + kf([["Revenue, last 4 quarters", big(r4)], ["A year earlier", big(r4b)], ["Change", pct(ratio(r4, r4b) == null ? null : r4 / r4b - 1)],
    ["Gross margin", size(ratio(gp, r4))], ["Operating margin", r4 && op != null ? pct(op / r4) : "–"], ["Net margin", r4 && ni != null ? pct(ni / r4) : "–"]]) +
    `<p class="note">Margins over the last four quarters added up. A dash means the company doesn't report that line in a form the SEC's data can read.</p>`;
  return `<div class="two-col"><div>${left}</div><aside>${right}</aside></div>` + xbrlSrc(t);
}
function balanceTab(t) {
  const q = QS(t);
  if (!Object.keys(q).length) return missing("No quarterly numbers saved for this company yet.");
  const ocf = q["Operating cash flow"], cap = q["Capital spending"];
  const fcf = ocf && cap ? ocf.map(p => { const c = cap.find(x => x[0] === p[0]); return c ? [p[0], p[1] - Math.abs(c[1]), p[2] || c[2]] : null; }).filter(Boolean) : null;
  const cash = lastV(q["Cash"]), debt = lastV(q["Long-term debt"]), sh = q["Diluted shares"], shNow = lastV(sh), shYear = sh?.length > 4 ? sh[sh.length - 5][1] : null;
  const left = qBars(q["Cash"], "Cash", derivedNote(t)) + qBars(q["Long-term debt"], "Long-term debt") + qBars(fcf, "Free cash flow (operating cash flow minus capital spending)") + qBars(q["Operating cash flow"], "Operating cash flow");
  const right = `<h3>Key figures</h3>` + kf([["Cash, latest", big(cash)], ["Long-term debt, latest", big(debt)], ["Cash minus debt", cash != null && debt != null ? big(cash - debt) : "–"],
    ["Free cash flow, last 4 quarters", big(ttm(fcf))], ["Diluted shares, latest", shNow ? (shNow / 1e6).toFixed(0) + "M" : "–"], ["Shares vs a year earlier", shNow && shYear ? pct(shNow / shYear - 1) : "–"],
    ["Receivables, latest", big(lastV(q["Receivables"]))], ["Inventory, latest", big(lastV(q["Inventory"]))]]);
  return `<div class="two-col"><div>${left}</div><aside>${right}</aside></div>` + xbrlSrc(t);
}
// ---- against its peers: a row of dots per measure, one per company, this one filled, the middle a dashed tick
const SECT_MEASURES = [
  ["Revenue growth, last 4 quarters vs the 4 before", q => { const a = ttm(q["Revenue"]), b = ttm(q["Revenue"], 4); return a != null && b ? (a / b - 1) * 100 : null; }],
  ["Gross margin", q => { const r = ttm(q["Revenue"]), g = ttm(q["Gross profit"]); return r && g != null ? g / r * 100 : null; }],
  ["Operating margin", q => { const r = ttm(q["Revenue"]), o = ttm(q["Operating income"]); return r && o != null ? o / r * 100 : null; }],
  ["Net margin", q => { const r = ttm(q["Revenue"]), n = ttm(q["Net income"]); return r && n != null ? n / r * 100 : null; }],
  ["Free cash flow margin", q => { const r = ttm(q["Revenue"]), o = ttm(q["Operating cash flow"]), c = ttm(q["Capital spending"]); return r && o != null && c != null ? (o - Math.abs(c)) / r * 100 : null; }],
];
const median = xs => { const v = [...xs].sort((a, b) => a - b), m = v.length >> 1; return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2; };
function strip(vals, mine, label, n) {
  // the axis runs from the 5th to the 95th value, so one extreme company doesn't squash the rest; those beyond sit at the edge
  const v = [...vals].sort((a, b) => a - b), lo = v[Math.floor(v.length * .05)], hi = v[Math.ceil(v.length * .95) - 1];
  const W = 560, x = z => 10 + (W - 20) * (Math.max(lo, Math.min(hi, z)) - lo) / ((hi - lo) || 1), med = median(v);
  return `<svg class="dots" viewBox="0 0 ${W} 34" role="img" aria-label="${esc(label)}">${v.map(z => `<circle cx="${x(z).toFixed(1)}" cy="17" r="3.2" class="pd"/>`).join("")}
    <line class="med" x1="${x(med)}" x2="${x(med)}" y1="5" y2="29"/>${mine == null ? "" : `<circle cx="${x(mine).toFixed(1)}" cy="17" r="6" class="me"><title>${mine.toFixed(1)}%</title></circle>`}</svg>
    <div class="dots-legend"><span>${lo.toFixed(0)}%</span><span>middle ${med.toFixed(1)}% · ${n} companies</span><span>${hi.toFixed(0)}%</span></div>`;
}
function peersTab(t) {
  const c = coBy[t], sect = D.cos.filter(x => x.sector === c.sector), q = QS(t);
  const rows = SECT_MEASURES.map(([name, f]) => {
    const mine = f(q), vals = sect.map(x => f(QS(x.t))).filter(v => v != null && isFinite(v));
    if (mine == null || vals.length < 3) return `<div class="peer-row"><h4>${name}</h4><p class="note">${mine == null ? "Not in this company's XBRL data." : "Fewer than three companies in the sector report it."}</p></div>`;
    const rank = vals.filter(v => v > mine).length + 1;
    return `<div class="peer-row"><h4>${name} <span class="num">${mine >= 0 ? "+" : "−"}${Math.abs(mine).toFixed(1)}%</span> <span class="note">${rank === 1 ? "highest" : `#${rank}`} of ${vals.length} in ${esc(c.sector)}</span></h4>${strip(vals, mine, name, vals.length)}</div>`; }).join("");
  const pl = D.place?.co?.[t], names = { growth: "Revenue growth vs a year earlier", op_margin: "Operating margin", net_margin: "Net margin" };
  const all = pl ? Object.entries(pl.measures).map(([k, m]) => {
    const pool = D.place.pools[`${pl.period}|${k}`] || [];
    return `<div class="peer-row"><h4>${names[k]} <span class="num">${m.value >= 0 ? "+" : "−"}${Math.abs(m.value).toFixed(1)}%</span> <span class="note">higher than ${Math.round(m.pct)}% of ${m.of} large companies</span></h4>${strip(pool, m.value, names[k], pool.length)}</div>`; }).join("")
    : missing("Not among the large companies in the SEC's frames (it may report revenue under a tag the frames don't cover, or under $1B a quarter).");
  return `<div class="section-head"><h2 class="display d2">In its sector</h2><span class="note">The ${sect.length} watched ${esc(c.sector)} companies, last four quarters</span></div>${rows}
    <div class="section-head"><h2 class="display d2">Among all large companies</h2><span class="note">${pl ? `Every company with $1B+ revenue in ${pl.period.replace("CY", "").replace("Q", " Q")} (calendar quarter)` : ""}</span></div>${all}
    <p class="note">Filled dot: ${t}. Gray dots: the others. Dashed line: the middle company. Percentages are the company's own reported numbers.</p>` + legal("SEC XBRL company facts and the SEC's frames API.");
}
// ---- memo: everything above in plain sentences. Only what happened, with the numbers; never why or what to do
function memoTab(t) {
  const c = coBy[t], q = QS(t), fs = fdOf(t), s = ST?.co[t];
  const r4 = ttm(q["Revenue"]), r4b = ttm(q["Revenue"], 4), op = ttm(q["Operating income"]), cash = lastV(q["Cash"]), debt = lastV(q["Long-term debt"]);
  const pl = D.place?.co?.[t];
  const lines = [];
  if (r4 != null) lines.push(`Over its last four reported quarters, ${c.name} reported revenue of ${big(r4)}${r4b ? `, ${r4 >= r4b ? "up" : "down"} ${Math.abs((r4 / r4b - 1) * 100).toFixed(1)}% from the four before` : ""}${op != null && r4 ? `, with an operating margin of ${(op / r4 * 100).toFixed(1)}%` : ""}.`);
  if (cash != null || debt != null) lines.push(`At the latest quarter end it held ${big(cash)} in cash${debt != null ? ` and ${big(debt)} in long-term debt` : ""}.`);
  if (pl?.measures?.growth) lines.push(`Its revenue growth was higher than ${Math.round(pl.measures.growth.pct)}% of the ${pl.measures.growth.of} companies with $1B+ quarterly revenue in ${pl.period.replace("CY", "").replace("Q", " Q")}.`);
  lines.push(`Insiders made ${c.buys} open-market buy${c.buys === 1 ? "" : "s"} and ${c.sales} sale${c.sales === 1 ? "" : "s"} in the last 12 months of saved Form 4s.`);
  if (s?.return_1y != null) lines.push(`Its total return over the last year was ${pct(s.return_1y)}, against ${pct(s.spy_1y)} for SPY (private copy: ${PX} prices).`);
  if (c.due) lines.push(`Its next ${c.dueForm} is expected around ${fmt.day(c.due)} (estimated from its filing deadline).`);
  const top = fs.slice(0, 3);
  return `<div class="memo"><h4>What happened</h4>${lines.map(l => `<p>${esc(l)}</p>`).join("")}
    <h4>What stood out</h4>${top.length ? top.map(f => `<p><b>${esc(f.title)}</b> (${f.s}, ${fmt.day(f.d)}): ${esc(f.text)}${f.link ? ` <a href="${esc(f.link)}" target="_blank" rel="noopener">source ↗</a>` : ""}</p>`).join("") : "<p>Nothing the rules flag.</p>"}
    ${fs.length > 3 ? `<p class="note"><a href="#company/${t}/findings">All ${fs.length} findings →</a></p>` : ""}</div>` +
    legal("Written from the saved data on this page, sentence by sentence. It says what happened; it doesn't explain why or say what to do.");
}
const fdOf = t => D.findings.filter(f => f.t === t).sort((a, b) => ({ high: 0, medium: 1, low: 2 }[a.s] - { high: 0, medium: 1, low: 2 }[b.s]) || b.d.localeCompare(a.d));
function findList(fs) {
  return fs.length ? `<ul class="rows find-rows">${fs.map(f => `<li><span class="d">${fmt.day(f.d)}</span><span class="t"><b>${esc(f.title)}</b> ${esc(f.text)}<span class="note why">${esc(f.why)}</span></span>${strength(f.s)}${f.link ? `<a class="arrow" href="${esc(f.link)}" target="_blank" rel="noopener" aria-label="Source">↗</a>` : ""}</li>`).join("")}</ul>`
    : missing("No findings for this company right now.");
}
const rebase = vals => { const first = vals.find(v => v != null); let last = first; return vals.map(v => { if (v != null) last = v; return last / first * 100; }); };
function retOver(px, n) { const v = px.filter(x => x != null); return v.length > n ? v[v.length - 1] / v[v.length - 1 - n] - 1 : null; }
function underwater(px) {
  let peak = -Infinity; return px.map(v => { if (v == null) return 0; peak = Math.max(peak, v); return v / peak - 1; });
}
// the marks under a price chart: each event on the first trading day on or after it (a filing after the close shows
// on the next session). Filings and insider trades from the SEC, findings from the rules, news by the day a story first appeared.
function chartEvents(t) {
  const days = ST.days, first = days[0], at = d => { let lo = 0, hi = days.length; while (lo < hi) { const m = (lo + hi) >> 1; days[m] < d ? lo = m + 1 : hi = m; } return lo < days.length ? lo : -1; };
  const raw = [...(D.ev?.[t] || []).map(([d, kind, label]) => ({ d, kind, label: `${fmt.day(d)}: ${label}` })),
    ...fdOf(t).map(f => ({ d: f.d, kind: "finding", label: `${fmt.day(f.d)}: ${f.title} (${f.s})` })),
    ...(D.stories?.[t] || []).map(st => ({ d: st.first.slice(0, 10), kind: "news", label: `${fmt.day(st.first.slice(0, 10))}: ${st.title}` }))];
  const out = [], seen = new Set();
  raw.filter(e => e.d >= first).sort((a, b) => a.d.localeCompare(b.d)).forEach(e => { const i = at(e.d); const key = i + e.kind;
    if (i < 0 || seen.has(key)) return; seen.add(key); out.push({ i, kind: e.kind, label: e.label }); });
  return out;
}
const EV_LEGEND = `<div class="legend ev-legend"><span><svg width="12" height="12"><path class="ev-filing" d="M1 1h10v10h-10Z"/></svg>Filing (10-K, 10-Q, 8-K)</span>
  <span><svg width="12" height="12"><path class="ev-buy" d="M6 0L12 11L0 11Z"/></svg>Insider buy</span><span><svg width="12" height="12"><path class="ev-sell" d="M6 12L12 1L0 1Z"/></svg>Insider sale</span>
  <span><svg width="14" height="14"><path class="ev-finding" d="M7 0L14 7L7 14L0 7Z"/></svg>Finding</span><span><svg width="12" height="12"><circle class="ev-news" cx="6" cy="6" r="5"/></svg>News story</span></div>`;
function riskTab(t) {
  if (!PRIVATE) return privateOnly("Prices are licensed for internal use only, so price and risk numbers show on the private copy only.");
  const s = ST?.co[t];
  if (!ST) return missing("No SPY prices saved yet. Every return here is measured against SPY, so this tab waits for them (the next check fetches them).");
  if (!s || !s.days) return missing(`No prices saved for ${t} yet.`);
  const peers = D.cos.filter(c => c.sector === coBy[t].sector && c.t !== t && ST.co[c.t]?.px?.length);
  const avg = n => { const xs = peers.map(c => retOver(ST.co[c.t].px, n)).filter(x => x != null); return xs.length ? mean(xs) : null; };
  const ytdN = ST.days.filter(d => d.slice(0, 4) === ST.days[ST.days.length - 1].slice(0, 4)).length - 1;
  const rows = [["1 month", 21], ["3 months", 63], ["Year to date", ytdN], ["1 year", ST.days.length - 1]];
  const hi = Math.max(...s.px.filter(v => v != null)), off = s.close / hi - 1;
  const dd = s.drawdown_1y;
  return `<div class="two"><div>
      <div class="block"><h3>${t} and SPY, from 100 a year ago</h3><div class="chart-host" id="pxChart"></div>${EV_LEGEND}<p class="src">Hover a mark to read it; same-day marks of one kind are one mark. Marks come from the saved filings and stories, which are capped per company, so an empty stretch means none saved, not none filed. Daily closes from ${PX}, ${ST.days[0]} to ${ST.days[ST.days.length - 1]}. Splits and dividends are in the returns below; the chart is the closing price.</p></div>
      <div class="block"><h3>Returns</h3><table><thead><tr><th></th><th class="n">${t}</th><th class="n">Sector average</th><th class="n">SPY</th></tr></thead><tbody>${rows.map(([lab, n]) =>
        `<tr><td>${lab}</td><td class="n ${dirc(retOver(s.px, n))}">${pct(retOver(s.px, n))}</td><td class="n ${dirc(avg(n))}">${pct(avg(n))}</td><td class="n ${dirc(retOver(ST.spy, n))}">${pct(retOver(ST.spy, n))}</td></tr>`).join("")}</tbody></table>
        <p class="src">Price change only, so it differs a little from the total returns below. Sector average: the ${peers.length} other ${esc(coBy[t].sector)} companies with prices.</p></div>
      <div class="block"><h3>Below its high</h3><div class="chart-host" id="uwChart"></div><p class="src">How far the close was under its highest close so far, each day of the last year.</p></div>
    </div><div><div class="block kf-block"><h3>Key figures</h3><div class="kf">
      <div><span>Volatility, 30 days</span>${size(s.vol_30)}</div><div><span>Volatility, 90 days</span>${size(s.vol_90)}</div>
      <div><span>Beta against SPY</span>${s.beta == null ? "–" : s.beta.toFixed(2)}</div><div><span>Sharpe ratio, 1 year</span>${s.sharpe == null ? "–" : s.sharpe.toFixed(2)}</div>
      <div><span>Total return, 1 year</span><b class="${dirc(s.return_1y)}">${pct(s.return_1y)}</b></div><div><span>SPY, 1 year</span>${pct(s.spy_1y)}</div>
      <div><span>Deepest fall, 1 year</span>${dd ? pct(dd.dd) : "–"}</div><div><span>From its 1-year high</span>${pct(off)}</div></div>
      <p class="src">quant.py, from ${s.days} saved days. Sharpe at a 0% risk-free rate (FRED's T-bill rate is never saved). Volatility and Sharpe are yearly. Deepest fall: ${dd ? `${dd.peak} to ${dd.trough}` : "not enough days"}. How each is worked out: <a href="#method">Methodology</a>.</p>
      <p class="legal">Describes the past. Not investment advice.</p></div></div></div>`;
}
function attnBlock(t) {
  const v = D.attn?.cos?.[t];
  if (!v) return D.attn?.none?.[t] ? `<p class="src">Wikipedia views: none, because ${esc(D.attn.none[t])}.</p>` : "";
  const nw = v.now;
  return `<div class="block"><h3>Wikipedia readers, the last year <span class="note">${esc(decodeURIComponent(v.article).replace(/_/g, " "))}</span></h3>${tsLine([{ pts: v.s }], { W: 1240, H: 230, label: `Daily views of ${t}'s Wikipedia article` })}
    <p class="src">${nw ? `${nw.views.toLocaleString("en-US")} people on ${fmt.day(nw.day)}, ${nw.ratio.toFixed(1)}× the median of the 90 days before. ` : ""}Wikimedia pageviews (CC0), bots left out. <a href="#data/attention">Every company →</a></p></div>`;
}
function newsTab(t) {
  const ss = D.stories[t] || [];
  const stories = ss.length ? `<ul class="rows">${ss.map(s => `<li><span class="d">${fmt.day(s.first.slice(0, 10))}</span><span class="t"><a href="${esc(s.links[0])}" target="_blank" rel="noopener">${esc(s.title)}</a>
      <span class="note">${s.outlets.length ? esc(s.outlets.join(", ")) : ""}${s.links.length > 1 ? ` · ${s.links.length} copies` : ""}</span>
      ${s.near.length ? `<span class="note near">Near: ${s.near.map(n => `<a href="${esc(n.link)}" target="_blank" rel="noopener">${n.form} ${fmt.day(n.date)}</a>`).join(", ")}</span>` : ""}</span></li>`).join("")}</ul>
      <p class="src">Titles and links only, never article text. Copies of one story (same words, within 24 hours) count once. "Near" lists the company's filings and insider trades within 2 days.</p>`
    : missing("No stories saved for this company. GDELT often refuses requests, so this can mean \"not fetched yet\" rather than \"no news\".");
  const hlHtml = window.wsHeadlinesHtml ? window.wsHeadlinesHtml(t) : "";
  const headlines = hlHtml ? `<div class="dd-grid">${hlHtml}</div>` : "";
  return attnBlock(t) + stories + headlines;
}
function filingsTab(t) {
  const blocks = wsBlocks(t, "filings");
  return (blocks || missing("No filings saved for this company yet."))
    + `<p class="note"><a href="#filings/${encodeURIComponent(t)}">All saved filings for ${esc(t)} →</a></p>`;
}
function paperTab(t) {
  if (!PRIVATE) return privateOnly("Simulated paper trading stays on the private copy.");
  // PRIVATE BEGIN
  const live = D.paper?.live, pos = live?.state?.positions?.[t];
  const trades = (live?.trades || []).filter(x => x.ticker === t && x.kind !== "decided").slice().reverse();
  const posHtml = pos
    ? `<div class="block"><h3>The strategy's simulated position</h3><table><thead><tr><th>Opened</th><th class="n">Shares</th><th class="n">Entry</th></tr></thead><tbody><tr><td>${esc(pos.opened)}</td><td class="n">${pos.shares}</td><td class="n">$${pos.entry.toFixed(2)}</td></tr></tbody></table></div>`
    : missing("The strategy has no simulated positions in this company.");
  const trHtml = trades.length
    ? `<div class="block"><h3>Simulated trade log</h3><table><thead><tr><th>Day</th><th>What</th><th class="n">Shares</th><th class="n">Price</th><th class="n">Result</th></tr></thead><tbody>${trades.slice(0, 40).map(x =>
        `<tr><td>${esc(x.day)}</td><td>${x.kind === "open" ? "simulated position opened" : x.kind === "close" ? "simulated position closed" : "skipped"}</td><td class="n">${x.shares ?? ""}</td><td class="n">${x.price != null ? "$" + x.price.toFixed(2) : "–"}</td><td class="n ${dirc(x.pnl)}">${x.pnl != null ? (x.pnl >= 0 ? "+" : "−") + "$" + Math.abs(x.pnl).toFixed(0) : "–"}</td></tr>`).join("")}</tbody></table></div>`
    : "";
  const wsd = window.wsD;
  const nice = d => d ? fmt.day(d) : "–";
  const money = v => v == null ? "–" : v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const callsBox = wsd?.pp && window.wsPaperBox
    ? `<div class="dd-grid">${window.wsPaperBox(t, wsd, { esc, nice, money }).outerHTML}</div>`
    : "";
  return `<div class="section-head"><h2 class="display d2">Paper (simulated)</h2><span class="sim">Simulated</span></div>`
    + posHtml + trHtml + callsBox
    + `<p class="legal">Simulated research with fake money. No brokerage, no real orders, ever. Not investment advice.</p>`;
// PRIVATE END
}
function aheadTab(t) {
  const c = coBy[t];
  return `<ul class="rows ahead">${c.due ? `<li><span class="d">${fmt.day(c.due)}</span><span class="t">${c.dueForm} expected for the period ending ${c.duePeriod || "?"}</span><span class="note">estimated</span></li>` : `<li><span class="t">Next report date unknown.</span></li>`}</ul>
    <p class="src">From the company's last report and its SEC filer category. No forecasts: only what the rules say is due.</p>`;
}
page("company", "workspace", (t, tab = "overview") => {
  t = (t || "").toUpperCase(); if (!coBy[t]) t = topCos[0]?.t || D.cos[0].t;
  const c = coBy[t], fs = fdOf(t), s = ST?.co[t];
  const fsAll = fdOf(t), tabFn = { risk: riskTab, income: incomeTab, balance: balanceTab, peers: peersTab, memo: memoTab, news: newsTab, ahead: aheadTab,
    insiders: insidersTab, owners: ownersTab, shorts: shortsTab, filings: filingsTab, paper: paperTab }[tab] || (() => findList(fsAll) + `<p class="legal">Says what happened. Not investment advice.</p>`);
  const tabOut = tab === "overview" ? "" : tabFn(t);
  const fold = tab === "overview" || tab === "filings" || (!PRIVATE && (tab === "shorts" || tab === "paper" || tab === "risk")) ? "" : wsBlocks(t, tab);
  const tabBody = (typeof tabOut === "string" ? tabOut : tabOut.html) + fold, tabAfter = typeof tabOut === "string" ? null : tabOut.after;
  const hi = fs.filter(f => f.s === "high").length;
  const navTabs = `<nav class="tabs qp-tabs" role="tablist">${TABS.map(([k, n]) => `<a href="#company/${t}/${k}" role="tab" aria-selected="${k === tab}">${n}</a>`).join("")}</nav>`;
  const html = tab === "overview"
    ? navTabs
    : head(`<a href="#ws">Workspace</a> / <a href="#company/${t}">${t}</a> / ${tab}`, c.name,
        `${fs.length ? `${fs.length} finding${fs.length === 1 ? "" : "s"}${hi ? `, ${hi} high` : ""}` : "No findings"}; insiders made ${c.buys} open-market buy${c.buys === 1 ? "" : "s"} and ${c.sales} sale${c.sales === 1 ? "" : "s"} in 12 months of saved Form 4s${c.due ? `; next ${c.dueForm} expected around ${fmt.day(c.due)}` : ""}.`,
        `<p class="note">${t} · ${esc(c.sector)}</p>${s?.close != null ? `<div class="price"><span class="big">$${s.close.toFixed(2)}</span> <span class="${dirc(s.return_1y)}">${pct(s.return_1y)} in a year</span> <span class="note">close of ${s.last}, ${PX} (private)</span></div>` : ""}`) +
      `${navTabs}<div class="tab-body">${tabBody}</div>`;
  const same = lastCo === t; lastCo = t;
  document.documentElement.dataset.wsFull = tab === "overview" ? "1" : "0";
  return { title: t, html, keepScroll: same, blocks: tab === "overview" ? ["ws"] : [],
    stop: () => { document.documentElement.dataset.wsFull = "0"; },
    after: () => {
    if (tab === "overview" && window.wsSelect) window.wsSelect(t);
    tabAfter?.();
    if (tab === "risk" && s?.px && ST) {
      lineChart($("#pxChart"), { dates: ST.days, series: [{ name: t, values: rebase(s.px), cls: "price" }, { name: "SPY", values: rebase(ST.spy), cls: "spy", dash: "4 3" }], labelEnds: true, height: 290, label: `${t} and SPY from 100, with its filings, insider trades, findings and news below`, events: chartEvents(t) });
      lineChart($("#uwChart"), { dates: ST.days, series: [{ name: "Below high", values: underwater(s.px).map(v => v * 100), cls: "down" }], height: 150, label: `${t} below its high, %` });
    } } };
});

page("compare", "markets", () => ({ title: "Compare", html: head(crumbOf("markets", "Compare"), "Compare",
  "Two companies side by side, from what's already saved." + (PRIVATE ? ' Their prices from 100 are in <a href="#lab/compare">the Lab</a>.' : "")) }), ["compare"]);

// ===================== Research =====================
// a check's headline: its strongest new finding in words, then how many more; a quiet check says so
const RANK = { high: 0, medium: 1, low: 2 };
function noteHeadline(c) {
  if (!c.new.length) return "A quiet check: nothing new stood out";
  const top = [...c.new].sort((a, b) => RANK[a.s] - RANK[b.s])[0], more = c.new.length - 1;
  return `${top.t}: ${(top.title || top.rule).replace(/^./, ch => ch.toLowerCase())} (${top.s})${more ? `, and ${more} more` : ""}`;
}
// every check as a glowing point on SPY's line (or on a plain time axis), bigger with more new findings; click one to open it
function noteLine(cs, pick) {
  const days = [...cs].reverse(), first = days[0].day, lastD = days[days.length - 1].day;
  // the line starts 30 days before the first saved check, so the checks spread out instead of piling up at the end
  const from = (() => { const x = new Date(first + "T12:00:00Z"); x.setUTCDate(x.getUTCDate() - 30); return x.toISOString().slice(0, 10); })();
  const span = ST ? ST.days.map((d, i) => [d, ST.spy[i]]).filter(([d]) => d >= from) : null;
  const W = 1000, H = 150, x0 = span?.length ? span[0][0] : first, x1 = span?.length ? span[span.length - 1][0] : lastD;
  const tx = d => 20 + (W - 40) * (new Date(d) - new Date(x0)) / ((new Date(x1) - new Date(x0)) || 1);
  const sv = span?.map(p => p[1]).filter(v => v != null) || [], lo = Math.min(...sv), hi = Math.max(...sv);
  const ty = d => { if (!span?.length) return H / 2; const near = span.reduce((a, p) => Math.abs(new Date(p[0]) - new Date(d)) < Math.abs(new Date(a[0]) - new Date(d)) ? p : a); return 20 + (H - 40) * (1 - (near[1] - lo) / ((hi - lo) || 1)); };
  const path = span?.length ? `<path class="nl" d="${span.map((p, i) => (i ? "L" : "M") + tx(p[0]).toFixed(1) + " " + ty(p[0]).toFixed(1)).join("")}"/>` : `<line class="nl" x1="20" x2="${W - 20}" y1="${H / 2}" y2="${H / 2}"/>`;
  const pts = days.map(c => `<a href="#notes/${c.day}"><circle class="np${c === pick ? " on" : ""}" cx="${tx(c.day).toFixed(1)}" cy="${ty(c.day).toFixed(1)}" r="${(3 + Math.min(9, Math.sqrt(c.new.length) * 1.6)).toFixed(1)}"><title>${c.day}: ${c.new.length} new</title></circle></a>`).join("");
  return `<svg class="noteline" viewBox="0 0 ${W} ${H}" role="img" aria-label="Each check as a point${span ? " on SPY's line" : ""}">${path}${pts}</svg>
    <p class="note">${span ? `SPY from 30 days before the first saved check (${PX}, private copy), each` : "Each"} check a point, bigger with more new findings. Click one to read it.</p>`;
}
page("notes", "research", id => {
  if (!PRIVATE) return { title: "Daily note", html: head(crumbOf("research", "Daily note"), "Daily note", "") + privateOnly("The daily note is written from the findings log, which stays on the private copy (it holds FINRA-based findings too).") };
  const cs = D.checks || [];
  if (!cs.length) return { title: "Daily note", html: head(crumbOf("research", "Daily note"), "Daily note", "") + missing("No checks logged yet. Each check writes its new findings to data/findings_log.jsonl.") };
  const pick = cs.find(c => c.day === id) || cs[0];
  const months = {}; cs.forEach(c => (months[c.day.slice(0, 7)] = months[c.day.slice(0, 7)] || []).push(c));
  const html = head(crumbOf("research", "Daily note"), `${fmt.day(pick.day)}: ${pick.new.length} new`, `What the check on ${pick.day} found that wasn't there before. ${pick.new.filter(n => n.s === "high").length} high.`) +
    noteLine(cs, pick) +
    findList(pick.new.map(n => ({ ...n, title: n.title || n.rule, why: n.why || "" }))) +
    `<div class="section-head"><h2 class="display d2">Every check</h2></div>` +
    Object.entries(months).map(([m, list]) => `<div class="month"><h4>${new Date(m + "-15T12:00:00Z").toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" })}</h4><ul class="rows">${list.map(c =>
      `<li class="click" data-go="#notes/${c.day}"><span class="d">${fmt.day(c.day)}</span><span class="t">${esc(noteHeadline(c))}</span><span class="arrow">→</span></li>`).join("")}</ul></div>`).join("");
  return { title: "Daily note", html };
});
// ---- chart of the day: one chart and one sentence, a different one each day, every one from the saved data
function chartCandidates() {
  const out = [];
  // the company whose revenue changed most over its last four quarters
  const g = D.cos.map(c => { const q = QS(c.t), a = ttm(q["Revenue"]), b = ttm(q["Revenue"], 4); return a != null && b > 0 ? { c, ch: a / b - 1, pts: q["Revenue"] } : null; }).filter(Boolean);
  if (g.length) { const top = g.sort((x, y) => Math.abs(y.ch) - Math.abs(x.ch))[0];
    out.push({ key: "revenue", title: `${top.c.t}'s revenue, quarter by quarter`, sentence: `Of the ${g.length} watched companies with comparable revenue, ${top.c.name}'s changed most over its last four quarters: ${top.ch >= 0 ? "up" : "down"} ${Math.abs(top.ch * 100).toFixed(1)}% on the four before.`,
      html: () => qBars(top.pts, `${top.c.t} revenue`, derivedNote(top.c.t)), src: "SEC XBRL company facts.", link: `#company/${top.c.t}/income` }); }
  // findings by week
  if (weekly.length > 3) { const last = weekly[weekly.length - 1], avg = mean(weekly.slice(0, -1));
    out.push({ key: "weekly", title: "Findings by week", sentence: `The latest week has ${last} finding${last === 1 ? "" : "s"} dated in it, against an average of ${avg.toFixed(1)} a week over the ${weekly.length - 1} weeks before.`,
      html: () => `<div class="block">${bars(weekly, false, 160)}</div>`, src: "Findings, by the date of the event.", link: "#library" }); }
  // the widest operating-margin spread inside one sector
  const spreads = D.sectors.map(sec => { const vals = D.cos.filter(c => c.sector === sec).map(c => ({ t: c.t, v: SECT_MEASURES[2][1](QS(c.t)) })).filter(x => x.v != null && isFinite(x.v));
    return vals.length >= 4 ? { sec, vals, gap: Math.max(...vals.map(x => x.v)) - Math.min(...vals.map(x => x.v)) } : null; }).filter(Boolean);
  if (spreads.length) { const w = spreads.sort((a, b) => b.gap - a.gap)[0], hi = w.vals.reduce((a, b) => b.v > a.v ? b : a), lo = w.vals.reduce((a, b) => b.v < a.v ? b : a);
    out.push({ key: "margins", title: `Operating margins in ${w.sec}`, sentence: `${w.sec} has the widest spread of operating margins among the watched sectors: from ${lo.v.toFixed(1)}% (${lo.t}) to ${hi.v.toFixed(1)}% (${hi.t}) over the last four quarters.`,
      html: () => strip(w.vals.map(x => x.v), hi.v, "Operating margins", w.vals.length), src: "SEC XBRL company facts; the filled dot is the highest.", link: `#company/${hi.t}/peers` }); }
  // insider buying and selling across the watchlist
  const buys = D.cos.reduce((a, c) => a + c.buys, 0), sales = D.cos.reduce((a, c) => a + c.sales, 0);
  if (buys + sales) { const most = [...D.cos].sort((a, b) => b.sales - a.sales)[0];
    out.push({ key: "insiders", title: "Insider trades, last 12 months", sentence: `Across the watchlist, insiders made ${buys} open-market buys and ${sales} sales in saved Form 4s; ${most.name} had the most sales (${most.sales}).`,
      html: () => `<div class="block">${bars(D.cos.filter(c => c.buys + c.sales).sort((a, b) => b.sales - a.sales).slice(0, 30).map(c => c.sales), false, 160)}<p class="note">Sales per company, most first (the 30 with the most).</p></div>`, src: "SEC Form 4; saved Form 4s are capped per company, so never a complete history.", link: "#insiders" }); }
  // private: the largest one-year move against SPY
  if (ST) { const m = D.cos.map(c => ({ c, r: ST.co[c.t]?.return_1y })).filter(x => x.r != null).sort((a, b) => Math.abs(b.r) - Math.abs(a.r))[0];
    if (m) out.push({ key: "move", title: `${m.c.t} and SPY, from 100`, sentence: `${m.c.name} had the largest one-year total return of the watched companies, in either direction: ${pct(m.r)}, against ${pct(ST.co[m.c.t].spy_1y)} for SPY.`,
      html: () => `<div class="chart-host" id="codChart"></div>`, after: () => lineChart($("#codChart"), { dates: ST.days, series: [{ name: m.c.t, values: rebase(ST.co[m.c.t].px), cls: "price" }, { name: "SPY", values: rebase(ST.spy), cls: "spy", dash: "4 3" }], labelEnds: true, height: 300 }),
      src: `${PX} daily closes (private copy only).`, link: `#company/${m.c.t}/risk` }); }
  return out;
}
page("chart", "research", key => {
  const all = chartCandidates();
  if (!all.length) return { title: "Chart of the day", html: head(crumbOf("research", "Chart of the day"), "Chart of the day", "") + missing("Not enough saved data for a chart yet.") };
  const day = Math.floor(Date.now() / 864e5), pick = all.find(c => c.key === key) || all[day % all.length];
  return { title: "Chart of the day", html: head(crumbOf("research", "Chart of the day"), pick.title, esc(pick.sentence)) + pick.html() +
    `<p class="note"><a href="${pick.link}">More on this →</a></p>` + legal(pick.src) +
    `<div class="section-head"><h2 class="display d2">The other charts</h2><span class="note">A different one comes up each day</span></div><ul class="rows">${all.filter(c => c !== pick).map(c =>
      `<li class="click" data-go="#chart/${c.key}"><span class="t">${esc(c.title)}</span><span class="arrow">→</span></li>`).join("")}</ul>`, after: () => pick.after?.() };
});

page("library", "research", () => ({ title: "Findings library", html: head(crumbOf("research", "Findings library"), "Findings library",
  "Every finding: the strongest first, the overview charts above them, filters by strength, kind and sector.") }), ["findings"]);
page("insiders", "research", () => ({ title: "Insider history", html: head(crumbOf("research", "Insider history"), "Insider history",
  "Every saved open-market buy and sale. Insider history is the SEC data sets' last 12 quarters plus every Form 4 since; saved Form 4s are capped per company, so it's never a complete history.") }), ["tape"]);
page("reader", "research", () => ({ title: "Filing reader", html: head(crumbOf("research", "Filing reader"), "Filing reader",
  "Drop in any filing. The spider reads it in your browser; nothing is uploaded.") }), ["read", "crawl"]);

const W_LABEL = { 1: "1 day", 5: "5 days", 20: "20 days", 60: "60 days" };
function studyTable(sum, w) {
  const rows = Object.entries(sum).map(([rule, by]) => [rule, by[w]]).filter(r => r[1]).sort((a, b) => b[1].n - a[1].n);
  return `<table class="study"><thead><tr><th>Kind of finding</th><th class="n">Events</th><th class="n">Companies</th><th class="n">Average</th><th class="n">Median</th><th class="n">Beat SPY</th><th>95% range of the average</th></tr></thead><tbody>${rows.map(([rule, s]) => {
    const small = s.too_small, zero = s.range95 && s.range95[0] <= 0 && 0 <= s.range95[1];
    return `<tr class="${small ? "too-small" : ""}"><td>${esc(TITLE[rule] || rule)}${small ? ' <span class="note">sample too small</span>' : zero ? ' <span class="note">range includes 0</span>' : ""}</td><td class="n">${s.n}</td><td class="n">${s.companies}</td>
      <td class="n ${small ? "" : dirc(s.mean)}">${pct(s.mean, 2)}</td><td class="n">${pct(s.median, 2)}</td><td class="n">${s.hit == null ? "–" : Math.round(s.hit * 100) + "%"}</td>
      <td>${s.range95 ? `${pct(s.range95[0], 2)} to ${pct(s.range95[1], 2)}` : "–"}</td></tr>`; }).join("")}</tbody></table>`;
}
const TITLE = Object.fromEntries(D.findings.map(f => [f.rule, f.title]));
function researchGroup(groupKey, lede) {
  const group = Routes.GROUPS[groupKey];
  return (sub, ...rest) => {
    if (group.private && !PRIVATE) {
      return { title: group.title, html: head(crumbOf("research", group.title), group.title, "") + privateOnly("Simulated paper trading, predictions and the arena stay on the private copy."), blocks: [] };
    }
    const activeSub = group.subs.some(([k]) => k === sub) ? sub : group.subs[0][0];
    const innerName = Routes.INNER[activeSub];
    const tabs = `<nav class="tabs qp-tabs" role="tablist">${group.subs.map(([k, n]) =>
      `<a href="#research/${groupKey}/${k}" role="tab" aria-selected="${k === activeSub}">${n}</a>`).join("")}</nav>`;
    // Suppress the inner page's own head() while wrapping it so the group header + sub-tabs sit once at the top.
    let innerOut;
    wrapHead = true;
    try { innerOut = PAGES[innerName](...rest) || {}; } finally { wrapHead = false; }
    const subLabel = group.subs.find(([k]) => k === activeSub)[1];
    return {
      title: `${group.title} · ${subLabel}`,
      html: head(crumbOf("research", group.title), group.title, lede) + tabs + (innerOut.html || ""),
      after: innerOut.after,
      stop: innerOut.stop,
      blocks: innerOut.blocks || BLOCKS_OF[innerName] || [],
    };
  };
}
page("research/past", "research", researchGroup("past",
  "What followed each kind of finding on past data, by rules written down before any result. Historical and hypothetical."));
page("research/live", "research", researchGroup("live",
  "Simulated only: fake money and predictions logged before the result was known. No real orders, ever."));
page("study", "research", (w = "5") => {
  const S = D.study;
  let body;
  if (!PRIVATE) body = privateOnly("The event study measures returns from licensed prices (internal use only), so it shows on the private copy only.");
  else if (!S || !S.development) body = missing("Not run yet. Run <code>python3 research/replay.py --accounting</code>, then <code>python3 research/event_study.py</code>.");
  else body = `<div class="filters" role="group" aria-label="Window">${[1, 5, 20, 60].map(k => `<button aria-pressed="${String(k) === String(w)}" data-go="#research/past/study/${k}">${W_LABEL[k]}</button>`).join("")}</div>
    <div class="section-head"><h2 class="display d2">Development years</h2><span class="note">Entries before 2026. Excess return = the stock minus SPY over the same days, from the first open after the finding was public.</span></div>
    ${studyTable(S.development, w)}
    ${String(w) === "60" ? `<p class="note">The 60-day window was registered on 2026-12-13, after the held-out 2026 run of the others, so it has no 2026 held-out: its held-out year is 2027, run once from 2028-04-01. <a href="#research/past/backtest/60">All kinds at once ↗</a></p>` : S.held_out ? `<div class="section-head"><h2 class="display d2">Held-out year</h2><span class="note">Entries in 2026, run once (${S.held_out_made}).</span></div>${studyTable(S.held_out, w)}` : `<p class="note">The held-out year (2026) hasn't been run yet; it's run once, after the development numbers are written down.</p>`}
    <p class="src">${S.events} findings measured (${S.sources.live} live, ${S.sources.replayed} replayed on past data, point in time). Prices ${S.prices_from} to ${S.prices_to}. Under ${S.min_events} events: "sample too small", and the average is not a conclusion. If the 95% range includes 0, the average could easily be chance.
      The universe is today's watched companies (survivorship bias). Rules frozen before any result: docs/event-study-rules.md.</p>
    <p class="legal">Says what happened after each kind of finding. A difference doesn't show the finding caused it. Not investment advice.</p>`;
  return { title: "Event study", html: head(crumbOf("research", "Event study"), "Event study", "How each kind of finding's stock did against SPY after it became public.") + body };
});

// ===================== Ask Argus =====================
// A question in plain words, turned into a filter by written rules (ask.js; no AI, nothing leaves the page). What
// it understood comes back as chips, and the words it didn't use are listed, so nothing is guessed silently.
const ASK_CTX = { today: D.made, cos: D.cos.map(c => ({ t: c.t, name: c.name, sector: c.sector })), sectors: D.sectors,
  rules: Object.values(Object.fromEntries(D.findings.map(f => [f.rule, { rule: f.rule, title: f.title, kind: f.kind }]))) };
const ASK_EXAMPLES = ["insider sales over $1M this month", "high findings in banks", "risk factors since November", "accounting at chip companies in the last 90 days", "first buys this quarter"];
const askBox = (q = "", id = "askIn") => `<form class="ask" data-ask="${id}" role="search"><label for="${id}" class="cap">Ask Argus</label>
  <div class="ask-row"><input id="${id}" value="${esc(q)}" placeholder="e.g. ${esc(ASK_EXAMPLES[0])}" autocomplete="off"><button type="submit">Ask</button></div>
  <p class="note">Plain words: a company or sector, high/medium/low, a kind of finding, buys or sales, a time ("this month", "since Dec 1", "last 30 days"), an amount ("over $10M").
    Try: ${ASK_EXAMPLES.slice(1, 4).map(x => `<a href="#ask/${encodeURIComponent(x)}">${esc(x)}</a>`).join(" · ")}</p></form>`;
document.addEventListener("submit", e => { const f = e.target.closest("form[data-ask]"); if (!f) return; e.preventDefault();
  const v = $("#" + f.dataset.ask).value.trim(); if (v) location.hash = "#ask/" + encodeURIComponent(v); });
page("ask", "research", (...parts) => {
  const q = parts.join("/"), html0 = head(crumbOf("research", "Ask Argus"), "Ask Argus", "Ask in plain words; it shows what it understood before it shows anything else.") + askBox(q);
  if (!q.trim()) return { title: "Ask Argus", html: html0 + `<p class="src">Or open a ready-made question: <a href="#workflows">Workflows</a>.</p>` };
  const { f, chips, ignored } = Ask.parse(q, ASK_CTX), r = Ask.run(f, D);
  const chipHtml = `<div class="chips understood"><span class="cap">Understood</span>${chips.length ? chips.map(([k, l]) => `<span class="chip"><i>${k}</i> ${esc(l)}</span>`).join("") : `<span class="note">nothing it knows: showing no filter</span>`}
    ${ignored.length ? `<span class="note">Not used: ${ignored.map(esc).join(", ")}</span>` : ""}</div>`;
  const anyFilter = chips.length > 0;
  const fRows = r.findings.slice(0, 200).map(x => `<li class="click" data-go="#company/${x.t}/findings"><span class="d">${fmt.day(x.d)}</span><span class="t"><b>${x.t}</b> · ${esc(x.title)}. ${esc(x.text)}</span>${strength(x.s)}</li>`).join("");
  const tRows = r.trades.slice(0, 200).map(x => `<tr class="click" data-go="#company/${x.t}/insiders"><td>${fmt.day(x.d)}</td><td><b>${x.t}</b></td><td>${esc(x.who)}${x.role ? `<span class="note">, ${esc(x.role)}</span>` : ""}</td>
    <td class="${x.buy ? "up" : "down"}">${x.buy ? "Buy (+)" : "Sale (−)"}</td><td class="n">${x.sh != null ? Math.round(x.sh).toLocaleString() : "–"}</td><td class="n">${x.v != null ? compactUsd(x.v) : "–"}</td><td>${x.plan ? "10b5-1 plan" : ""}</td></tr>`).join("");
  const html = html0 + chipHtml + (!anyFilter ? missing("Nothing in that question matched a company, sector, strength, kind, side, time or amount, so there's nothing to show. Try one of the examples.")
    : (f.trades ? `<div class="section-head"><h2 class="display d2">Insider trades</h2><span class="note">${r.trades.length} open-market Form 4 trade${r.trades.length === 1 ? "" : "s"} saved for the last 12 months${r.trades.length > 200 ? ", the newest 200 shown" : ""}</span></div>
        ${r.trades.length ? `<table><thead><tr><th>Day</th><th>Company</th><th>Who</th><th>Side</th><th class="n">Shares</th><th class="n">Value</th><th></th></tr></thead><tbody>${tRows}</tbody></table>` : missing("No saved trades match.")}` : "")
      + `<div class="section-head"><h2 class="display d2">Findings</h2><span class="note">${r.findings.length} match${r.findings.length === 1 ? "es" : ""}</span></div>
        ${r.findings.length ? `<ul class="rows find-rows">${fRows}</ul>` : missing("No findings match.")}`)
    + legal("Saved findings and SEC Form 4 trades only; a trade's value is shares × price as filed. Matching is by written rules, word by word.");
  return { title: "Ask Argus", html };
});
// the split-view divider: the range input's value becomes the cut, a CSS variable the overlay is clipped by
document.addEventListener("input", e => { const r = e.target.closest?.(".sv-range"); if (r) r.parentElement.style.setProperty("--cut", r.value + "%"); });
// ===================== Backtest: every kind of finding at once, from the frozen event study (private) =====================
// Nothing is picked: every kind the study measured is listed, the small ones too, greyed. The numbers are the
// pre-registered ones only (docs/event-study-rules.md), and each kind sits beside its written paper-prediction rule
const BT_WINDOWS = [5, 20, 60];
function rangeRow(s, held, lim) {
  // one row of the range plot: the 95% range as a bar, the average as a dot (hollow when the sample is too small),
  // zero as a line, and the held-out year's average as an open diamond when there is one
  const W = 300, H = 26, x = v => W / 2 + (W / 2 - 8) * Math.max(-1, Math.min(1, v / lim));
  const r = s.range95, m = s.mean, cls = s.too_small ? "small" : dirc(m);
  return `<svg class="rrow" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><line class="z" x1="${W / 2}" x2="${W / 2}" y1="0" y2="${H}"/>
    ${r ? `<line class="rg ${s.too_small ? "small" : ""}" x1="${x(r[0]).toFixed(1)}" x2="${x(r[1]).toFixed(1)}" y1="13" y2="13"/>` : ""}
    ${m != null ? `<circle class="mn ${cls}" cx="${x(m).toFixed(1)}" cy="13" r="4.5"/>` : ""}
    ${held?.mean != null ? `<path class="ho" d="M${x(held.mean).toFixed(1)} 6 l5 7 l-5 7 l-5 -7 z"/>` : ""}</svg>`;
}
page("backtest", "tools", (w = "20") => {
  const top = head(crumbOf("tools", "Backtest"), "Backtest", "Every kind of finding at once: how its stock did against SPY over the next 5, 20 and 60 trading days, on past data, by rules written down before any result.",
    `<p class="lede-tags"><span class="sim">Historical, hypothetical</span></p>`);
  const S = D.study;
  if (!PRIVATE) return { title: "Backtest", html: top + privateOnly("It measures returns from licensed prices (internal use only), so it shows on the private copy only.") };
  if (!S?.development) return { title: "Backtest", html: top + missing("Not run yet. Run <code>python3 research/replay.py --accounting</code>, then <code>python3 research/event_study.py</code>.") };
  w = BT_WINDOWS.includes(+w) ? +w : 20;
  const dev = S.development, held = w === 60 ? null : S.held_out, rules = D.pred?.rules || {};
  const rows = Object.entries(dev).map(([rule, by]) => [rule, by[w]]).filter(([, s]) => s && s.n > 0).sort((a, b) => (a[1].too_small - b[1].too_small) || b[1].n - a[1].n);
  const none = Object.entries(dev).filter(([, by]) => !by[w] || !by[w].n).map(([rule]) => TITLE[rule] || rule);
  // one shared scale for every row: the widest range, rounded up to a whole 5%, at most 30%
  const lim = Math.min(.3, Math.max(.05, Math.ceil(Math.max(...rows.flatMap(([, s]) => (s.range95 || [s.mean || 0]).map(Math.abs))) * 20) / 20));
  const pr = rule => { const p = rules[rule]; if (!p) return `<span class="note">no paper rule</span>`;
    const scored = p.right + p.wrong;
    return `${esc(p.guess)}<span class="sub">${p.calls ? `${p.calls} call${p.calls === 1 ? "" : "s"} logged; ${scored ? `${p.right} of ${scored} right at 5 days` : "none scored yet"}` : "no calls logged yet"} · <a href="#research/live/predictions">Predictions</a></span>`; };
  const table = `<table class="bt"><thead><tr><th>Kind of finding</th><th class="n">Events</th><th class="n">Average</th><th class="n">Beat SPY</th>
    <th class="rcol"><span class="ax3"><i>−${Math.round(lim * 100)}%</i><i>0</i><i>+${Math.round(lim * 100)}%</i></span></th><th>Its paper-prediction rule</th></tr></thead><tbody>${rows.map(([rule, s]) => {
      const h = held?.[rule]?.[w];
      return `<tr class="${s.too_small ? "too-small" : ""}"><td><a href="#library">${esc(TITLE[rule] || rule)}</a>${s.too_small ? '<span class="sub">sample too small</span>' : s.range95 && s.range95[0] <= 0 && 0 <= s.range95[1] ? '<span class="sub">range includes 0</span>' : ""}</td>
        <td class="n">${s.n}<span class="sub">${s.companies} co.</span></td><td class="n ${s.too_small ? "" : dirc(s.mean)}">${pct(s.mean, 2)}</td><td class="n">${s.hit == null ? "–" : Math.round(s.hit * 100) + "%"}</td>
        <td class="rcol">${rangeRow(s, h && h.n ? h : null, lim)}</td><td class="prule">${pr(rule)}</td></tr>`; }).join("")}</tbody></table>`;
  const html = top + `<div class="filters" role="group" aria-label="Window">${BT_WINDOWS.map(k => `<button aria-pressed="${k === w}" data-go="#research/past/backtest/${k}">${k} trading days</button>`).join("")}</div>
    <div class="section-head"><h2 class="display d2">${w} trading days</h2><span class="note">Development years: entries before 2026.${w === 60 ? " The 60-day window was registered on 2026-12-13; its held-out year is 2027, run once from 2028-04-01." : held ? ` ◇ marks the held-out year (2026), run once on ${esc(S.held_out_made)}.` : ""}</span></div>
    ${rows.length ? table : missing("No kind has events in this window.")}
    <p class="note">Dot: the average excess return (the stock minus SPY over the same days, from the first open after the finding was public). Bar: the 95% range of that average, drawing whole companies at random 2,000 times. Hollow dot: under ${S.min_events} events, never a conclusion. A bar that crosses 0 means the average could easily be chance.</p>
    ${none.length ? `<p class="src">No events in this window yet: ${none.map(esc).join(", ")}. Most rest on sources saved only recently.</p>` : ""}
    <p class="src">${S.events} findings measured (${S.sources.live} live, ${S.sources.replayed} replayed on past data, point in time). Prices ${S.prices_from} to ${S.prices_to}. The universe is today's watched companies, so companies that shrank or vanished are missing (survivorship bias). Rules: docs/event-study-rules.md, frozen 2026-12-11. Paper-prediction rules: version ${D.pred?.version ?? "–"}, ${D.pred?.logged ?? 0} calls logged in all.</p>
    <p class="legal">Historical and hypothetical: what happened after each kind of finding, on past data. A difference doesn't show the finding caused it. Not a forecast and not investment advice.</p>`;
  return { title: "Backtest", html };
});
// ===================== Games: two quizzes on what's already filed. Never a forecast; scores stay in this browser =====================
const GAME_KEY = { hl: "secCrawler.game.hl", name: "secCrawler.game.name" };
const gScore = k => { try { return JSON.parse(localStorage.getItem(GAME_KEY[k])) || { played: 0, right: 0, streak: 0, best: 0 }; } catch { return { played: 0, right: 0, streak: 0, best: 0 }; } };
const gSave = (k, ok) => { const s = gScore(k); s.played++; if (ok) { s.right++; s.streak++; s.best = Math.max(s.best, s.streak); } else s.streak = 0;
  try { localStorage.setItem(GAME_KEY[k], JSON.stringify(s)); } catch { /* private browsing: the score just isn't kept */ } return s; };
const gLine = s => s.played ? `${s.right} right of ${s.played} · streak ${s.streak} · best ${s.best}` : "Not played yet";
const pick = xs => xs[Math.floor(Math.random() * xs.length)];
// higher or lower: four real quarters of one company's revenue; was the next one higher or lower? (equal quarters skipped)
const hlPool = () => Object.entries(D.q || {}).map(([t, q]) => [t, q.s.Revenue]).filter(([, r]) => r?.length >= 6);
let hlRound = null, nameRound = null;
function hlNew() {
  const pool = hlPool(); if (!pool.length) return null;
  for (let tries = 0; tries < 50; tries++) {
    const [t, r] = pick(pool), i = 3 + Math.floor(Math.random() * (r.length - 4));
    if (r[i + 1] && r[i + 1][1] !== r[i][1]) return { t, shown: r.slice(i - 3, i + 1), next: r[i + 1], done: null };
  }
  return null;
}
function hlBars(pts, reveal) {
  const all = reveal ? [...pts, reveal] : pts, W = 560, H = 190, hi = Math.max(...all.map(p => p[1]), 0), n = pts.length + 1, bw = (W - 20) / n;
  const y = v => 22 + (H - 52) * (1 - v / (hi || 1));
  return `<svg class="qchart hl" viewBox="0 0 ${W} ${H}" role="img" aria-label="Revenue for four quarters, then the hidden one">
    ${all.map((p, i) => { const x = 10 + i * bw + bw * .18, w = bw * .64, last = i === pts.length, cls = last ? (p[1] > pts[pts.length - 1][1] ? "up" : "neg") : i === pts.length - 1 ? "last" : "";
      return `<rect class="qb ${cls}" x="${x.toFixed(1)}" y="${y(p[1]).toFixed(1)}" width="${w.toFixed(1)}" height="${(H - 30 - y(p[1])).toFixed(1)}"/>
        <text class="vlab" x="${(x + w / 2).toFixed(1)}" y="${(y(p[1]) - 6).toFixed(1)}" text-anchor="middle">${big(p[1])}</text>
        <text class="axis" x="${(x + w / 2).toFixed(1)}" y="${H - 10}" text-anchor="middle">${qLabel(p[0])}</text>`; }).join("")}
    ${reveal ? "" : `<rect class="hl-q" x="${(10 + pts.length * bw + bw * .18).toFixed(1)}" y="40" width="${(bw * .64).toFixed(1)}" height="${H - 70}"/><text class="hl-qm" x="${(10 + pts.length * bw + bw / 2).toFixed(1)}" y="${H / 2 + 6}" text-anchor="middle">?</text>
      <text class="axis" x="${(10 + pts.length * bw + bw / 2).toFixed(1)}" y="${H - 10}" text-anchor="middle">next</text>`}</svg>`;
}
function hlHtml() {
  if (!hlRound) return missing("No company has six quarters of revenue saved yet.");
  const R = hlRound, last = R.shown[R.shown.length - 1], up = R.next[1] > last[1], c = coBy[R.t];
  const head2 = `<h3>${esc(R.t)}${c ? ` <span class="note">${esc(c.name)}</span>` : ""}</h3><p class="note">Revenue each quarter, as filed with the SEC. Was the next quarter's revenue higher or lower than ${big(last[1])}?</p>`;
  if (!R.done) return head2 + hlBars(R.shown) + `<div class="g-btns"><button class="g-btn" data-g="hl:up">Higher</button><button class="g-btn" data-g="hl:down">Lower</button></div>`;
  return head2 + hlBars(R.shown, R.next) + `<p class="g-res"><b>${R.done === (up ? "up" : "down") ? "Right." : "Not this time."}</b> ${qLabel(R.next[0])}: ${big(R.next[1])}, ${up ? "up" : "down"} ${pct(Math.abs(R.next[1] / last[1] - 1)).replace(/^[+−]/, "")} from ${big(last[1])}.${R.next[2] ? " (That quarter is worked out as the full year minus the first nine months.)" : ""}</p>
    <div class="g-btns"><button class="g-btn" data-g="hl:next">Next round</button><a class="act" href="#company/${R.t}/income">${esc(R.t)}'s income</a></div>`;
}
// name the filing: clues from one real saved filing, its form's name left out; four choices
const TELL = { "4": "Insiders (officers, directors, 10% owners) report each trade on Form 4, within two business days.",
  "144": "Form 144 is a notice of a planned sale of restricted or control shares, filed when the order is placed.",
  "8-K": "An 8-K reports a major event, item by item, within four business days.",
  "13D/G": "Anyone holding more than 5% of a company's shares files a Schedule 13D (if it may seek influence) or 13G (if passive).",
  "10-Q": "A 10-Q covers one quarter: the revenue period is about three months.",
  "10-K": "A 10-K covers the whole fiscal year: the revenue period is about twelve months." };
function nameNew() {
  const all = D.game?.filings || []; if (!all.length) return null;
  // the look-alike is always among the choices (a 10-Q with the 10-K, a Form 4 with the Form 144), so the clue decides
  const TWIN = { "10-Q": "10-K", "10-K": "10-Q", "4": "144", "144": "4", "8-K": "10-Q", "13D/G": "4" };
  const f = pick(all), rest = Object.keys(D.game.forms).filter(k => k !== f.a && k !== TWIN[f.a]).sort(() => Math.random() - .5);
  const others = [TWIN[f.a], ...rest].filter(Boolean).slice(0, 3);
  return { f, opts: [f.a, ...others].sort(() => Math.random() - .5), done: null };
}
function nameHtml() {
  if (!nameRound) return missing("No saved filings with enough detail yet.");
  const { f, opts, done } = nameRound, F = D.game.forms;
  const clues = `<h3>${esc(f.t)} <span class="note">filed ${fmt.day(f.d)} ${f.d.slice(0, 4)}</span></h3><ul class="g-clues">${f.clues.map(c => `<li>${esc(c)}</li>`).join("")}</ul>`;
  if (!done) return clues + `<p class="note">Which kind of filing is this?</p><div class="g-btns">${opts.map(o => `<button class="g-btn" data-g="name:${o}">${esc(F[o])}</button>`).join("")}</div>`;
  return clues + `<p class="g-res"><b>${done === f.a ? "Right." : "Not this time."}</b> It's a ${esc(F[f.a])}. ${TELL[f.a]}</p>
    <div class="g-btns"><button class="g-btn" data-g="name:next">Next round</button><a class="act" href="${esc(f.link)}" target="_blank" rel="noopener">The filing</a></div>`;
}
const GAMES = {
  hl: { title: "Higher or lower", what: "Four real quarters of a company's revenue. Was the next one higher or lower?", html: hlHtml, start: () => { hlRound = hlNew(); } },
  name: { title: "Name the filing", what: "Clues from a real filing, its name hidden. Which kind is it?", html: nameHtml, start: () => { nameRound = nameNew(); } },
};
page("games", "tools", (k) => {
  if (GAMES[k]) {
    const G = GAMES[k]; if (!(k === "hl" ? hlRound : nameRound)) G.start();
    return { title: G.title, html: head(crumbOf("tools", `<a href="#games">Games</a> / ${G.title}`), G.title, G.what) +
      `<p class="cap g-score" id="gScore">${gLine(gScore(k))}</p><div class="g-box" id="gBox">${G.html()}</div>` +
      legal(k === "hl" ? "Quarterly revenue from the SEC's XBRL company facts, as filed. Every quarter shown has already been reported." : "Clues from filings the crawler saved from SEC EDGAR, newest 30 of each kind.",
        "A quiz on what's already filed, not a forecast. The score is kept in this browser only.") };
  }
  return { title: "Games", html: head(crumbOf("tools", "Games"), "Games", "Two quizzes built from real filings. Nothing is made up and nothing is a forecast.") +
    `<div class="grid3 wf">${Object.entries(GAMES).map(([key, G]) => `<a class="pnl wf-card" href="#games/${key}"><h3>${G.title}</h3><div class="fig">${esc(gLine(gScore(key)).split(" · ")[0])}</div><p>${esc(G.what)}</p><span class="act">Play</span></a>`).join("")}</div>` };
});
document.addEventListener("click", e => {
  const b = e.target.closest?.("[data-g]"); if (!b) return;
  const [k, v] = b.dataset.g.split(":");
  if (v === "next") GAMES[k].start();
  else if (k === "hl" && hlRound && !hlRound.done) { hlRound.done = v; gSave("hl", v === (hlRound.next[1] > hlRound.shown[hlRound.shown.length - 1][1] ? "up" : "down")); }
  else if (k === "name" && nameRound && !nameRound.done) { nameRound.done = v; gSave("name", v === nameRound.f.a); }
  const box = $("#gBox"); if (box) { box.innerHTML = GAMES[k].html(); $("#gScore").textContent = gLine(gScore(k)); box.querySelector(".g-btn")?.focus(); }
});
// ===================== Workflows: three ready-made questions, each answered from saved data =====================
// Each one says how it was worked out and what it can't say. Timing lining up is never read as one thing causing another.
const dayDiff = (a, b) => Math.round((Date.parse(a + "T12:00:00Z") - Date.parse(b + "T12:00:00Z")) / 864e5);
const WINDOW = 10;   // days either side of a report
function aroundReports() {
  // every finding against its company's nearest 10-Q or 10-K: how many days after (+) or before (−) it was filed
  const out = { by: {}, rows: [], fromReport: 0, outside: 0, noReports: 0 };
  for (let o = -WINDOW; o <= WINDOW; o++) out.by[o] = 0;
  for (const f of D.findings) {
    if (f.rep) { out.fromReport++; continue; }
    const reps = D.reports?.[f.t] || [];
    if (!reps.length) { out.noReports++; continue; }
    const near = reps.map(([d, form]) => ({ d, form, off: dayDiff(f.d, d) })).sort((a, b) => Math.abs(a.off) - Math.abs(b.off))[0];
    if (Math.abs(near.off) > WINDOW) { out.outside++; continue; }
    out.by[near.off]++; out.rows.push({ f, ...near });
  }
  const sum = test => out.rows.filter(r => test(r.off)).length;
  out.before = sum(o => o < 0); out.on = sum(o => o === 0); out.after = sum(o => o > 0);
  return out;
}
function offsetBars(by) {
  // one bar per day from 10 before to 10 after; the report's own day amber, the rest gray
  const W = 1200, H = 190, n = 2 * WINDOW + 1, bw = (W - 40) / n, top = Math.max(1, ...Object.values(by));
  const bars = Object.entries(by).map(([o, v]) => { o = +o; const h = (H - 40) * v / top, x = 20 + (o + WINDOW) * bw;
    return `<rect class="${o === 0 ? "on" : "ob"}" x="${(x + 2).toFixed(1)}" y="${(H - 22 - h).toFixed(1)}" width="${(bw - 4).toFixed(1)}" height="${Math.max(h, v ? 1 : 0).toFixed(1)}"><title>${o === 0 ? "On the report's day" : `${Math.abs(o)} day${Math.abs(o) === 1 ? "" : "s"} ${o < 0 ? "before" : "after"}`}: ${v} finding${v === 1 ? "" : "s"}</title></rect>
      ${v ? `<text class="ov" x="${(x + bw / 2).toFixed(1)}" y="${(H - 27 - h).toFixed(1)}">${v}</text>` : ""}`; }).join("");
  const tick = (o, l, a = "middle") => `<text class="ot" text-anchor="${a}" x="${(a === "start" ? 20 : a === "end" ? W - 20 : 20 + (o + WINDOW + .5) * bw).toFixed(1)}" y="${H - 6}">${l}</text>`;
  return `<svg class="offbars" viewBox="0 0 ${W} ${H}" role="img" aria-label="Findings by day, from ${WINDOW} days before a report to ${WINDOW} after">
    <line class="base" x1="20" x2="${W - 20}" y1="${H - 22}" y2="${H - 22}"/>${bars}${tick(-10, "10 days before", "start")}${tick(-5, "5")}${tick(0, "report filed")}${tick(5, "5")}${tick(10, "10 days after", "end")}</svg>`;
}
const WF = {
  reports: {
    title: "Before and after each report", short: "Findings around each 10-Q and 10-K",
    figure: () => { const a = aroundReports(); return [`${a.before} · ${a.after}`, `findings in the ${WINDOW} days before a report · in the ${WINDOW} days after`]; },
    page() {
      const a = aroundReports(), kinds = {};
      a.rows.forEach(r => { const k = kinds[r.f.kind] ||= [0, 0, 0]; k[r.off < 0 ? 0 : r.off === 0 ? 1 : 2]++; });
      const firstF = D.findings.map(f => f.d).sort()[0], allReps = Object.values(D.reports || {}).flat().map(r => r[0]).sort();
      const rows = a.rows.sort((x, y) => y.f.d.localeCompare(x.f.d)).map(r => `<li class="click" data-go="#company/${r.f.t}/findings"><span class="d">${fmt.day(r.f.d)}</span>
        <span class="t"><b>${r.f.t}</b> · ${esc(r.f.title)}. <span class="note">${r.off === 0 ? "the day" : `${Math.abs(r.off)} day${Math.abs(r.off) === 1 ? "" : "s"} ${r.off < 0 ? "before" : "after"}`} its ${r.form} of ${fmt.day(r.d)}</span></span>${strength(r.f.s)}</li>`).join("");
      return head(crumbOf("research", `<a href="#workflows">Workflows</a> / Reports`), "Before and after each report",
        `Every finding set against its company's nearest quarterly (10-Q) or annual (10-K) report: was it dated in the ${WINDOW} days before it, on the day, or in the ${WINDOW} days after?`) +
        kfs([[`${WINDOW} days before`, `<b class="kfig">${a.before}</b>`], ["On the report's day", `<b class="kfig">${a.on}</b>`], [`${WINDOW} days after`, `<b class="kfig">${a.after}</b>`],
          ["Further from any report", a.outside], ["Made from the report itself (left out)", a.fromReport], ["Company with no saved report", a.noReports]]) +
        `<div class="block">${offsetBars(a.by)}<p class="src">Days counted on the calendar. Findings made from a report (its numbers, its risk factors) are left out: they land on its day by construction.</p></div>
        <div class="section-head"><h2 class="display d2">By kind</h2></div>
        ${Object.keys(kinds).length ? `<table><thead><tr><th>Kind</th><th class="n">Before</th><th class="n">On the day</th><th class="n">After</th></tr></thead><tbody>${Object.entries(kinds).sort((x, y) => (y[1][0] + y[1][1] + y[1][2]) - (x[1][0] + x[1][1] + x[1][2]))
          .map(([k, v]) => `<tr><td>${esc(k)}</td><td class="n">${v[0]}</td><td class="n">${v[1]}</td><td class="n">${v[2]}</td></tr>`).join("")}</tbody></table>` : missing("No findings fall within ten days of a saved report.")}
        <div class="section-head"><h2 class="display d2">The findings</h2><span class="note">${a.rows.length}, newest first</span></div>
        ${a.rows.length ? `<ul class="rows find-rows">${rows}</ul>` : ""}` +
        legal(`Saved findings (from ${firstF ? fmt.day(firstF) + " " + firstF.slice(0, 4) : "–"}) and the 10-Q and 10-K filings the crawler saved (${allReps.length}, from ${allReps[0] ? allReps[0].slice(0, 4) : "–"}). Amended reports don't count as new ones.`,
          "Timing overlap, not cause: a finding near a report isn't explained by it.");
    } },
  outliers: {
    title: "Sector outliers this quarter", short: "Far from the middle of their own sector",
    figure: () => { const o = sectorOutliers(); return [String(o.rows.length), `outliers among ${o.cos} companies, on ${SECT_MEASURES.length} measures`]; },
    page() {
      const o = sectorOutliers();
      const rows = o.rows.map(r => `<div class="block ol"><h3><a href="#company/${r.t}/peers">${r.t}</a> · ${esc(r.measure)}</h3>
        <p class="note">${r.v.toFixed(1)}% against a ${esc(r.sector)} middle of ${r.med.toFixed(1)}%: ${r.z.toFixed(1)} typical spreads ${r.v > r.med ? "above" : "below"}.${r.wide ? ` Higher than ${r.wide}% of every large company ($1B+ quarterly revenue).` : ""}</p>
        ${strip(r.vals, r.v, `${r.measure}, ${r.sector}`, r.vals.length)}</div>`).join("");
      return head(crumbOf("research", `<a href="#workflows">Workflows</a> / Sector outliers`), "Sector outliers this quarter",
        `Each company's last four quarters against the others in its sector, on ${SECT_MEASURES.length} measures. An outlier is more than three typical spreads from its sector's middle.`) +
        kfs([["Outliers", `<b class="kfig">${o.rows.length}</b>`], ["Companies counted", o.cos], ["Newest quarters ending", o.span], ["Sectors with too few companies", o.small.join(", ") || "none"]]) +
        `<details class="formula"><summary>How "a typical spread" is measured</summary><p class="note">The middle is the sector's median. The typical spread is the median distance from it, times 1.4826 (so it matches a standard deviation when values are bell-shaped), and one extreme company can't stretch it. A sector needs ${OUT_MIN} companies with the measure; a company counts only if its newest quarter ended within ${OUT_RECENT} days of the newest one saved.</p></details>
        ${o.rows.length ? rows : missing("No company is that far from its sector's middle on any of the measures.")}` +
        legal("Quarterly numbers from the SEC's XBRL data (company facts), as filed. The wider ranking: SEC frames, every company with $1B+ quarterly revenue.", "An outlier is a description, not a judgement.");
    } },
  rates: {
    title: "Insider selling and the rate's direction", short: "Months the fed funds rate rose, fell or held", private: true,
    figure: () => { const m = D.insiderMonths?.months || []; return [String(m.length), `whole months of insider trades saved${PRIVATE ? "; the rate's direction from FRED, live" : ""}`]; },
    page() {
      const top = head(crumbOf("research", `<a href="#workflows">Workflows</a> / Rates`), "Insider selling and the rate's direction",
        "Open-market insider sales at the watched companies, month by month, set beside whether the fed funds rate was rising, falling or steady that month.");
      if (!PRIVATE) return top + privateOnly("The rate comes from FRED, asked live by your own copy (python3 argus_crawler.py --serve) and never saved.");
      return top + `<div id="wfRates">${ratesBody()}</div>` + legal("Insider trades: SEC Form 4 (the SEC's insider data sets for the last 12 quarters, then every Form 4 saved since; never a complete history). Rate: FRED series DFF, averaged by month, live, not saved.",
        "Timing overlap, not cause: months line up on a calendar, nothing more.");
    } },
};
const OUT_MIN = 5, OUT_RECENT = 120, OUT_Z = 3;
const PLACE_KEY = { "Revenue growth, last 4 quarters vs the 4 before": "growth", "Operating margin": "op_margin", "Net margin": "net_margin" };
function sectorOutliers() {
  // the newest quarter end saved anywhere; companies whose own newest quarter is much older aren't "this quarter"
  const ends = D.cos.map(c => QS(c.t)["Revenue"]?.slice(-1)[0]?.[0]).filter(Boolean).sort(), newest = ends[ends.length - 1];
  const fresh = c => { const e = QS(c.t)["Revenue"]?.slice(-1)[0]?.[0]; return e && newest && dayDiff(newest, e) <= OUT_RECENT; };
  const cos = D.cos.filter(fresh), rows = [], small = new Set();
  for (const sector of D.sectors) {
    const inS = cos.filter(c => c.sector === sector);
    for (const [measure, fn] of SECT_MEASURES) {
      const vals = inS.map(c => [c.t, fn(QS(c.t))]).filter(([, v]) => v != null && isFinite(v));
      if (vals.length < OUT_MIN) { if (inS.length) small.add(sector); continue; }
      const med = median(vals.map(v => v[1])), spread = 1.4826 * median(vals.map(v => Math.abs(v[1] - med)));
      if (!spread) continue;
      vals.forEach(([t, v]) => { const z = Math.abs(v - med) / spread;
        if (z > OUT_Z) { const pl = D.place?.co?.[t]?.measures?.[PLACE_KEY[measure]];
          rows.push({ t, sector, measure, v, med, z, vals: vals.map(x => x[1]), wide: pl?.pct != null ? Math.round(pl.pct) : null }); } });
    }
  }
  const fe = cos.map(c => QS(c.t)["Revenue"].slice(-1)[0][0]).sort();
  return { rows: rows.sort((a, b) => b.z - a.z), cos: cos.length, small: [...small], span: fe.length ? `${fmt.day(fe[0])} to ${fmt.day(fe[fe.length - 1])} ${fe[fe.length - 1].slice(0, 4)}` : "–" };
}
let ratesLive = null;
function ratesBody() {
  if (!ratesLive) return missing("Asking FRED…");
  if (ratesLive.status !== "ok") return missing(`No data: ${liveWhy(ratesLive)}.`);
  const dir = Object.fromEntries(ratesLive.months.map(([m, v, d]) => [m, [v, d]]));
  const months = (D.insiderMonths?.months || []).filter(r => dir[r[0]]).map(r => ({ m: r[0], sales: r[1], n: r[3], rate: dir[r[0]][0], d: dir[r[0]][1] }));
  if (!months.length) return missing("No month has both saved insider trades and a fed funds average.");
  const groups = ["falling", "steady", "rising"].map(d => { const g = months.filter(x => x.d === d);
    return [d, g.length, g.length ? median(g.map(x => x.sales)) : null, g.length ? median(g.map(x => x.n)) : null, g.reduce((s, x) => s + x.sales, 0)]; });
  // the chart: one bar per month (sales, orange: sales are the "down" colour), the rate as a silver line, and under
  // each month a gray mark for the rate's direction (a word in the hover, never a colour that could read as a signal)
  const W = 1200, H = 260, n = months.length, bw = (W - 100) / n, top = Math.max(...months.map(x => x.sales)), rs = months.map(x => x.rate), rLo = Math.min(...rs), rHi = Math.max(...rs);
  const y = v => 190 - 170 * v / top, ry = v => 190 - 170 * (v - rLo) / ((rHi - rLo) || 1), cx = i => 40 + (i + .5) * bw;
  const svg = `<svg class="ratebars" viewBox="0 0 ${W} ${H}" role="img" aria-label="Insider sales by month, with the fed funds rate">
    ${months.map((x, i) => `<rect class="sb" x="${(cx(i) - bw * .38).toFixed(1)}" y="${y(x.sales).toFixed(1)}" width="${(bw * .76).toFixed(1)}" height="${(190 - y(x.sales)).toFixed(1)}"><title>${x.m}: ${compactUsd(x.sales)} of sales (${x.n}); rate ${x.rate.toFixed(2)}%, ${x.d}</title></rect>
      <text class="dm" x="${cx(i).toFixed(1)}" y="208">${x.d === "rising" ? "▲" : x.d === "falling" ? "▼" : "–"}</text>`).join("")}
    <polyline class="rl" points="${months.map((x, i) => `${cx(i).toFixed(1)},${ry(x.rate).toFixed(1)}`).join(" ")}"/>
    <text class="ax" x="4" y="24">${compactUsd(top)}</text><text class="ax rax" x="${W - 4}" y="${ry(rHi) + 4}">${rHi.toFixed(2)}%</text><text class="ax rax" x="${W - 4}" y="${ry(rLo) + 4}">${rLo.toFixed(2)}%</text>
    ${months.map((x, i) => x.m.endsWith("-01") || i === 0 ? `<text class="ax" x="${cx(i).toFixed(1)}" y="${H - 22}" text-anchor="middle">${x.m.slice(0, 4)}</text>` : "").join("")}
    </svg><p class="note">Bars: insider sales a month. Line: the fed funds rate, monthly average. Under each month: ▲ rising, ▼ falling, – steady.</p>`;
  const lo = D.insiderMonths?.left_out || [];
  return kfs(groups.map(([d, k, med, mn]) => [`Rate ${d} (${k} month${k === 1 ? "" : "s"})`, med == null ? "–" : `<b class="kfig">${compactUsd(med)}</b> <span class="note">middle month, ${Math.round(mn)} sales</span>`])) +
    `<div class="block">${svg}${lo.length ? `<details class="formula"><summary>${lo.length} trade${lo.length === 1 ? "" : "s"} left out of the sums</summary><p class="note">Each is priced hundreds of times above its company's usual trade price: a slip in the filing, or another share class. Counted, they would swamp every other month.</p><ul class="rows">${lo.map(x => `<li><span class="d">${fmt.day(x.d)} ${x.d.slice(0, 4)}</span><span class="t"><b>${x.t}</b> · filed at ${money(x.price, 0)} a share, against a usual ${money(x.usual, 0)}: ${compactUsd(x.v)} as filed</span><a class="note" href="${esc(x.link)}" target="_blank" rel="noopener">filing ↗</a></li>`).join("")}</ul></details>` : ""}
    <p class="src">A month counts as rising or falling when its average rate moved more than ${ratesLive.steady} points from the month before. ${months.length} months from ${months[0].m} to ${months[n - 1].m}; the month still running is left out. Middle month = the median, so one huge sale can't set it.</p></div>
    <p class="src">${FRED_NOTICE} <a href="https://fred.stlouisfed.org/docs/api/terms_of_use.html" target="_blank" rel="noopener">FRED API terms of use</a>. Fetched ${esc(ratesLive.fetched || "")}, kept in memory only.</p>`;
}
page("workflows", "research", (k) => {
  const list = Object.entries(WF).filter(([, w]) => PRIVATE || !w.private);
  if (k && WF[k]) {   // the rates page opens on the public copy too, to say it is private only
    const w = WF[k];
    return { title: w.title, html: w.page(), after: () => {
      if (k === "rates" && PRIVATE && !ratesLive) live("/api/rates").then(d => { ratesLive = d; const el = $("#wfRates"); if (el) el.innerHTML = ratesBody(); });
    } };
  }
  return { title: "Workflows", html: head(crumbOf("research", "Workflows"), "Workflows", `${PRIVATE ? "Three" : "Two"} questions the crawler can answer from what it has saved, each worked out the same way every time.`) +
    `<div class="${list.length === 2 ? "grid2" : "grid3"} wf">${list.map(([key, w]) => { const [fig, cap] = w.figure();
      return `<a class="pnl wf-card" href="#workflows/${key}"><h3>${esc(w.title)}</h3><div class="fig">${esc(fig)}</div><p>${esc(cap)}</p><span class="act">Open</span></a>`; }).join("")}</div>` +
    `<p class="src">Or ask your own question: <a href="#ask">Ask Argus</a>.</p>` };
});
// ===================== Data =====================
const statusWord = s => ({ ok: "ok", partly: "partly", failed: "failed", "key missing": "key missing", "not fetched": "not fetched" }[s] || s || "unknown");
function sourceCredit(name) {
  return esc(name).replace("GDELT", '<a href="https://www.gdeltproject.org/">The GDELT Project</a>');
}
function sourcesTable() {
  return `<table class="src-table"><thead><tr><th>Source</th><th>What it gives</th><th>Status</th><th>Saved</th><th>Terms</th></tr></thead><tbody>${D.sources.map(s =>
    `<tr><td><b>${sourceCredit(s.name)}</b>${s.private ? ' <span class="private">Private copy only</span>' : ""}</td><td>${esc(s.what)}</td><td class="${s.status === "ok" ? "" : "warn"}">${esc(statusWord(s.status))}${s.detail ? `<span class="sub">${esc(s.detail)}</span>` : ""}</td><td>${esc(s.saved || "")}</td><td class="note">${esc(s.terms || "")}</td></tr>`).join("")}</tbody></table>`;
}
page("sources", "data", () => ({ title: "Sources", html: head(crumbOf("data", "Sources"), "Sources", "Every outside source, what it gives, how the last fetch went, and the terms it comes with.") + sourcesTable() +
  `<p class="src">Official APIs and public data files only. No scraping, no paywalls, no article text saved.</p>` }));
// one card per dataset: the span saved leads (it's what the page is for), then how often it's refreshed, how much,
// and one real row from it, newest first, with its link. Nothing saved: the card says so instead of a sample
const monthYear = d => new Date(d + "T12:00:00Z").toLocaleDateString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });
function coverageCard(c) {
  const span = c.first ? (c.first.slice(0, 7) === c.last.slice(0, 7) ? monthYear(c.first) : `${monthYear(c.first)} – ${monthYear(c.last)}`) : "no dates";
  const months = c.first ? (+c.last.slice(0, 4) - +c.first.slice(0, 4)) * 12 + (+c.last.slice(5, 7) - +c.first.slice(5, 7)) + 1 : null;
  const long = months == null ? "" : months >= 24 ? `${Math.floor(months / 12)} years` : `${months} month${months === 1 ? "" : "s"}`;
  return `<div class="pnl covc"><p class="cap">${sourceCredit(c.source)}${c.private ? ' <span class="private">Private copy only</span>' : ""}</p><h3>${esc(c.name)}</h3>
    <div class="fig">${esc(span)}</div><p class="note">${long ? long + " saved" : "Saved as quarters, not days"}</p>
    ${kfs([["Refreshed", esc(c.every)], ["Saved", esc(c.n)]])}
    ${c.sample ? `<p class="covs"><span class="cap">Newest row</span>${esc(c.sample)}${c.link ? ` <a href="${esc(c.link)}" target="_blank" rel="noopener">source ↗</a>` : ""}</p>`
      : `<p class="covs note">${c.link ? `No single row to show: it's a whole data set. <a href="${esc(c.link)}" target="_blank" rel="noopener">About it ↗</a>` : "Nothing saved yet."}</p>`}</div>`;
}
page("coverage", "data", () => ({ title: "Coverage", html: head(crumbOf("data", "Coverage"), "Coverage", "What each source has saved: how far back, how often it's refreshed, and one real row from each. Then all of them on one time axis, with their limits.") +
  ((D.coverage || []).length ? `<div class="grid3 covg">${D.coverage.map(coverageCard).join("")}</div>` : missing("No datasets saved yet: run a check first.")) +
  `<p class="src">${PRIVATE ? "FRED isn't here: its numbers are never saved, only asked live." : "FINRA data and prices are left out of the public copy; FRED numbers are never saved."}</p>
  <div class="section-head"><h2 class="display d2">On one time axis</h2></div>` }), ["coverage"]);
page("filings", "data", t => ({ title: "Filings", html: head(crumbOf("data", "Filings"), "Filings", "Everything the crawler saved, newest first. Open one to see what it said. Press / to search."),
  after: () => { const fq = $("#fq"); if (t && fq) { fq.value = t.toUpperCase(); fq.dispatchEvent(new Event("input")); } } }), ["filings"]);
page("data/prices", "data", () => {
  const rows = D.priceCoverage || [];
  const body = !PRIVATE ? privateOnly("Prices are licensed for personal use, so their coverage shows on the private copy only.")
    : !rows.length ? missing("No prices saved yet.")
    : `<table><thead><tr><th>Ticker</th><th>First day</th><th>Last day</th><th class="n">Days saved</th><th class="n">Trading days missing</th><th class="n">With volume</th><th class="n">Closes that differ</th></tr></thead><tbody>${rows.map(r =>
      `<tr><td class="tk">${r.ticker}</td><td>${r.first || "–"}</td><td>${r.last || "–"}</td><td class="n">${r.days}</td><td class="n ${r.missing ? "warn" : ""}">${r.missing == null ? "unknown" : r.missing}</td><td class="n">${r.volume ?? "–"}</td><td class="n ${r.differs ? "warn" : ""}">${r.differs}</td></tr>`).join("")}</tbody></table>
      <p class="src">"Missing" counts SPY's saved trading days between a ticker's first and last day that the ticker lacks, so holidays never count; without SPY it's unknown. "Differ": days where ${PX}'s close was more than a cent from the one already saved; the saved one stays.</p>`;
  return { title: "Prices", html: head(crumbOf("data", "Prices"), "Prices", "Daily prices saved per company: five years of past prices, then each day's close.") + body };
});
// the Data hub: the web, then every source at a glance
// ---- the Data hub: every source as an "agent" hanging over a web that lies flat, beams down to the companies it
// reads about, then a strip with each one's latest state. Amber agents failed on their last fetch.
const SRC_TINTS = ["226 230 238", "200 190 245", "170 205 245", "245 215 160", "180 230 215", "240 200 170", "210 215 225", "190 210 250"];
// ---- Data: six agents over a dotted map of the US. Each agent is one kind of data the crawler gathers; its beams go
// to the states the companies it has data for say their business is in (the SEC's own address field). Hover an
// agent (or tab to it) and a spider crawls its beam; with nothing hovered it crawls the beam of an agent with
// filings on the newest day. The map: Natural Earth's public-domain outlines turned into dots (tools/us_dots.py).
const strandCos = sid => [...new Set((D.web?.rows || []).filter(r => r[1] === sid).map(r => r[0]))];
const AGENTS = [
  { name: "Form 4", what: "insider buys and sales", sid: "4", src: "sec-edgar-filings", go: "#insiders" },
  { name: "Form 144", what: "planned insider sales", sid: "144", src: "sec-edgar-filings", go: "#filings" },
  { name: "13D / 13G", what: "stakes over 5%", sid: "13", src: "sec-edgar-filings", go: "#filings" },
  { name: "XBRL", what: "quarterly numbers", cos: () => Object.keys(D.q || {}), src: "sec-xbrl-frames", go: "#coverage" },
  { name: "News", what: "GDELT stories", cos: () => Object.keys(D.stories || {}), src: "gdelt-company-news", go: "#data/src/gdelt-company-news" },
  ...(PRIVATE ? [{ name: "Macro", what: "rates, prices, jobs (FRED)", national: true, src: "fred", go: "#data/src/fred" }] : []),
  { name: "Power", what: "US electricity use (EIA)", national: true, src: "eia-grid-monitor", go: "#data/power", say: () => powerLine() },
  { name: "Attention", what: "Wikipedia readers", cos: () => Object.keys(D.attn?.cos || {}), src: "wikimedia-pageviews", go: "#data/attention", say: () => attnLine() },
  { name: "Positioning", what: "who holds futures (CFTC)", national: true, src: "cftc-commitments-of-traders", go: "#data/positioning", say: () => posLine() },
].map((a, idx) => {
  const n = String(idx + 1).padStart(2, "0");
  const tickers = a.national ? [] : a.sid ? strandCos(a.sid) : a.cos();
  const byState = {}, abroad = [];
  tickers.forEach(t => { const c = coBy[t]; if (!c) return; if (c.st) (byState[c.st] ??= []).push(t); else abroad.push(t); });
  const src = (D.sources || []).find(x => x.id === a.src);
  const fresh = a.sid ? (D.web?.rows || []).some(r => r[1] === a.sid && r[2] === D.web.newest) : false;
  return { ...a, n, tickers, byState, abroad, status: src ? src.status : null, fresh };
});
const agentLine = a => a.say ? a.say() : a.national ? (a.status ? "The whole US: national series, fetched live when the page is served, never saved." : "Not on this copy: FRED is fetched live on your own copy only.")
  : !a.tickers.length ? `No ${a.name} data saved${a.sid ? ` in the last ${D.web?.days || 30} days` : ""}.`
  : `${a.tickers.length} compan${a.tickers.length === 1 ? "y" : "ies"} in ${Object.keys(a.byState).length} state${Object.keys(a.byState).length === 1 ? "" : "s"}`
    + (a.abroad.length ? `, ${a.abroad.length} based outside the US (${a.abroad.join(", ")})` : "") + (a.sid ? `, filed in the last ${D.web.days} days` : "") + ".";
page("data", "data", () => {
  const src = D.sources || [], tint = (a, k) => a.status === "ok" || a.status === "live" ? SRC_TINTS[k % SRC_TINTS.length] : "240 180 90";
  const html = `<div class="page-head" style="padding-bottom:0;position:relative;z-index:2"><p class="crumb">Data</p><h1 class="display d1">Data</h1>
      <p class="lede">Where every number comes from: ${["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"][AGENTS.length] || AGENTS.length} agents gather it, ${src.length} sources answer them. The beams go to the states the companies give the SEC as their business address.</p></div>
    <div class="agents usmap" id="agents"><canvas id="agCv" aria-hidden="true"></canvas>${AGENTS.map((a, k) => `<a class="agent" data-k="${k}" href="${a.go}"
      aria-describedby="agLine"><span class="ag-n">AGENT ${a.n}</span><b>${esc(a.name)}</b><small>${esc(a.what)}</small></a>`).join("")}
      <p class="ag-line" id="agLine" aria-live="polite"></p></div>
    <p class="src">Power · ${esc(D.eiaCredit)}</p>
    <div class="srcstrip">${src.map((a, k) => `<a href="#data/src/${a.id}"><span class="lab"><i style="background:rgb(${tint(a, k)})"></i>${esc(a.name)}${a.private ? " · private" : ""}</span>
      <b class="${a.status === "ok" || a.status === "live" ? "" : "warn"}">${esc(statusWord(a.status))}</b><small>${esc(a.saved || a.detail || a.every)}</small></a>`).join("")}</div>
    <div class="section-head"><h2 class="display d2">Every source</h2><span class="note"><a href="#coverage">What each one has saved, on one time axis →</a></span></div>${sourcesTable()}` +
    legal("Official APIs and public data files only. Private sources (FINRA, licensed prices) never reach the public copy; FRED is fetched when the page opens and never saved. "
      + "Map: Natural Earth (public domain), lower 48 states; a company's state is the business address in its SEC filings, not where its work happens.");
  let raf = 0, alive = true, hover = null, t0 = null, intro = Web.reduce() ? 1 : 0, walk = 0, last = 0;
  const auto = AGENTS.findIndex(a => a.fresh && Object.keys(a.byState).length);
  const line = () => { const a = AGENTS[hover ?? (auto >= 0 ? auto : 0)]; $("#agLine").textContent = `Agent ${a.n} · ${a.name}: ${agentLine(a)}`; };
  const paint = now => {
    raf = 0; if (!alive || document.hidden) return; const cv = $("#agCv"); if (!cv || !D.map) return;
    if (intro < 1) { t0 ??= now; intro = Math.min(1, (now - t0) / 1400); }
    const { c, W, H } = Web.fit(cv), small = W < 680, M = D.map;
    // the map lies tilted away from you: rows further back (north) are a little narrower and squeezed
    const mw = Math.min(W * (small ? .96 : .74), (H * .62) / (M.aspect * .62)), top = H * (small ? .36 : .3), cx = W / 2;
    const proj = (x, y) => { const back = 1 - y / M.aspect; return [cx + (x - .5) * mw * (1 - .16 * back), top + y * mw * .62]; };
    const sel = hover ?? (auto >= 0 ? auto : null), A = sel != null ? AGENTS[sel] : null;
    const lit = new Set(AGENTS.flatMap(a => Object.keys(a.byState))), on = new Set(A ? Object.keys(A.byState) : []);
    for (const [x, y, st] of M.dots) {
      const [px, py] = proj(x, y), here = on.has(st), any = lit.has(st);
      c.globalAlpha = intro * (here ? .95 : any ? .55 : .24);
      c.fillStyle = here ? "#00e5b0" : "#94a3b8";
      c.beginPath(); c.arc(px, py, here ? 1.8 : 1.3, 0, 7); c.fill();
    }
    c.globalAlpha = 1;
    // the agents sit in an arc above the map; their HTML labels are moved to match
    const spots = AGENTS.map((a, k) => small ? [W * (.17 + (k % 3) * .33), H * (.05 + Math.floor(k / 3) * .13)]
      : [W * (.08 + .84 * k / (AGENTS.length - 1)), H * (.08 + .07 * Math.abs(k - (AGENTS.length - 1) / 2) / ((AGENTS.length - 1) / 2))]);
    let walkPath = null;
    AGENTS.forEach((a, k) => {
      const [ax, ay] = spots[k], el = $(`.agent[data-k="${k}"]`), me = k === sel, ok = a.status === "ok" || a.status === "live";
      if (el) { el.style.left = ax + "px"; el.style.top = (ay + 10) + "px"; el.classList.toggle("on", me); }
      const col = !ok ? "251 191 36" : "56 189 248";
      const targets = a.national ? (a.status ? [["DC", 1]] : []) : Object.entries(a.byState).map(([st, ts]) => [st, ts.length]);
      targets.forEach(([st, n]) => { const ctr = M.centers[st]; if (!ctr) return; const [tx, ty] = proj(ctr[0], ctr[1]);
        // each beam leaves from under the agent's name, drops, then bends toward its state, so beams never cross names
        const sx = ax, sy = ay + (small ? 34 : 54), qx = ax, qy = ty;
        c.strokeStyle = `rgb(${col} / ${(me ? .55 : .1) * intro})`; c.lineWidth = me ? Math.min(2.4, .8 + Math.sqrt(n) * .5) : .7;
        c.beginPath(); c.moveTo(sx, sy); c.quadraticCurveTo(qx, qy, tx, ty); c.stroke();
        if (me && (!walkPath || n > walkPath.n)) walkPath = { ax: sx, ay: sy, qx, qy, tx, ty, n }; });
      c.shadowColor = `rgb(${col})`; c.shadowBlur = me ? 12 : 6; c.fillStyle = `rgb(${col})`;
      c.beginPath(); c.arc(ax, ay, me ? 4.5 : 3.5, 0, 7); c.fill(); c.shadowBlur = 0;
      c.strokeStyle = `rgb(${col} / .6)`; c.lineWidth = 1; c.beginPath(); c.ellipse(ax, ay, 15, 5.5, -.25, 0, 7); c.stroke();
    });
    // the spider on the chosen beam (its busiest state): it walks there and back while it holds the token
    let moving = false;
    if (walkPath && intro >= 1) {
      moving = !Web.reduce() && Web.spider.take("map");
      if (!moving) Web.spider.give("map");
      if (moving) { walk += Math.min(.05, (now - (last || now)) / 1000) * .22; }
      last = now;
      const u = moving ? .5 - .5 * Math.cos(walk * Math.PI) : 1, { ax, ay, qx, qy, tx, ty } = walkPath;
      const bx = (1 - u) * (1 - u) * ax + 2 * (1 - u) * u * qx + u * u * tx, by = (1 - u) * (1 - u) * ay + 2 * (1 - u) * u * qy + u * u * ty;
      const dx = 2 * (1 - u) * (qx - ax) + 2 * u * (tx - qx), dy = 2 * (1 - u) * (qy - ay) + 2 * u * (ty - qy);
      const back = Math.floor(walk) % 2 === 1;   // every other trip it walks back up the thread
      Web.walker(c, bx, by, Math.atan2(dy, dx) + (back ? Math.PI : 0), walk * 30, .9, false);
    }
    if (intro < 1 || moving) raf = requestAnimationFrame(paint);
  };
  const go = () => { if (!raf) raf = requestAnimationFrame(paint); };
  const vis = () => { if (!document.hidden) { last = 0; go(); } };
  const mo = new MutationObserver(go);
  const contractsHtml = D.contracts?.by_ticker ? `<div class="section-head"><h2 class="display d2">Federal contract obligations</h2><span class="note">USAspending.gov API v2 · public domain · obligations are not company revenue</span></div>
    <div class="grid3">${Object.entries(D.contracts.by_ticker).map(([tk, info]) => {
      const last = (info.years || []).slice(-1)[0], prev = (info.years || []).slice(-2, -1)[0];
      return `<div class="pnl"><h3><a href="#company/${esc(tk)}">${esc(tk)}</a> · ${esc(info.name)}</h3><div class="fig">${last ? "$" + last[1].toFixed(2) + "B" : "–"}</div><p>${last ? `FY${last[0]} obligations${prev ? ` (FY${prev[0]}: $${prev[1].toFixed(2)}B)` : ""}.` : "No fiscal year data."}</p><p class="note">UEI ${esc(info.uei)}</p></div>`;
    }).join("")}</div>` : "";
  const fdaHtml = D.fda?.recalls?.length ? `<div class="section-head"><h2 class="display d2">FDA drug enforcement</h2><span class="note">openFDA Drug Enforcement API · newest ${D.fda.recalls.length} reports · public domain</span></div>
    <ul class="rows">${D.fda.recalls.slice(0, 8).map(r => `<li><span class="d">${esc(r.date)}</span><span class="t"><b>${esc(r.firm)}</b> · ${esc(r.reason)}</span><span class="note">${esc(r.cls)}</span></li>`).join("")}</ul>` : "";
  return { title: "Data", html: html + contractsHtml + fdaHtml, stop: () => { alive = false; Web.spider.give("map"); removeEventListener("resize", go); document.removeEventListener("visibilitychange", vis); mo.disconnect(); },
    after: () => {
      if (!D.map) { $("#agents").insertAdjacentHTML("beforeend", missing("The US map file (dashboard/static/us-dots.json) is missing: run tools/us_dots.py to make it.")); }
      $$(".agent").forEach(el => { const k = +el.dataset.k, on = () => { hover = k; walk = 0; line(); go(); }, off = () => { hover = null; walk = 0; line(); go(); };
        el.addEventListener("mouseenter", on); el.addEventListener("focus", on); el.addEventListener("mouseleave", off); el.addEventListener("blur", off); });
      addEventListener("resize", go); document.addEventListener("visibilitychange", vis);
      mo.observe(root, { attributes: true, attributeFilter: ["data-mode"] });
      line(); go();
    } };
});
// ---- a dated line chart on one scale. series: [{pts: [[day, value|null], ...], cls}] (null leaves a gap);
// opts.fmt writes the left axis, opts.xl(day) gives a bottom label or "" (default: the first day of each month)
const MONS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
// a count for an axis: 2,604 / 18K / 366K / 1.2M
const count = v => Math.abs(v) >= 1e6 ? (v / 1e6).toFixed(1) + "M" : Math.abs(v) >= 1e4 ? Math.round(v / 1e3) + "K" : Math.round(v).toLocaleString("en-US");
function tsLine(series, { W = 640, H = 250, fmt = count, label = "", xl = null, zero = false } = {}) {
  const m = { t: 12, b: 26, l: 46, r: 6 };
  const all = series.flatMap(sr => sr.pts.map(p => p[1])).filter(v => v != null).concat(zero ? [0] : []);
  if (!all.length) return "";
  const lo0 = Math.min(...all), hi0 = Math.max(...all), pad = (hi0 - lo0) * .08 || Math.abs(hi0) * .05 || 1, lo = lo0 - pad, hi = hi0 + pad;
  const days = [...new Set(series.flatMap(sr => sr.pts.map(p => p[0])))].sort(), ix = Object.fromEntries(days.map((d, i) => [d, i]));
  const x = d => m.l + (W - m.l - m.r) * (days.length > 1 ? ix[d] / (days.length - 1) : .5), y = v => m.t + (H - m.t - m.b) * (hi - v) / (hi - lo);
  const path = pts => { let out = "", pen = false; pts.forEach(([d, v]) => { if (v == null) { pen = false; return; } out += (pen ? "L" : "M") + x(d).toFixed(1) + " " + y(v).toFixed(1); pen = true; }); return out; };
  const grid = (zero && lo0 < 0 && hi0 > 0 ? [lo0, hi0] : [lo0, (lo0 + hi0) / 2, hi0]).map(v => `<line class="g" x1="${m.l}" x2="${W - m.r}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/><text class="ax" x="${m.l - 10}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end">${fmt(v)}</text>`).join("");
  let prev = ""; const lab = xl || (d => { const k = d.slice(0, 7); if (k === prev) return ""; prev = k; return `${MONS[+d.slice(5, 7) - 1]} ’${d.slice(2, 4)}`; });
  const labels = days.map(d => [d, lab(d)]).filter(([, t]) => t), step = Math.ceil(labels.length / 6);
  const xs = labels.filter((_, i) => i % step === 0).map(([d, t]) => `<text class="ax" x="${x(d).toFixed(1)}" y="${H - 9}" text-anchor="middle">${t}</text>`).join("");
  const z = zero ? `<line class="z" x1="${m.l}" x2="${W - m.r}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}"/>${Math.min(Math.abs(y(0) - y(lo0)), Math.abs(y(0) - y(hi0))) > 14 ? `<text class="ax" x="${m.l - 10}" y="${(y(0) + 4).toFixed(1)}" text-anchor="end">0</text>` : ""}` : "";
  return `<svg class="tsl" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}">${grid}${z}${xs}${series.map(sr => `<path class="${sr.cls || "l"}" d="${path(sr.pts)}"/>`).join("")}</svg>`;
}
const twh = v => (v / 1e6).toFixed(2) + " TWh", gwAvg = mwh => (mwh / 1000).toFixed(1) + " GW";
const dayName = d => new Date(d + "T12:00:00Z").toLocaleDateString("en-US", { weekday: "long", timeZone: "UTC" });
const hourUtc = h => `${fmt.day(h.slice(0, 10))}, ${h.slice(11, 13)}:00 UTC`;
function powerLine() {
  const n = D.grid?.newest;
  if (!D.grid) return "No electricity data saved yet (it needs EIA_API_KEY).";
  return n ? `The lower 48 used ${twh(n.mwh)} on ${fmt.day(n.day)}, ${pct(n.ratio - 1)} against the usual for a ${dayName(n.day)} at this time of year.`
    : "Electricity use saved, but not enough past years to say what's usual.";
}
// contracts, signed: +12,345 / −2,617,385
const ctr = v => (v < 0 ? "\u2212" : v > 0 ? "+" : "") + Math.abs(v).toLocaleString("en-US");
function posLine() {
  const P = D.pos;
  if (!P) return "No CFTC positions saved yet.";
  const ends = P.markets.filter(m => m.pct != null && (m.pct <= 5 || m.pct >= 95));
  return `${P.markets.length} futures markets, week of ${fmt.day(P.markets[0].newest)}. ` + (ends.length
    ? `At the edge of their last three years: ${ends.map(m => `${m.name.split(" (")[0]} (${m.groups[0].name}, ${m.pct <= 5 ? "near the low" : "near the high"})`).join("; ")}.`
    : "None at the edge of its last three years.");
}
function attnLine() {
  const cos = Object.entries(D.attn?.cos || {}).filter(([, v]) => v.now?.ratio != null).sort((a, b) => b[1].now.ratio - a[1].now.ratio);
  if (!cos.length) return "No Wikipedia views saved yet.";
  const [t, v] = cos[0];
  return `${cos.length} companies' articles. Most read against their usual on ${fmt.day(v.now.day)}: ${t}, ${v.now.ratio.toFixed(1)}× its 90-day median.`;
}
page("data/power", "data", () => {
  const G = D.grid, crumb = `<a href="#data">Data</a> / Power`, lede = "How much electricity the lower 48 states use, each day and each hour, from the grid operators' own reports to EIA.";
  if (!G) return { title: "Power", html: head(crumb, "Power", lede) + missing("Nothing saved yet. It needs EIA_API_KEY in .env, then a check (or <code>python3 argus_crawler.py --grid-views</code>).") };
  const n = G.newest, h = G.hour;
  const kf = `<div class="kf">
      <div><span>${n ? `${dayName(n.day)}, ${fmt.day(n.day)}` : "Newest day"}</span>${n ? twh(n.mwh) : "–"}</div>
      <div><span>Usual for that weekday and season</span>${n ? twh(n.normal) : "–"}</div>
      <div><span>Against usual</span>${n ? pct(n.ratio - 1) : "–"}</div>
      <div><span>${h ? hourUtc(h.hour) : "Latest hour"}</span>${h ? gwAvg(h.mwh) : "–"}</div>
      <div><span>EIA's day-ahead forecast for that hour</span>${h?.forecast != null ? gwAvg(h.forecast) : "–"}</div></div>`;
  const daily = tsLine([{ pts: G.days.map(r => [r[0], r[2] != null ? r[2] * 1000 : null]), cls: "l2" }, { pts: G.days.map(r => [r[0], r[1] * 1000]) }],
    { fmt: v => (v / 1e6).toFixed(1), label: "Daily electricity use in the lower 48, the last year, with the usual level dashed" });
  let lastDay = "";
  // only hours with reported demand: EIA's newest hours carry a forecast before every operator has reported
  const hrs = G.hours.filter(r => r[1] != null);
  const hourly = tsLine([{ pts: hrs.map(r => [r[0], r[2]]), cls: "l2" }, { pts: hrs.map(r => [r[0], r[1]]) }],
    { fmt: v => (v / 1000).toFixed(0), label: "Hourly electricity use, the last three days, with EIA's day-ahead forecast dashed",
      xl: d => { const k = d.slice(0, 10); if (d.slice(11, 13) !== "00" || k === lastDay) return ""; lastDay = k; return fmt.day(k); } });
  const html = head(crumb, "Power", lede) +
    `<div class="two"><div>
      <div class="block"><h3>Each day, the last year <span class="note">TWh; dashed: the usual level</span></h3>${daily}
        <p class="src">A day is counted in Eastern time. "Usual" is the median of the same weekday up to three weeks either side of the date, in each of the five years before (${n ? n.n : "too few"} days for the newest one), because weekends and seasons change how much is used.</p></div>
      <div class="block"><h3>Each hour, the last three days <span class="note">GW on average; dashed: EIA's day-ahead forecast</span></h3>${hourly}
        <p class="src">Hours in UTC. Recent hours are often revised as operators send corrections; each check takes EIA's latest.</p></div>
    </div><div><div class="block kf-block"><h3>Key figures</h3>${kf}
      <p class="src">Saved from ${fmt.day(G.first)} ${G.first.slice(0, 4)}. Fetched ${G.fetched ? fmt.day(G.fetched) : "–"}.</p></div></div></div>` +
    legal(`${esc(D.eiaCredit)}. Hourly Electric Grid Monitor (Form EIA-930), public domain. <a href="https://www.eia.gov/electricity/gridmonitor/" target="_blank" rel="noopener">EIA's own page ↗</a>`,
      "Says how much was used, not why.");
  return { title: "Power", html };
});
// where this week's net sits between the lowest and highest of the last three years, with its percentile
function rangeBar(m) {
  if (m.pct == null) return `<span class="note">under a year saved</span>`;
  const span = m.hi - m.lo || 1, at = 100 * (m.groups[0].net - m.lo) / span, zero = m.lo < 0 && m.hi > 0 ? 100 * (0 - m.lo) / span : null;
  return `<span class="rng" title="Lowest ${ctr(m.lo)}, highest ${ctr(m.hi)} over ${m.n} weeks">${zero != null ? `<i class="z" style="left:${zero.toFixed(1)}%"></i>` : ""}<b style="left:${at.toFixed(1)}%"></b></span><span class="n ${m.pct <= 5 || m.pct >= 95 ? "hi" : ""}">${m.pct}</span>`;
}
page("data/positioning", "data", key => {
  if (key) return posMarket(key);
  const P = D.pos, crumb = `<a href="#data">Data</a> / Positioning`,
    lede = "Who holds futures in oil, gas, metals, Treasuries and stock indexes, from the CFTC's weekly Commitments of Traders. Positions as of each Tuesday, published the Friday after.";
  if (!P) return { title: "Positioning", html: head(crumb, "Positioning", lede) + missing("Nothing saved yet: the next check (or <code>python3 argus_crawler.py --grid-views</code>) fetches it.") };
  const table = `<table class="pos"><thead><tr><th>Market</th><th>Group</th><th class="n">Net contracts</th><th class="n">Of open interest</th><th class="n">On the week</th><th>Within its last three years</th><th class="n">Pctl</th><th>Other side</th></tr></thead><tbody>${P.markets.map(m => {
      const g = m.groups[0], o = m.groups[1];
      return `<tr><td><a href="#data/positioning/${m.key}">${esc(m.name)}</a></td><td class="note">${esc(g.name)}</td><td class="n">${ctr(g.net)}</td><td class="n">${g.share != null ? g.share.toFixed(1) + "%" : "–"}</td>
        <td class="n">${m.change != null ? ctr(m.change) : "–"}</td><td class="rc" colspan="2">${rangeBar(m)}</td><td class="note">${esc(o.name.split("/")[0])}: ${ctr(o.net)}</td></tr>`; }).join("")}</tbody></table>`;
  const charts = P.markets.map(m => `<div class="block"><h3><a href="#data/positioning/${m.key}">${esc(m.name)}</a> <span class="note">${esc(m.groups[0].name)}, net, since ${m.first.slice(0, 4)}</span></h3>
      ${tsLine([{ pts: m.nets }], { H: 170, zero: true, label: `${m.name}: ${m.groups[0].name} net contracts each week`, xl: (() => { let py = ""; return d => { const y = d.slice(0, 4); if (y === py || +y % 4) return ""; py = y; return y; }; })() })}</div>`).join("");
  const html = head(crumb, "Positioning", lede) + table +
    `<p class="src">Net = long minus short, in contracts. Percentile: the share of the last ${P.weeks} weekly reports with a net at or below this week's (the dot; the tick is zero). 5 or under and 95 or over in amber.
      Commodities use the Disaggregated report's Managed Money group, financial futures the Traders in Financial Futures report's Leveraged Funds group, each with the CFTC's own group names; <a href="https://www.cftc.gov/MarketReports/CommitmentsofTraders/ExplanatoryNotes/index.htm" target="_blank" rel="noopener">the CFTC's notes say who is in each ↗</a>.</p>
    <div class="poscharts">${charts}</div>` +
    legal(`Source: U.S. Commodity Futures Trading Commission, Commitments of Traders (futures only), via the CFTC's Public Reporting Environment; public domain. "The CFTC does not analyze the data nor make recommendations on it."`,
      "CFTC staff don't know the reasons for traders' positions, and neither does this page.");
  return { title: "Positioning", html };
});
function posMarket(key) {
  const m = (D.pos?.markets || []).find(x => x.key === key);
  if (!m) return { title: "Positioning", html: head(`<a href="#data">Data</a> / <a href="#data/positioning">Positioning</a>`, "Positioning", "") + missing("No market by that name is saved.") };
  const rows = m.groups.map(g => `<tr><td>${esc(g.name)}</td><td class="n">${g.long.toLocaleString("en-US")}</td><td class="n">${g.short.toLocaleString("en-US")}</td><td class="n">${ctr(g.net)}</td><td class="n">${g.share != null ? g.share.toFixed(1) + "%" : "–"}</td></tr>`).join("");
  const html = head(`<a href="#data">Data</a> / <a href="#data/positioning">Positioning</a>`, m.name, `CFTC ${m.kind} report, futures only, contract code ${esc(m.code)}. Week of ${fmt.day(m.newest)} ${m.newest.slice(0, 4)}.`) +
    `<div class="two"><div><div class="block"><h3>${esc(m.groups[0].name)}, net, each week since ${fmt.day(m.first)} ${m.first.slice(0, 4)} <span class="note">contracts</span></h3>
      ${tsLine([{ pts: m.nets }], { W: 640, H: 260, zero: true, label: `${m.name}: net contracts each week`, xl: (() => { let py = ""; return d => { const y = d.slice(0, 4); if (y === py || +y % 2) return ""; py = y; return y; }; })() })}</div></div>
      <div><div class="block kf-block"><h3>Week of ${fmt.day(m.newest)}</h3><div class="kf"><div><span>Open interest</span>${m.oi.toLocaleString("en-US")}</div>
        <div><span>${esc(m.groups[0].name)} net, on the week</span>${m.change != null ? ctr(m.change) : "–"}</div>
        <div><span>Lowest in ${m.n} weeks</span>${ctr(m.lo)}</div><div><span>Highest in ${m.n} weeks</span>${ctr(m.hi)}</div>
        <div><span>Percentile</span>${m.pct ?? "–"}</div></div>
        <table><thead><tr><th>Group</th><th class="n">Long</th><th class="n">Short</th><th class="n">Net</th><th class="n">Of open interest</th></tr></thead><tbody>${rows}</tbody></table></div></div></div>` +
    legal("Source: U.S. Commodity Futures Trading Commission, Commitments of Traders; public domain.", "Positions, not reasons.");
  return { title: m.name, html };
}
page("data/attention", "data", () => {
  const A = D.attn, crumb = `<a href="#data">Data</a> / Attention`, lede = "How many people read each company's English Wikipedia article each day, bots left out, against its own usual. A count of readers, not a reason.";
  if (!A) return { title: "Attention", html: head(crumb, "Attention", lede) + missing("Nothing saved yet: the next check (or <code>python3 argus_crawler.py --grid-views</code>) fetches it.") };
  const rows = Object.entries(A.cos).sort((a, b) => (b[1].now?.ratio ?? -1) - (a[1].now?.ratio ?? -1));
  const table = `<table class="attn"><thead><tr><th>Company</th><th class="n">Newest day</th><th class="n">Readers</th><th class="n">Usual</th><th class="n">Against usual</th><th>Last 90 days</th><th>Article</th></tr></thead><tbody>${rows.map(([t, v]) => {
      const nw = v.now, vals = v.s.slice(-90).map(p => p[1]);
      return `<tr><td class="tk"><a href="#company/${t}/news">${t}</a></td><td class="n">${nw ? fmt.day(nw.day) : "–"}</td><td class="n">${nw ? nw.views.toLocaleString("en-US") : "–"}</td>
        <td class="n">${nw ? Math.round(nw.normal).toLocaleString("en-US") : "–"}</td><td class="n ${nw?.ratio >= 3 ? "hi" : ""}">${nw?.ratio != null ? nw.ratio.toFixed(1) + "×" : "–"}</td>
        <td class="sp">${vals.length > 1 ? spark(vals, "l", null, 26) : ""}</td><td><a class="note" href="https://en.wikipedia.org/wiki/${v.article}" target="_blank" rel="noopener">${esc(decodeURIComponent(v.article).replace(/_/g, " "))} ↗</a></td></tr>`; }).join("")}</tbody></table>`;
  const none = Object.entries(A.none || {});
  const html = head(crumb, "Attention", lede) + (rows.length ? table : missing("No views saved yet.")) +
    (none.length ? `<p class="src">Left out: ${none.map(([t, why]) => `${t} (${esc(why)})`).join("; ")}. An article is only used when Wikidata links it to the company's SEC CIK, so none is guessed from a name.</p>` : "") +
    `<p class="src">Usual: the median of the 90 days before. 3× or more is in amber. One article per company; views of redirect pages aren't counted. Fetched one request at a time, a day behind.</p>` +
    legal("Wikimedia pageviews (CC0), articles matched through Wikidata (CC0).", "Readers can come for any reason.");
  return { title: "Attention", html };
});
// one page per source: what it gives, how often, how the last fetch went, what its terms let us show
page("data/src", "data", id => {
  const a = (D.sources || []).find(x => x.id === id);
  if (!a) return { title: "Source", html: head(crumbOf("data", "Source"), "Source", "") + missing("No source by that name on this copy.") };
  const ok = a.status === "ok" || a.status === "live";
  const html = head(`<a href="#data">Data</a> / ${esc(a.name)}`, a.name, esc(a.what) + ".") +
    `<div class="grid3"><div class="pnl"><h3>Last fetch</h3><div class="fig ${ok ? "" : "warn"}">${esc(statusWord(a.status))}</div><p>${esc(a.detail || "No detail recorded.")}</p></div>
      <div class="pnl"><h3>What's saved</h3><div class="fig">${esc(a.saved || "–")}</div><p>${a.saved ? "As of this page's build." : "Nothing is saved from this source, or the count isn't recorded."}</p></div>
      <div class="pnl"><h3>How often</h3><div class="fig">${esc(a.every || "–")}</div><p>${esc(a.terms || "")}</p></div></div>
    <div class="section-head"><h2 class="display d2">What its terms allow</h2></div><p>${esc(a.terms || "Public data.")}${a.private ? " It is shown on your private copy only and never reaches the public one." : " It appears on both copies."}</p>
    <p class="note"><a href="#coverage">See what it saved on the coverage page →</a></p>` + legal(sourceCredit(a.name) + ".");
  return { title: a.name, html };
});

// ===================== Tools: the Lab =====================
const statCos = () => ST ? D.cos.filter(c => ST.co[c.t]?.ret?.filter(x => x != null).length > 120) : [];
const labGate = () => !PRIVATE ? privateOnly("The Lab works on licensed prices (internal use only), so it runs on the private copy only.")
  : !ST ? missing("No SPY prices saved yet: the Lab measures everything against SPY. The next check fetches them.") : null;
function pickBar(sel, multi, key) {
  return `<div class="chips lab-pick" data-key="${key}">${statCos().map(c => `<button aria-pressed="${sel.includes(c.t)}" data-t="${c.t}">${c.t}</button>`).join("")}</div>`;
}
let riskSel = null;
page("lab/risk", "tools", () => {
  const gate = labGate(); if (gate) return { title: "Risk and correlation", html: head(crumbOf("tools", "Risk and correlation"), "Risk and correlation", "") + gate };
  const cos = statCos();
  if (!riskSel) { const big = D.sectors.find(s => cos.filter(c => c.sector === s).length >= 4) || D.sectors[0]; riskSel = cos.filter(c => c.sector === big).slice(0, 8).map(c => c.t); }
  const draw = () => {
    const sel = riskSel.filter(t => ST.co[t]);
    if (sel.length < 2) { $("#riskOut").innerHTML = missing("Pick at least two companies."); return; }
    const R = Object.fromEntries(sel.map(t => [t, ST.co[t].ret]));
    const pair = (a, b) => { const x = [], y = []; R[a].forEach((v, i) => { if (v != null && R[b][i] != null) { x.push(v); y.push(R[b][i]); } }); return x.length >= 120 ? { c: corr(x, y), n: x.length } : { c: null, n: x.length }; };
    const M = sel.map(a => sel.map(b => a === b ? { c: 1 } : pair(a, b)));
    const flat = []; sel.forEach((a, i) => sel.forEach((b, j) => { if (j > i && M[i][j].c != null) flat.push([a, b, M[i][j].c, M[i][j].n]); }));
    flat.sort((p, q) => q[2] - p[2]);
    // an equal-weight basket of the picked companies: its volatility against the average of theirs
    const days = ST.days.length - 1, basket = [];
    for (let i = 0; i < days; i++) { const xs = sel.map(t => R[t][i]).filter(v => v != null); if (xs.length === sel.length) basket.push(mean(xs)); }
    const vols = sel.map(t => { const xs = R[t].filter(v => v != null); return sd(xs) * Math.sqrt(252); });
    const bVol = basket.length > 20 ? sd(basket) * Math.sqrt(252) : null, avgVol = mean(vols);
    $("#riskOut").innerHTML = `<div class="two"><div><div class="matrix" style="grid-template-columns:56px repeat(${sel.length}, 1fr)"><span></span>${sel.map(t => `<span class="h">${t}</span>`).join("")}${sel.map((a, i) => `<span class="h">${a}</span>${sel.map((b, j) =>
        `<span style="${M[i][j].c == null ? "" : `background:color-mix(in srgb, var(--silver) ${Math.round(Math.max(0, M[i][j].c) * 60)}%, var(--bg));color:${M[i][j].c > .55 ? "var(--bg)" : "var(--text)"}`}" title="${a} and ${b}: ${M[i][j].c == null ? "fewer than 120 shared days" : M[i][j].c.toFixed(2)}">${M[i][j].c == null ? "–" : M[i][j].c.toFixed(2)}</span>`).join("")}`).join("")}</div>
        <p class="src">Correlation of daily total returns over the last year (one gray scale: lighter = moved more alike). Blank under 120 shared days. Correlation is not cause.</p></div>
      <div><div class="kf"><div><span>Basket volatility (equal weights)</span>${size(bVol)}</div><div><span>Average volatility on their own</span>${size(avgVol)}</div>
        <div><span>Spread across them lowers it by</span>${bVol == null ? "–" : size(1 - bVol / avgVol)}</div><div><span>Days in common</span>${basket.length}</div></div>
        <h4>Most alike</h4><ul class="rows">${flat.slice(0, 3).map(p => `<li><span class="t">${p[0]} and ${p[1]}</span><span class="n">${p[2].toFixed(2)}</span></li>`).join("")}</ul>
        <h4>Least alike</h4><ul class="rows">${flat.slice(-3).reverse().map(p => `<li><span class="t">${p[0]} and ${p[1]}</span><span class="n">${p[2].toFixed(2)}</span></li>`).join("")}</ul></div></div>
      <p class="legal">Describes the past year. Not investment advice.</p>`;
  };
  return { title: "Risk and correlation", html: head(crumbOf("tools", "Risk and correlation"), "Risk and correlation", "Pick companies: which moved together over the last year, and how much spreading across them evened out the swings.") +
    pickBar(riskSel, true, "risk") + `<div id="riskOut"></div>`, after: () => {
      draw();
      $(".lab-pick").addEventListener("click", e => { const b = e.target.closest("button[data-t]"); if (!b) return; const t = b.dataset.t;
        riskSel = riskSel.includes(t) ? riskSel.filter(x => x !== t) : [...riskSel, t].slice(-12); b.setAttribute("aria-pressed", riskSel.includes(t)); draw(); });
    } };
});
let ddSel = null;
page("lab/drawdown", "tools", t => {
  const gate = labGate(); if (gate) return { title: "Drawdown and volatility", html: head(crumbOf("tools", "Drawdown and volatility"), "Drawdown and volatility", "") + gate };
  ddSel = (t || ddSel || statCos()[0]?.t || "").toUpperCase(); const s = ST.co[ddSel];
  const vol20 = s.ret.map((_, i) => { const xs = s.ret.slice(Math.max(0, i - 19), i + 1).filter(v => v != null); return xs.length >= 10 ? sd(xs) * Math.sqrt(252) * 100 : 0; });
  return { title: "Drawdown and volatility", html: head(crumbOf("tools", "Drawdown and volatility"), "Drawdown and volatility", "How far a company fell from its high, and how much it swung, over the last year.") +
    `<div class="field"><label for="ddPick">Company</label><select id="ddPick">${statCos().map(c => `<option ${c.t === ddSel ? "selected" : ""}>${c.t}</option>`).join("")}</select></div>
    <div class="kf"><div><span>Deepest fall, 1 year</span>${s.drawdown_1y ? pct(s.drawdown_1y.dd) + ` (${s.drawdown_1y.peak} to ${s.drawdown_1y.trough})` : "–"}</div><div><span>Deepest fall, all saved days</span>${s.drawdown_all ? pct(s.drawdown_all.dd) + ` (${s.drawdown_all.peak} to ${s.drawdown_all.trough})` : "–"}</div>
      <div><span>Volatility, 30 days</span>${size(s.vol_30)}</div><div><span>Volatility, 90 days</span>${size(s.vol_90)}</div></div>
    <div class="block"><h3>Below its high</h3><div class="chart-host" id="ddUw"></div></div>
    <div class="block"><h3>20-day volatility, yearly terms</h3><div class="chart-host" id="ddVol"></div></div>
    <p class="src">quant.py's total returns from ${PX} closes. <a href="#method">How these are worked out</a>.</p>`,
    after: () => { $("#ddPick").onchange = e => location.hash = "#lab/drawdown/" + e.target.value;
      lineChart($("#ddUw"), { dates: ST.days, series: [{ name: "Below high, %", values: underwater(s.px).map(v => v * 100), cls: "down" }], height: 170 });
      lineChart($("#ddVol"), { dates: ST.days.slice(1), series: [{ name: "Volatility, %", values: vol20, cls: "price" }], height: 170 }); } };
});
page("lab/size", "tools", () => {
  const html = head(crumbOf("tools", "Position size"), "Position size", "How the simulated strategy sizes a position: the written rules in paper/strategy.py, worked through for any numbers you type.") +
    `<div class="grid3"><div class="field"><label for="szEq">Simulated equity ($)</label><input id="szEq" type="number" value="100000" min="0"></div>
      <div class="field"><label for="szPx">Open price ($)</label><input id="szPx" type="number" value="50" min="0" step="0.01"></div>
      <div class="field"><label for="szSec">Already in that sector (%)</label><input id="szSec" type="number" value="0" min="0" max="100"></div></div><div id="szOut"></div>
    <p class="src">Rules: each position 5% of equity, never more than 10% in one company or 25% in one sector, whole shares only, 0.05% slippage plus a 0.05% half-spread each way, no commission. <span class="sim">Simulated</span> No brokerage, no real orders.</p>`;
  return { title: "Position size", html, after: () => {
    const calc = () => { const eq = +$("#szEq").value, px = +$("#szPx").value, sec = +$("#szSec").value / 100;
      const fill = px * 1.001, spend = Math.min(eq * .05, eq * .1), shares = fill > 0 ? Math.floor(spend / fill) : 0, blocked = sec + .05 > .25;
      $("#szOut").innerHTML = `<div class="kf"><div><span>Fill price after costs</span>$${fill.toFixed(2)}</div><div><span>Shares</span>${blocked ? "0 (sector cap)" : shares.toLocaleString()}</div>
        <div><span>Cost of the position</span>$${blocked ? 0 : (shares * fill).toLocaleString(undefined, { maximumFractionDigits: 0 })}</div><div><span>Costs paid going in</span>$${blocked ? 0 : (shares * px * .001).toFixed(2)}</div></div>`; };
    $$("#szEq, #szPx, #szSec").forEach(i => i.oninput = calc); calc(); } };
});
let cmpSel = null;
page("lab/compare", "tools", (a, b) => {
  const gate = labGate(); if (gate) return { title: "Compare from 100", html: head(crumbOf("tools", "Compare from 100"), "Compare from 100", "") + gate };
  const cos = statCos(); cmpSel = [(a || cmpSel?.[0] || topCos[0]?.t || cos[0].t).toUpperCase(), (b || cmpSel?.[1] || topCos[1]?.t || cos[1].t).toUpperCase()];
  const opt = sel => cos.map(c => `<option ${c.t === sel ? "selected" : ""}>${c.t}</option>`).join("");
  return { title: "Compare from 100", html: head(crumbOf("tools", "Compare from 100"), "Compare from 100", "Two companies and SPY, each starting at 100 a year ago.") +
    `<div class="grid3"><div class="field"><label for="cA">First</label><select id="cA">${opt(cmpSel[0])}</select></div><div class="field"><label for="cB">Second</label><select id="cB">${opt(cmpSel[1])}</select></div></div>
     <div class="chart-host" id="cmpChart"></div>
     <table><thead><tr><th></th>${cmpSel.map(t => `<th class="n">${t}</th>`).join("")}<th class="n">SPY</th></tr></thead><tbody>${[["Total return, 1 year", "return_1y"], ["Volatility, 90 days", "vol_90"], ["Beta", "beta"], ["Sharpe (0% rate)", "sharpe"]].map(([l, k]) =>
       `<tr><td>${l}</td>${cmpSel.map(t => { const v = ST.co[t]?.[k]; return `<td class="n">${v == null ? "–" : k === "beta" || k === "sharpe" ? v.toFixed(2) : k === "vol_90" ? size(v) : pct(v)}</td>`; }).join("")}<td class="n">${k === "return_1y" ? pct(ST.co[cmpSel[0]]?.spy_1y) : k === "beta" ? "1.00" : "–"}</td></tr>`).join("")}</tbody></table>
     <p class="src">${PX} closes (private copy only). Not investment advice.</p>`,
    after: () => { const go = () => location.hash = `#lab/compare/${$("#cA").value}/${$("#cB").value}`; $("#cA").onchange = go; $("#cB").onchange = go;
      lineChart($("#cmpChart"), { dates: ST.days, series: [{ name: cmpSel[0], values: rebase(ST.co[cmpSel[0]].px), cls: "price" }, { name: cmpSel[1], values: rebase(ST.co[cmpSel[1]].px), cls: "alt" }, { name: "SPY", values: rebase(ST.spy), cls: "spy", dash: "4 3" }], labelEnds: true, height: 280 }); } };
});

// ===================== Tools: calculators =====================
// Each one works on numbers you type (some start from a company's own saved numbers). The sums are in calc.js,
// the same as quant.py's (tests/test_calc.py checks they agree). None of them is a forecast or advice.
const CALCS = [
  ["options", "Options pricer", "Black-Scholes price and Greeks for numbers you type", false],
  ["dcf", "Discounted cash flow", "A company's own cash flow, your assumptions", false],
  ["growth", "Compound growth", "What steady growth adds up to", false],
  ["real", "Real return", "A return after prices rose", false],
  ["var", "Value at risk", "The one-day loss only the worst days beat", true],
  ["pair", "Two companies together", "How mixing two changes the swings", true],
  ["bond", "Bond price and duration", "What a bond is worth at a yield, and how much that moves", false],
  ["ytm", "Yield to maturity", "The yield a bond's price works out to", false],
  ["payoff", "Options payoff", "Profit at expiry for up to four legs", false],
  ["frontier", "Two-company frontier", "Every mix of two companies: swings against return", true],
];
const fieldN = (id, label, v, extra = "") => `<div class="field"><label for="${id}">${label}</label><input id="${id}" type="number" value="${v}" step="any" ${extra}></div>`;
const val = id => parseFloat($("#" + id)?.value);
const kfs = pairs => `<div class="kf">${pairs.map(([l, v]) => `<div><span>${l}</span>${v}</div>`).join("")}</div>`;
const money = (v, d = 2) => v == null || !isFinite(v) ? "–" : (v < 0 ? "−" : "") + fmt.usd(Math.abs(v), d);
const bigMoney = v => v == null || !isFinite(v) ? "–" : compactUsd(v);
const formula = text => `<details class="formula"><summary>How it's worked out</summary><p>${text}</p></details>`;
const wire = (ids, calc) => { ids.forEach(i => { const el = $("#" + i); if (el) el.oninput = el.onchange = calc; }); calc(); };
page("lab", "tools", () => ({ title: "Calculators", html: head(crumbOf("tools", "Calculators"), "Calculators", "Small calculators for checking an idea with your own numbers. Each one shows how it works it out. None of them is a forecast or advice.") +
  `<ul class="rows">${CALCS.filter(([, , , priv]) => PRIVATE || !priv).map(([k, n, d, priv]) => `<li class="click" data-go="#lab/${k}"><span class="t">${n}${priv ? ` <span class="private">Private</span>` : ""}</span><span class="note">${esc(d)}</span></li>`).join("")}</ul>` }));

page("lab/options", "tools", () => {
  const cos = ST ? statCos() : [];
  const html = head(crumbOf("tools", "Options pricer"), "Options pricer", "The Black-Scholes model's price for a European call and put, and how that price moves when each input moves (the Greeks). Your numbers; the model's assumptions (steady volatility, no early exercise) rarely hold exactly.") +
    (cos.length ? `<div class="grid3"><div class="field"><label for="opCo">Start from a company (optional)</label><select id="opCo"><option value="">Type your own</option>${cos.map(c => `<option>${c.t}</option>`).join("")}</select></div></div>` : "") +
    `<div class="grid3">${fieldN("opS", "Share price ($)", 100)}${fieldN("opK", "Strike price ($)", 105)}${fieldN("opD", "Days to expiry", 30, 'min="1"')}
      ${fieldN("opR", "Risk-free rate (% a year)", 4.5)}${fieldN("opV", "Volatility (% a year)", 25, 'min="0.1"')}${fieldN("opQ", "Dividend yield (% a year)", 0)}</div>
    <div id="opOut"></div>` + formula("d1 = [ln(S/K) + (r − q + σ²/2)·T] / (σ√T), d2 = d1 − σ√T. Call = S·e^(−qT)·N(d1) − K·e^(−rT)·N(d2); put = K·e^(−rT)·N(−d2) − S·e^(−qT)·N(−d1). N is the normal curve's area to the left. T is days ÷ 365. Delta: the price change for $1 in the share; gamma: how fast delta changes; vega: per 1 point of volatility; theta: per calendar day; rho: per 1 point of the rate.")
    + legal("Your inputs." + (cos.length ? ` "Start from a company" fills in its last ${PX} close and its 90-day volatility (private copy).` : ""));
  return { title: "Options pricer", html, after: () => {
    $("#opCo")?.addEventListener("change", e => { const s = ST.co[e.target.value]; if (!s) return; const px = s.px.filter(v => v != null);
      $("#opS").value = px[px.length - 1].toFixed(2); if (s.vol_90 != null) $("#opV").value = (s.vol_90 * 100).toFixed(1); calc(); });
    const calc = () => { const b = Calc.blackScholes(val("opS"), val("opK"), val("opD") / 365, val("opR") / 100, val("opV") / 100, val("opQ") / 100);
      if (!b) { $("#opOut").innerHTML = missing("Price, strike, days and volatility must all be above zero."); return; }
      const f = (v, d = 4) => v.toFixed(d);
      $("#opOut").innerHTML = kfs([["Call price", money(b.call)], ["Put price", money(b.put)], ["d1 / d2", `${f(b.d1, 3)} / ${f(b.d2, 3)}`]]) +
        `<table><thead><tr><th>Greek</th><th class="n">Call</th><th class="n">Put</th><th>Means</th></tr></thead><tbody>
        <tr><td>Delta</td><td class="n">${f(b.delta_call)}</td><td class="n">${f(b.delta_put)}</td><td class="note">Price change for a $1 move in the share</td></tr>
        <tr><td>Gamma</td><td class="n">${f(b.gamma)}</td><td class="n">${f(b.gamma)}</td><td class="note">How much delta changes for that $1</td></tr>
        <tr><td>Vega</td><td class="n">${f(b.vega)}</td><td class="n">${f(b.vega)}</td><td class="note">Per 1 point more volatility</td></tr>
        <tr><td>Theta</td><td class="n">${f(b.theta_call)}</td><td class="n">${f(b.theta_put)}</td><td class="note">Per calendar day that passes</td></tr>
        <tr><td>Rho</td><td class="n">${f(b.rho_call)}</td><td class="n">${f(b.rho_put)}</td><td class="note">Per 1 point higher rate</td></tr></tbody></table>`; };
    wire(["opS", "opK", "opD", "opR", "opV", "opQ"], calc); } };
});

// a company's trailing free cash flow: the last four saved quarters of operating cash flow minus capital spending,
// only when both have the same four quarters in a row (each about three months after the one before)
const ttmFcf = t => { const s = D.q?.[t]?.s, o = s?.["Operating cash flow"], c = s?.["Capital spending"];
  if (!o || !c || o.length < 4 || c.length < 4) return null; const lo = o.slice(-4), lc = c.slice(-4);
  if (lo.map(x => x[0]).join() !== lc.map(x => x[0]).join()) return null;
  for (let k = 1; k < 4; k++) { const g = (new Date(lo[k][0]) - new Date(lo[k - 1][0])) / 864e5; if (g < 80 || g > 100) return null; }
  return { v: lo.reduce((a, x) => a + x[1], 0) - lc.reduce((a, x) => a + x[1], 0), from: lo[0][0], through: lo[3][0] }; };
const lastQ = (t, k) => { const p = D.q?.[t]?.s?.[k]; return p?.length ? { v: p[p.length - 1][1], d: p[p.length - 1][0] } : null; };
let dcfCo = null;
page("lab/dcf", "tools", t => {
  const ok = D.cos.filter(c => ttmFcf(c.t) && lastQ(c.t, "Diluted shares"));
  if (!ok.length) return { title: "Discounted cash flow", html: head(crumbOf("tools", "Discounted cash flow"), "Discounted cash flow", "") + missing("No company has four quarters of operating cash flow and capital spending saved yet.") };
  dcfCo = (t || dcfCo || ok[0].t).toUpperCase(); if (!ok.some(c => c.t === dcfCo)) dcfCo = ok[0].t;
  const f = ttmFcf(dcfCo), cash = lastQ(dcfCo, "Cash"), debt = lastQ(dcfCo, "Long-term debt"), sh = lastQ(dcfCo, "Diluted shares");
  const html = head(crumbOf("tools", "Discounted cash flow"), "Discounted cash flow", "What a stream of cash is worth today, under assumptions you choose. It starts from the company's own reported cash flow; every number after that is yours. <b>Your assumptions, not a forecast</b>, and not compared with the share price.") +
    `<div class="grid3"><div class="field"><label for="dcCo">Company</label><select id="dcCo">${ok.map(c => `<option ${c.t === dcfCo ? "selected" : ""}>${c.t}</option>`).join("")}</select></div></div>
    <p class="note">${esc(coBy[dcfCo]?.name || dcfCo)}: free cash flow ${bigMoney(f.v)} over the four quarters ${fmt.day(f.from)} to ${fmt.day(f.through)} (operating cash flow minus capital spending, from its filings).
      ${D.q[dcfCo].link ? `<a href="${esc(D.q[dcfCo].link)}" target="_blank" rel="noopener">SEC data ↗</a>` : ""}</p>
    <div class="grid3">${fieldN("dcF", "Free cash flow, a year ($M)", (f.v / 1e6).toFixed(0))}${fieldN("dcG", "Growth, first years (% a year)", 5)}${fieldN("dcN", "Years of that growth", 5, 'min="1" max="30"')}
      ${fieldN("dcT", "Growth after that, for ever (% a year)", 2.5)}${fieldN("dcR", "Discount rate (% a year)", 9)}
      ${fieldN("dcC", `Cash ($M, ${cash ? fmt.day(cash.d) : "not saved"})`, cash ? (cash.v / 1e6).toFixed(0) : 0)}
      ${fieldN("dcD", `Long-term debt ($M, ${debt ? fmt.day(debt.d) : "not saved"})`, debt ? (debt.v / 1e6).toFixed(0) : 0)}
      ${fieldN("dcS", `Diluted shares (millions, ${fmt.day(sh.d)})`, (sh.v / 1e6).toFixed(1))}</div><div id="dcOut"></div>` +
    formula("Each year's cash = last year's × (1 + growth). Its value today = that cash ÷ (1 + discount rate)^year. After the last year, the cash keeps growing at the 'for ever' rate: its value then is next year's cash ÷ (discount − for-ever growth), brought back to today the same way. Add cash, take away debt, divide by shares. Small changes in the discount or for-ever rate move the answer a lot: try them.") +
    legal("Starting numbers: the company's SEC filings (XBRL), as saved. Every other number is an assumption you type.");
  return { title: "Discounted cash flow", html, after: () => {
    $("#dcCo").onchange = e => location.hash = "#lab/dcf/" + e.target.value;
    const calc = () => { const r = Calc.dcf(val("dcF") * 1e6, val("dcG") / 100, val("dcN"), val("dcT") / 100, val("dcR") / 100, val("dcC") * 1e6, val("dcD") * 1e6, val("dcS") * 1e6);
      if (!r) { $("#dcOut").innerHTML = missing("The discount rate has to be above the for-ever growth rate (otherwise the sum never ends), and there must be at least one year."); return; }
      const share = r.terminal_pv / (r.explicit + r.terminal_pv);
      $("#dcOut").innerHTML = kfs([["Value of the cash, years 1–" + r.rows.length, bigMoney(r.explicit)], ["Value of everything after", bigMoney(r.terminal_pv)],
        ["Plus cash, minus debt", bigMoney(r.equity)], ["Per share, on your assumptions", money(r.per_share)]]) +
        `<p class="note">${Math.round(share * 100)}% of the total comes from the years after year ${r.rows.length}: the for-ever part.</p>
        <table><thead><tr><th>Year</th><th class="n">Cash that year</th><th class="n">Worth today</th></tr></thead><tbody>${r.rows.map(x => `<tr><td>${x.year}</td><td class="n">${bigMoney(x.fcf)}</td><td class="n">${bigMoney(x.pv)}</td></tr>`).join("")}</tbody></table>`; };
    wire(["dcF", "dcG", "dcN", "dcT", "dcR", "dcC", "dcD", "dcS"], calc); } };
});

page("lab/growth", "tools", () => ({ title: "Compound growth", html: head(crumbOf("tools", "Compound growth"), "Compound growth", "What a sum grows to at a steady rate, with an amount added each year. Real returns are never steady; this shows the arithmetic only.") +
  `<div class="grid3">${fieldN("cgS", "Starting amount ($)", 10000)}${fieldN("cgR", "Growth (% a year)", 7)}${fieldN("cgN", "Years", 20, 'min="1" max="80"')}${fieldN("cgA", "Added at each year's end ($)", 1200)}</div><div id="cgOut"></div>` +
  formula("Each year: value = last year's value × (1 + rate) + the amount added. A rate of 7% doubles a sum in about 10 years (the 'rule of 72': 72 ÷ 7)."),
  after: () => wire(["cgS", "cgR", "cgN", "cgA"], () => { const r = Calc.compound(val("cgS"), val("cgR") / 100, Math.min(80, val("cgN")), val("cgA"));
    $("#cgOut").innerHTML = kfs([["After " + (r.path.length - 1) + " years", money(r.end, 0)], ["Put in", money(r.put_in, 0)], ["Grown on top", money(r.end - r.put_in, 0)]]) +
      `<div class="block"><h3>Value at each year's end</h3>${spark(r.path, "l", null, 120)}</div>`; }) }));

page("lab/real", "tools", () => {
  const html = head(crumbOf("tools", "Real return"), "Real return", "A return after prices rose: what the money buys, not just how many dollars there are.") +
    `<div class="grid3">${fieldN("rrN", "Return (% over the period)", 7)}${fieldN("rrI", "Inflation over the same period (%)", 3)}</div><p class="note" id="rrCpi">${PRIVATE ? "Asking FRED for the latest consumer price index…" : "Type the inflation rate (the public copy doesn't ask FRED)."}</p><div id="rrOut"></div>` +
    formula("Real return = (1 + return) ÷ (1 + inflation) − 1. Taking inflation away from the return is close for small numbers but not exact: 7% with 3% inflation is 3.88%, not 4%.");
  return { title: "Real return", html, after: () => {
    const calc = () => { const n = val("rrN") / 100, i = val("rrI") / 100, r = Calc.realReturn(n, i);
      $("#rrOut").innerHTML = kfs([["Real return", pct(r, 2)], ["Simple subtraction (close, not exact)", pct(n - i, 2)], ["$1,000 becomes, in today's prices", money(1000 * (1 + r), 0)]]); };
    wire(["rrN", "rrI"], calc);
    if (PRIVATE) live("/api/economy").then(d => { const c = d.series?.CPIAUCSL?.summary;
      if (d.status === "ok" && c?.year_ago) { const yoy = c.value / c.year_ago - 1; $("#rrI").value = (yoy * 100).toFixed(2); calc();
        $("#rrCpi").textContent = `Filled in: consumer prices (CPI) rose ${pct(yoy, 2)} in the year to ${fmt.day(c.date)} (FRED, fetched now, not saved). Type over it to try another rate. ${FRED_NOTICE}`; }
      else $("#rrCpi").textContent = `No CPI: ${d.status === "ok" ? "FRED has no value for a year earlier" : liveWhy(d)}. Type the inflation rate yourself.`; });
  } };
});

let varCo = null;
page("lab/var", "tools", t => {
  const gate = labGate(); if (gate) return { title: "Value at risk", html: head(crumbOf("tools", "Value at risk"), "Value at risk", "") + gate };
  const cos = statCos(); varCo = (t || varCo || topCos[0]?.t || cos[0].t).toUpperCase(); if (!ST.co[varCo]) varCo = cos[0].t;
  const html = head(crumbOf("tools", "Value at risk"), "Value at risk", "Of the last year's trading days, how much would one day's fall have cost: the loss that only the worst 5% (or 1%) of days were worse than. History only; a future day can be worse than any of them.") +
    `<div class="grid3"><div class="field"><label for="vaCo">Company</label><select id="vaCo">${cos.map(c => `<option ${c.t === varCo ? "selected" : ""}>${c.t}</option>`).join("")}</select></div>
      <div class="field"><label for="vaL">Level</label><select id="vaL"><option value="0.95">95%</option><option value="0.99">99%</option></select></div>${fieldN("vaV", "Amount held ($)", 10000)}</div><div id="vaOut"></div>` +
    formula("Sort the daily returns from worst to best. At 95%, the value at risk is the loss on the day 5% of the way up that list. Expected shortfall is the average of the days worse than it.") + legal(`${PX} closes, the last year (private copy only).`);
  return { title: "Value at risk", html, after: () => {
    $("#vaCo").onchange = e => location.hash = "#lab/var/" + e.target.value;
    wire(["vaL", "vaV"], () => { const r = Calc.historicalVar(ST.co[varCo].ret, +$("#vaL").value, val("vaV"));
      $("#vaOut").innerHTML = !r ? missing("Fewer than 100 days of returns saved for this company.")
        : kfs([[`One-day loss, ${Math.round(+$("#vaL").value * 100)}% level`, money(r.var, 0)], ["Average of the worse days", money(r.shortfall, 0)], ["The worst day", money(r.worst, 0)], ["Days measured", r.days]]); }); } };
});

let pairSel = null;
const annVol = r => { const x = r.filter(v => v != null), m = x.reduce((a, b) => a + b, 0) / x.length; return Math.sqrt(x.reduce((a, b) => a + (b - m) ** 2, 0) / (x.length - 1) * 252); };
page("lab/pair", "tools", (a, b) => {
  const gate = labGate(); if (gate) return { title: "Two companies together", html: head(crumbOf("tools", "Two companies together"), "Two companies together", "") + gate };
  const cos = statCos(); pairSel = [(a || pairSel?.[0] || cos[0].t).toUpperCase(), (b || pairSel?.[1] || cos[1].t).toUpperCase()];
  const [A, B] = pairSel, x = [], y = []; ST.co[A].ret.forEach((v, i) => { const w = ST.co[B].ret[i]; if (v != null && w != null) { x.push(v); y.push(w); } });
  const rho = x.length >= 120 ? corr(x, y) : null, va = annVol(ST.co[A].ret), vb = annVol(ST.co[B].ret);
  const opt = sel => cos.map(c => `<option ${c.t === sel ? "selected" : ""}>${c.t}</option>`).join("");
  const html = head(crumbOf("tools", "Two companies together"), "Two companies together", "How much a mix of two companies swung, against each one alone, using the last year of their daily moves. The less they move together, the more the mix calms the swings.") +
    `<div class="grid3"><div class="field"><label for="paA">First</label><select id="paA">${opt(A)}</select></div><div class="field"><label for="paB">Second</label><select id="paB">${opt(B)}</select></div>
      <div class="field"><label for="paW">Share in ${A}: <b id="paWv">50%</b></label><input id="paW" type="range" min="0" max="100" value="50"></div></div><div id="paOut"></div>` +
    formula("Mix volatility = √(wA²·σA² + wB²·σB² + 2·wA·wB·ρ·σA·σB), with σ each one's yearly volatility (daily swings × √252) and ρ their correlation. If ρ is below 1, the mix swings less than the weighted average of the two.") + legal(`${PX} closes, the last year (private copy only). Past swings, not a forecast.`);
  return { title: "Two companies together", html, after: () => {
    const go = () => location.hash = `#lab/pair/${$("#paA").value}/${$("#paB").value}`; $("#paA").onchange = go; $("#paB").onchange = go;
    wire(["paW"], () => { const w = val("paW") / 100; $("#paWv").textContent = Math.round(w * 100) + "%";
      if (rho == null) { $("#paOut").innerHTML = missing("Fewer than 120 shared trading days for these two."); return; }
      const r = Calc.twoAsset(w, va, vb, rho), curve = [...Array(21).keys()].map(k => Calc.twoAsset(k / 20, va, vb, rho).vol);
      $("#paOut").innerHTML = kfs([["Correlation", rho.toFixed(2)], [`${A} alone`, size(va)], [`${B} alone`, size(vb)], ["The mix", size(r.vol)], ["Weighted average of the two", size(r.average_vol)]]) +
        `<div class="block"><h3>The mix's volatility, from all ${B} (left) to all ${A} (right)</h3>${spark(curve, "l", null, 110)}</div>`; }); } };
});

// an x–y line for the calculators: numeric x (not dates), optional zero line and marked points [x, label]
function xyLine(pts, { W = 640, H = 240, xf = v => v.toFixed(0), yf = v => v.toFixed(0), zero = false, marks = [], dots = false, label = "" } = {}) {
  const m = { t: 12, b: 26, l: 52, r: 10 }, xs = pts.map(p => p[0]), ys = pts.map(p => p[1]).concat(zero ? [0] : []);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), lo = Math.min(...ys), hi = Math.max(...ys), pad = (hi - lo) * .08 || 1;
  const x = v => m.l + (W - m.l - m.r) * (v - x0) / ((x1 - x0) || 1), y = v => m.t + (H - m.t - m.b) * (hi + pad - v) / (hi - lo + 2 * pad);
  const gl = [lo, (lo + hi) / 2, hi].map(v => `<line class="g" x1="${m.l}" x2="${W - m.r}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/><text class="ax" x="${m.l - 6}" y="${(y(v) + 3).toFixed(1)}" text-anchor="end">${yf(v)}</text>`).join("");
  const xl = [0, .25, .5, .75, 1].map(f => { const v = x0 + (x1 - x0) * f; return `<text class="ax" x="${x(v).toFixed(1)}" y="${H - 8}" text-anchor="middle">${xf(v)}</text>`; }).join("");
  const z = zero && lo < 0 && hi > 0 ? `<line class="z" x1="${m.l}" x2="${W - m.r}" y1="${y(0).toFixed(1)}" y2="${y(0).toFixed(1)}"/>` : "";
  const path = `<path class="l" d="${pts.map((p, i) => (i ? "L" : "M") + x(p[0]).toFixed(1) + " " + y(p[1]).toFixed(1)).join("")}"/>`;
  const dot = dots ? pts.map(p => `<circle class="pt" cx="${x(p[0]).toFixed(1)}" cy="${y(p[1]).toFixed(1)}" r="1.8"/>`).join("") : "";
  const mk = marks.map(([mx, my, t]) => `<circle class="mk" cx="${x(mx).toFixed(1)}" cy="${y(my).toFixed(1)}" r="4"><title>${esc(t)}</title></circle><text class="ax mkl" x="${(x(mx) + 7).toFixed(1)}" y="${(y(my) - 7).toFixed(1)}">${esc(t)}</text>`).join("");
  return `<svg class="tsl" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}">${gl}${z}${xl}${path}${dot}${mk}</svg>`;
}

// today's Treasury par yield for a length in years, read off the saved curve between its two nearest maturities
// (a straight line between them: an interpolation, and labelled so)
function treasuryYield(years) {
  const c = D.rates?.curves?.now; if (!c?.length) return null;
  const pts = c.map(p => [p[1], p[2]]).sort((a, b) => a[0] - b[0]);
  if (years <= pts[0][0]) return { y: pts[0][1], exact: years === pts[0][0] };
  if (years >= pts[pts.length - 1][0]) return { y: pts[pts.length - 1][1], exact: years === pts[pts.length - 1][0] };
  const k = pts.findIndex(p => p[0] >= years), [a, b] = [pts[k - 1], pts[k]];
  return { y: a[1] + (b[1] - a[1]) * (years - a[0]) / (b[0] - a[0]), exact: b[0] === years };
}
const freqSel = (id, v = 2) => `<div class="field"><label for="${id}">Payments a year</label><select id="${id}"><option value="1" ${v === 1 ? "selected" : ""}>1 (yearly)</option><option value="2" ${v === 2 ? "selected" : ""}>2 (every six months)</option><option value="4">4 (quarterly)</option><option value="12">12 (monthly)</option></select></div>`;
page("lab/bond", "tools", () => {
  const html = head(crumbOf("tools", "Bond price and duration"), "Bond price and duration", "What a plain bond is worth at a given yield, and how much that price moves when yields move. Your numbers; no default, no early repayment.") +
    `<div class="grid3">${fieldN("bdF", "Face value ($)", 1000)}${fieldN("bdC", "Coupon (% a year)", 4)}${fieldN("bdY", "Yield (% a year)", 4.5)}
      ${fieldN("bdN", "Years to maturity", 10, 'min="0.1" max="100"')}${freqSel("bdQ")}<div class="field"><label>&nbsp;</label><button class="btn" id="bdT" type="button"${D.rates ? "" : " disabled"}>Use today's Treasury yield</button></div></div>
    <p class="note" id="bdTn"></p><div id="bdOut"></div>` +
    formula("Each payment = face × coupon ÷ payments a year; the last one adds the face. Each is worth payment ÷ (1 + yield ÷ payments a year)^period today; the price is their sum. Macaulay duration: the payments' average date in years, weighted by what each is worth today. Modified duration = Macaulay ÷ (1 + yield ÷ payments a year): the % the price falls for 1 point more yield, roughly. Convexity adds the bend: change ≈ −modified × Δy + ½ × convexity × Δy².") +
    legal("Your inputs." + (D.rates ? ` "Use today's Treasury yield" reads the saved U.S. Treasury par yield curve of ${fmt.day(D.rates.newest)}.` : ""));
  return { title: "Bond price and duration", html, after: () => {
    $("#bdT")?.addEventListener("click", () => { const t = treasuryYield(val("bdN")); if (!t) return; $("#bdY").value = t.y.toFixed(3);
      $("#bdTn").textContent = `Treasury par yield for ${val("bdN")} years on ${fmt.day(D.rates.newest)}: ${t.y.toFixed(2)}%${t.exact ? "" : " (read between the two nearest maturities on the curve)"}.`; calc(); });
    const calc = () => { const F = val("bdF"), C = val("bdC") / 100, Y = val("bdY") / 100, N = val("bdN"), Q = +$("#bdQ").value, b = Calc.bond(F, C, Y, N, Q);
      if (!b) { $("#bdOut").innerHTML = missing("Face value and years must be above zero, with at least one payment."); return; }
      const curve = []; for (let k = 0; k <= 40; k++) { const yy = Math.max(0, Y - .03) + k * .0015, p = Calc.bond(F, C, yy, N, Q); if (p) curve.push([yy * 100, p.price]); }
      $("#bdOut").innerHTML = kfs([["Price", money(b.price)], ["Of face value", (b.price / F * 100).toFixed(2) + "%"], ["Macaulay duration", b.macaulay.toFixed(2) + " years"],
          ["Modified duration", b.modified.toFixed(2)], ["Convexity", b.convexity.toFixed(1)], ["If the yield rises 1 point", money(b.up_1pt) + ` (${pct(b.up_1pt / b.price, 1)})`]]) +
        `<div class="two"><div class="block"><h3>Price at each yield <span class="note">the dot: your yield</span></h3>${xyLine(curve, { xf: v => v.toFixed(1) + "%", yf: v => "$" + Math.round(v).toLocaleString("en-US"), marks: [[Y * 100, b.price, money(b.price, 0)]], label: "Bond price against yield" })}</div>
          <div class="block"><h3>The payments <span class="note">${b.rows.length} of them</span></h3><table><thead><tr><th>In (years)</th><th class="n">Payment</th><th class="n">Worth today</th></tr></thead><tbody>
          ${(b.rows.length > 24 ? [...b.rows.slice(0, 12), null, ...b.rows.slice(-6)] : b.rows).map(r => r ? `<tr><td>${r.years.toFixed(2)}</td><td class="n">${money(r.cash)}</td><td class="n">${money(r.pv)}</td></tr>` : `<tr><td colspan="3" class="note">…</td></tr>`).join("")}</tbody></table></div></div>`; };
    wire(["bdF", "bdC", "bdY", "bdN", "bdQ"], calc); } };
});
page("lab/ytm", "tools", () => {
  const html = head(crumbOf("tools", "Yield to maturity"), "Yield to maturity", "The one yield that makes a bond's payments add up to the price you type: what it returns a year if held to the end and every payment is reinvested at that same yield.") +
    `<div class="grid3">${fieldN("ymP", "Price ($)", 950)}${fieldN("ymF", "Face value ($)", 1000)}${fieldN("ymC", "Coupon (% a year)", 4)}${fieldN("ymN", "Years to maturity", 10, 'min="0.1" max="100"')}${freqSel("ymQ")}</div><div id="ymOut"></div>` +
    formula("Price = Σ payment ÷ (1 + y ÷ payments a year)^period. There's no formula for y, so it's found by trying: a higher yield always gives a lower price, so the calculator halves the gap between a yield that's too low and one that's too high, 200 times. Current yield is simpler: a year's coupons ÷ price.") +
    legal("Your inputs.");
  return { title: "Yield to maturity", html, after: () => wire(["ymP", "ymF", "ymC", "ymN", "ymQ"], () => {
    const P = val("ymP"), F = val("ymF"), C = val("ymC") / 100, N = val("ymN"), Q = +$("#ymQ").value, r = Calc.yieldToMaturity(P, F, C, N, Q);
    if (!r) { $("#ymOut").innerHTML = missing("No yield between −50% and 500% a year gives that price. Check the price, face value and years."); return; }
    const t = treasuryYield(N), b = Calc.bond(F, C, r.ytm, N, Q);
    $("#ymOut").innerHTML = kfs([["Yield to maturity", (r.ytm * 100).toFixed(3) + "%"], ["Current yield (coupons ÷ price)", r.current != null ? (r.current * 100).toFixed(3) + "%" : "–"],
      ["Priced at", (P / F * 100).toFixed(2) + "% of face"], ["Modified duration at that yield", b ? b.modified.toFixed(2) : "–"],
      ...(t ? [[`Treasury par yield, ${N} years (${fmt.day(D.rates.newest)})`, t.y.toFixed(2) + "%" + (t.exact ? "" : " (read between maturities)")]] : [])]); }) };
});
const LEG_DEFAULTS = [["call", 1, 100, 5, 100], ["call", -1, 110, 2, 100], ["none", 1, 90, 3, 100], ["none", 1, 100, 0, 100]];
page("lab/payoff", "tools", () => {
  const legRow = (k, [kind, side, strike, prem, qty]) => `<tr><td><select id="pk${k}">${["none", "call", "put", "stock"].map(o => `<option value="${o}" ${o === kind ? "selected" : ""}>${o === "none" ? "—" : o === "stock" ? "shares" : o}</option>`).join("")}</select></td>
      <td><select id="ps${k}"><option value="1" ${side === 1 ? "selected" : ""}>bought</option><option value="-1" ${side === -1 ? "selected" : ""}>sold</option></select></td>
      <td><input id="px${k}" type="number" step="any" value="${strike}"></td><td><input id="pp${k}" type="number" step="any" value="${prem}"></td><td><input id="pq${k}" type="number" step="1" value="${qty}"></td></tr>`;
  const html = head(crumbOf("tools", "Options payoff"), "Options payoff", "Profit or loss at expiry for up to four legs (calls, puts, shares), across every price the share could end at. Premiums are what you type; the chart ignores fees and early exercise.") +
    `<table class="legs"><thead><tr><th>Leg</th><th>Side</th><th>Strike (shares: price paid)</th><th>Premium a share</th><th>Shares</th></tr></thead><tbody>${LEG_DEFAULTS.map((d, k) => legRow(k, d)).join("")}</tbody></table>
    <div id="pyOut"></div>` +
    formula("At expiry a call is worth max(share − strike, 0), a put max(strike − share, 0); a leg's profit is that minus the premium, times the shares, and turned round if sold. Shares: price at expiry minus the price paid. The line adds the legs. Break-even: where it crosses zero. 'Unlimited': the line still climbs (or falls) past the chart's right edge, as a bought (or sold) call does.") +
    legal("Your inputs. One contract is usually 100 shares.");
  const ids = [0, 1, 2, 3].flatMap(k => ["pk", "ps", "px", "pp", "pq"].map(p => p + k));
  return { title: "Options payoff", html, after: () => wire(ids, () => {
    const legs = [0, 1, 2, 3].map(k => ({ kind: $("#pk" + k).value, side: +$("#ps" + k).value, strike: val("px" + k), premium: val("pp" + k) || 0, qty: val("pq" + k) || 0 }))
      .filter(l => l.kind !== "none" && l.strike > 0 && l.qty > 0).map(l => l.kind === "stock" ? { ...l, premium: 0 } : l);
    const r = Calc.payoff(legs);
    if (!r) { $("#pyOut").innerHTML = missing("Choose at least one leg with a strike and a number of shares."); return; }
    const pts = r.grid.map((g, i) => [g, r.vals[i]]), lim = v => v === "unlimited" ? "Unlimited" : money(v, 0);
    $("#pyOut").innerHTML = kfs([["Break-even" + (r.breakevens.length === 1 ? "" : "s"), r.breakevens.length ? r.breakevens.map(v => money(v)).join(", ") : "none"],
        ["Most gained (up to " + money(r.grid[r.grid.length - 1], 0) + ")", lim(r.max_gain)], ["Most lost", lim(r.max_loss)],
        ["Paid (−) or received (+) up front", money(-legs.reduce((a, l) => a + l.side * l.qty * (l.kind === "stock" ? l.strike : l.premium), 0), 0)]]) +
      `<div class="block"><h3>Profit at expiry, by the share's price then</h3>${xyLine(pts, { W: 1240, H: 280, xf: v => "$" + Math.round(v), yf: v => money(v, 0), zero: true,
        marks: r.breakevens.map(v => [v, 0, "break-even " + money(v)]), label: "Profit at expiry against the share price" })}</div>`; }) };
});
let frontSel = null;
page("lab/frontier", "tools", (a, b) => {
  const gate = labGate(); if (gate) return { title: "Two-company frontier", html: head(crumbOf("tools", "Two-company frontier"), "Two-company frontier", "") + gate };
  const cos = statCos(); frontSel = [(a || frontSel?.[0] || cos[0].t).toUpperCase(), (b || frontSel?.[1] || cos[1].t).toUpperCase()];
  const [A, B] = frontSel, x = [], y = []; ST.co[A].ret.forEach((v, i) => { const w = ST.co[B].ret[i]; if (v != null && w != null) { x.push(v); y.push(w); } });
  const opt = sel => cos.map(c => `<option ${c.t === sel ? "selected" : ""}>${c.t}</option>`).join("");
  const html = head(crumbOf("tools", "Two-company frontier"), "Two-company frontier", "Every mix of two companies, from all of one to all of the other, placed by how much it swung against what it returned over the last year. Historical only: a year's returns say little about the next one.") +
    `<div class="grid3"><div class="field"><label for="frA">First</label><select id="frA">${opt(A)}</select></div><div class="field"><label for="frB">Second</label><select id="frB">${opt(B)}</select></div></div><div id="frOut"></div>` +
    formula("Volatility of a mix = √(wa²·sa² + wb²·sb² + 2·wa·wb·ρ·sa·sb); its return = wa·ra + wb·rb. Swings and returns are each company's daily moves over the shared days, scaled to a year (×√252 and ×252). The mix with the least swing: wa = (sb² − ρ·sa·sb) ÷ (sa² + sb² − 2ρ·sa·sb).") +
    legal(`${PX} closes, the last year (private copy only). Not a recommended mix.`);
  return { title: "Two-company frontier", html, after: () => {
    const go = () => location.hash = `#lab/frontier/${$("#frA").value}/${$("#frB").value}`; $("#frA").onchange = go; $("#frB").onchange = go;
    if (x.length < 120 || A === B) { $("#frOut").innerHTML = missing(A === B ? "Pick two different companies." : "Fewer than 120 shared trading days for these two."); return; }
    const m = arr => arr.reduce((s, v) => s + v, 0) / arr.length, sd = arr => { const mu = m(arr); return Math.sqrt(arr.reduce((s, v) => s + (v - mu) ** 2, 0) / (arr.length - 1)); };
    const va = sd(x) * Math.sqrt(252), vb = sd(y) * Math.sqrt(252), ra = m(x) * 252, rb = m(y) * 252, rho = corr(x, y), f = Calc.frontier(va, vb, rho, ra, rb);
    const P = v => (v * 100).toFixed(1) + "%";
    $("#frOut").innerHTML = kfs([[`${A}: swing / return`, `${P(va)} / ${P(ra)}`], [`${B}: swing / return`, `${P(vb)} / ${P(rb)}`], ["Correlation", rho.toFixed(2)], ["Days", x.length],
        [`Least swing: ${Math.round(f.min_w * 100)}% ${A}, ${Math.round((1 - f.min_w) * 100)}% ${B}`, `${P(f.min.vol)} / ${P(f.min.ret)}`]]) +
      `<div class="block"><h3>Each mix, 5% steps <span class="note">across: volatility a year; up: average return a year</span></h3>${xyLine(f.points.map(p => [p.vol * 100, p.ret * 100]), { W: 900, H: 300, xf: v => v.toFixed(0) + "%", yf: v => v.toFixed(0) + "%", dots: true, zero: true,
        marks: [[vb * 100, rb * 100, "all " + B], [va * 100, ra * 100, "all " + A], [f.min.vol * 100, f.min.ret * 100, "least swing"]], label: "Volatility against return for each mix" })}</div>
      <p class="src">Average daily return × 252 is a simple yearly figure, not a compounded one.</p>`; } };
});

// ===================== Markets: Recession watch and Central banks =====================
let recession = null;
page("recession", "markets", () => {
  const top = head(crumbOf("markets", "Recession watch"), "Recession watch", "Four measures people watch for the economy, each with what it is and where it stands against its own past since 1990. It describes; it doesn't forecast, and no company's findings are explained by it.");
  if (!PRIVATE) return { title: "Recession watch", html: top + privateOnly("These come from FRED, asked live by your own copy (python3 argus_crawler.py --serve) and never saved.") };
  const body = () => {
    if (!recession) return missing("Asking FRED…");
    if (recession.status !== "ok") return missing(`No data: ${liveWhy(recession)}.`);
    // in words: the lowest or highest month outright, else the share of months at or below it
    const place = st => st.rank * st.months <= 1 ? `the lowest of ${st.months} months` : st.rank >= 1 ? `the highest of ${st.months} months`
      : `at or above ${Math.round(st.rank * 100)}% of months`;
    const unit = (s, v) => s.unit === "claims" ? Math.round(v).toLocaleString() : s.unit === "%" ? v.toFixed(1) + "%" : (v > 0 ? "+" : "") + v.toFixed(2);
    return Object.entries(recession.series).map(([id, s]) => { const st = s.standing;
      return `<div class="block rw"><h3>${esc(s.name)}</h3><p class="note">${esc(s.what)}</p>
        ${kfs([["Latest", s.latest ? `${unit(s, s.latest[1])} <span class="note">${s.freq === "monthly" ? s.latest[0].slice(0, 7) : fmt.day(s.latest[0])}</span>` : "–"],
          [s.freq === "monthly" ? "Against its past" : `${s.month ? s.month[0] : ""} average, against its past`,
            st ? `${s.freq === "monthly" ? "" : unit(s, s.month[1]) + ": "}${place(st)}` : "–"], ["Range since " + (st ? st.since.slice(0, 4) : "–"), st ? `${unit(s, st.low)} to ${unit(s, st.high)}` : "–"], ["Middle month", st ? unit(s, st.median) : "–"]])}
        <div class="chart-host" id="rw-${id}"></div><p class="src">Monthly ${s.freq === "monthly" ? "values" : "averages"} since 1990. Source: ${esc(s.source)}, via FRED (series ${id}).</p></div>`; }).join("")
      + `<p class="src">${FRED_NOTICE} <a href="https://fred.stlouisfed.org/docs/api/terms_of_use.html" target="_blank" rel="noopener">FRED API terms of use</a>. Fetched ${esc(recession.fetched || "")}, kept in memory only.</p>`;
  };
  const charts = () => { if (recession?.status !== "ok") return; Object.entries(recession.series).forEach(([id, s]) => { const host = $("#rw-" + id); if (!host || s.history.length < 2) return;
    const ref = id === "T10Y3M" ? [0, "zero (inverted below)"] : id === "SAHMREALTIME" ? [.5, "0.50 (the rule's mark)"] : null;
    lineChart(host, { dates: s.history.map(h => h[0] + "-01"), height: 200, series: [{ name: s.name, values: s.history.map(h => h[1]), cls: "price" },
      ...(ref ? [{ name: ref[1], values: s.history.map(() => ref[0]), cls: "spy", dash: true }] : [])] }); }); };
  return { title: "Recession watch", html: top + `<div id="rwBody">${body()}</div>` + `<p class="legal">Describes where each measure stands. Not a forecast and not investment advice.</p>`, after: () => {
    charts();
    if (!recession) live("/api/recession").then(d => { recession = d; const el = $("#rwBody"); if (el) { el.innerHTML = body(); charts(); } });
  } };
});

let fedRate = null;
// a yield curve: each maturity a step to the right (1 month ... 30 years), the rate up the side; up to three dates
function curveSvg(curves, label) {
  const W = 640, H = 260, m = { t: 14, b: 28, l: 40, r: 8 };
  const labels = [...new Set(curves.flatMap(c => (c.pts || []).map(p => p[0])))];
  const order = (D.rates?.curves?.now || []).map(p => p[0]); labels.sort((a, b) => order.indexOf(a) - order.indexOf(b));
  const vals = curves.flatMap(c => (c.pts || []).map(p => p[2])), lo = Math.min(...vals), hi = Math.max(...vals), pad = (hi - lo) * .1 || .2;
  const x = l => m.l + (W - m.l - m.r) * labels.indexOf(l) / Math.max(1, labels.length - 1), y = v => m.t + (H - m.t - m.b) * (hi + pad - v) / (hi - lo + 2 * pad);
  const ticks = [lo, (lo + hi) / 2, hi].map(v => `<line class="g" x1="${m.l}" x2="${W - m.r}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}"/><text class="ax" x="${m.l - 6}" y="${(y(v) + 3).toFixed(1)}" text-anchor="end">${v.toFixed(1)}%</text>`).join("");
  const xl = labels.map((l, i) => i % 2 === 0 || i === labels.length - 1 ? `<text class="ax" x="${x(l).toFixed(1)}" y="${H - 9}" text-anchor="middle">${l}</text>` : "").join("");
  const lines = curves.filter(c => c.pts).map(c => `<path class="${c.cls}" d="${c.pts.map((p, i) => (i ? "L" : "M") + x(p[0]).toFixed(1) + " " + y(p[2]).toFixed(1)).join("")}"/>` +
    (c.cls === "l" ? c.pts.map(p => `<circle class="pt" cx="${x(p[0]).toFixed(1)}" cy="${y(p[2]).toFixed(1)}" r="2.5"><title>${p[0]}: ${p[2].toFixed(2)}%</title></circle>`).join("") : "")).join("");
  return `<svg class="tsl curve" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(label)}">${ticks}${xl}${lines}</svg>`;
}
function ratesHtml() {
  const R = D.rates;
  if (!R) return missing("No Treasury yields saved yet: the next check (or <code>python3 argus_crawler.py --grid-views</code>) fetches them.");
  const now = Object.fromEntries(R.curves.now.map(p => [p[0], p[2]])), d = R.dates;
  const last = arr => arr.length ? arr[arr.length - 1][1] : null, s3 = last(R.s3m), s2 = last(R.s2y);
  const run = runs => { const r = runs[runs.length - 1]; return r && r[1] === R.newest ? r : null; };
  const pp = v => v == null ? "–" : (v >= 0 ? "+" : "\u2212") + Math.abs(v).toFixed(2) + " pts";
  const curNote = (v, r) => v == null ? "" : v < 0 ? `below zero for ${r ? r[2] : "?"} trading day${r && r[2] === 1 ? "" : "s"} now` : "above zero";
  const dy = x => `${fmt.day(x)} ${x.slice(0, 4)}`;
  const runRows = (runs, name) => runs.filter(r => r[2] >= 5).map(r => `<tr><td>${name}</td><td>${dy(r[0])}</td><td>${dy(r[1])}</td><td class="n">${r[2]}</td><td class="n">${r[3].toFixed(2)}</td></tr>`).join("");
  const hist = runRows(R.runs3m, "10 yr \u2212 3 mo") + runRows(R.runs2y, "10 yr \u2212 2 yr");
  return `<div class="two"><div>
      <div class="block"><h3>The yield curve <span class="note">solid: ${fmt.day(d.now)}; dashed: ${d.month ? fmt.day(d.month) : "–"}; dotted: ${d.year ? fmt.day(d.year) + " " + d.year.slice(0, 4) : "–"}</span></h3>
        ${curveSvg([{ pts: R.curves.year, cls: "l3" }, { pts: R.curves.month, cls: "l2" }, { pts: R.curves.now, cls: "l" }], "The Treasury yield curve now, a month ago and a year ago")}
        <p class="src">What the U.S. government pays to borrow for each length of time, as a yearly rate. When short-term rates are above long-term ones, the curve is called inverted.</p></div>
      <div class="block"><h3>Two spreads since ${R.first.slice(0, 4)} <span class="note">solid: 10 years minus 3 months; dashed: 10 years minus 2 years; percentage points</span></h3>
        ${tsLine([{ pts: R.s2y, cls: "l2" }, { pts: R.s3m }], { fmt: v => v.toFixed(1), zero: true, label: "The 10-year minus 3-month and 10-year minus 2-year Treasury spreads",
          xl: (() => { let py = ""; return dd => { const yv = dd.slice(0, 4); if (yv === py) return ""; py = yv; return yv; }; })() })}
        <p class="src">Below the zero line: the longer rate was under the shorter one that day.</p>
        ${hist ? `<table class="runs"><thead><tr><th>Below zero</th><th>From</th><th>To</th><th class="n">Trading days</th><th class="n">Lowest, pts</th></tr></thead><tbody>${hist}</tbody></table>
          <p class="src">Stretches of five trading days or more.</p>` : ""}</div>
    </div><div><div class="block kf-block"><h3>Key figures, ${fmt.day(d.now)}</h3><div class="kf">
      <div><span>3 months</span>${now["3 mo"] != null ? now["3 mo"].toFixed(2) + "%" : "–"}</div><div><span>2 years</span>${now["2 yr"] != null ? now["2 yr"].toFixed(2) + "%" : "–"}</div>
      <div><span>10 years</span>${now["10 yr"] != null ? now["10 yr"].toFixed(2) + "%" : "–"}</div><div><span>30 years</span>${now["30 yr"] != null ? now["30 yr"].toFixed(2) + "%" : "–"}</div>
      <div><span>10 years minus 3 months</span>${pp(s3)}<small class="note">${curNote(s3, run(R.runs3m))}</small></div>
      <div><span>10 years minus 2 years</span>${pp(s2)}<small class="note">${curNote(s2, run(R.runs2y))}</small></div></div>
      <p class="src">U.S. Department of the Treasury, Daily Par Yield Curve Rates: quotes taken near 3:30 PM each trading day, published by 6 PM Eastern. A U.S. government work, not subject to copyright.</p></div></div></div>`;
}
// ===================== Markets: FX (ECB reference rates) =====================
// a rate with enough digits to read: 161.2 / 19.91 / 0.9242
const fxNum = v => v >= 1000 ? Math.round(v).toLocaleString("en-US") : v >= 100 ? v.toFixed(1) : v >= 10 ? v.toFixed(2) : v.toFixed(4);
const fxChg = v => v == null ? "–" : (v >= 0 ? "+" : "\u2212") + Math.abs(v * 100).toFixed(1) + "%";
page("fx", "markets", () => {
  const F = D.fx, crumb = crumbOf("markets", "FX"), lede = "What one US dollar buys in 28 other currencies, worked out from the European Central Bank's daily euro reference rates.";
  if (!F) return { title: "FX", html: head(crumb, "FX", lede) + missing("Nothing saved yet: the next check (or <code>python3 argus_crawler.py --grid-views</code>) fetches the ECB's rates.") };
  const eur = F.rows.find(r => r.cur === "USD");
  const rows = F.rows.map(r => { const isEur = r.cur === "USD";
    return `<tr><td>${isEur ? "Euro" : esc(r.name)}</td><td class="tk">${isEur ? "EUR" : r.cur}</td><td class="n">${fxNum(r.usd)}</td><td class="n note">${isEur ? "–" : fxNum(r.eur)}</td>
      <td class="n">${fxChg(r.d1)}</td><td class="n">${fxChg(r.m1)}</td><td class="n">${fxChg(r.y1)}</td><td class="sp">${r.s.length > 1 ? spark(r.s, "l", null, 24) : ""}</td></tr>`; }).join("");
  const html = head(crumb, "FX", lede) +
    `<div class="two"><div>
      <div class="block"><h3>US dollars for one euro, since ${fmt.day(F.first)} ${F.first.slice(0, 4)} <span class="note">as the ECB publishes it</span></h3>
        ${tsLine([{ pts: F.eurusd }], { fmt: v => v.toFixed(2), label: "US dollars per euro, each working day", xl: (() => { let py = ""; return d => { const y = d.slice(0, 4); if (y === py || +y % 2) return ""; py = y; return y; }; })() })}</div>
    </div><div><div class="block kf-block"><h3>${fmt.day(F.newest)} ${F.newest.slice(0, 4)}</h3><div class="kf">
      <div><span>One euro</span>${eur ? "$" + eur.eur.toFixed(4) : "–"}</div><div><span>One dollar</span>${eur ? "\u20ac" + eur.usd.toFixed(4) : "–"}</div>
      <div><span>Dollar against the euro, a year</span>${eur ? fxChg(eur.y1) : "–"}</div><div><span>Currencies</span>${F.rows.length + 1}</div></div>
      <p class="src">Up means one dollar buys more of that currency than before.</p></div></div></div>
    <div class="section-head"><h2 class="display d2">Against the US dollar</h2><span class="note">Calculated: each currency's euro rate divided by the dollar's</span></div>
    <table class="fx"><thead><tr><th>Currency</th><th></th><th class="n">Per US dollar</th><th class="n">Per euro (ECB)</th><th class="n">Day</th><th class="n">Month</th><th class="n">Year</th><th>The last year</th></tr></thead><tbody>${rows}</tbody></table>
    <p class="src">Day, month and year compare the newest rate with the last working day at least that far back. The ECB publishes around 16:00 CET each working day except TARGET closing days; its rates come from a daily concertation between central banks across Europe.</p>` +
    legal(`Source: European Central Bank, euro foreign exchange reference rates (ECB Data Portal). Rates against the US dollar are calculated here from them. The ECB publishes them "for information purposes only".`, "Rates as published; no forecast.");
  return { title: "FX", html };
});
// a rate that changes on set dates, drawn as steps: flat until the next change, then up or down, out to today
const steps = (changes, end) => changes.flatMap((c, i) => { const nx = changes[i + 1]; return [[c[0], c[1]], [nx ? nx[0] : end, c[1]]]; });
function centralBanksHtml() {
  const C = D.cb || {}, today = daysAgo(0), dfr = C.ecb?.DFR, n = dfr?.now;
  const pp = v => (v >= 0 ? "+" : "\u2212") + Math.abs(v).toFixed(2) + " pts";
  const fed = `<div class="pnl"><h3>Federal Reserve</h3><div class="fig" id="cbFed">${PRIVATE ? "…" : "–"}</div>
      <p id="cbFedNote">${PRIVATE ? "Federal funds effective rate, asking FRED…" : "The fed funds rate shows on your own copy only (FRED, live)."}</p>
      <p class="note">Next decision: ${(() => { const m = (D.fed?.fomc || []).find(x => x.d >= today); return m ? fmt.day(m.d) + " " + m.d.slice(0, 4) : "none on the published schedule"; })()}</p></div>`;
  const ecb = `<div class="pnl"><h3>European Central Bank</h3><div class="fig">${n ? n.rate.toFixed(2) + "%" : "–"}</div>
      <p>${n ? `Deposit facility rate since ${fmt.day(n.since)} ${n.since.slice(0, 4)}${n.before != null ? `, ${pp(n.rate - n.before)} from ${n.before.toFixed(2)}%` : ""}.` : "Not fetched yet."}${C.ecb?.MRR_FR?.now ? ` Main refinancing ${C.ecb.MRR_FR.now.rate.toFixed(2)}%, marginal lending ${C.ecb.MLFR?.now?.rate.toFixed(2) ?? "–"}%.` : ""}</p>
      <p class="note">Next decision: ${C.ecbNext ? fmt.day(C.ecbNext.d) + " " + C.ecbNext.d.slice(0, 4) : "none on the ECB's calendar"}</p></div>`;
  const b = C.boe;
  const boe = `<div class="pnl"><h3>Bank of England</h3><div class="fig">${b ? b.rate.toFixed(2) + "%" : "–"}</div>
      <p>${b ? `Bank Rate since ${fmt.day(b.since)} ${b.since.slice(0, 4)}, ${pp(b.change)}, as the Bank's own page gave it on ${fmt.day(b.checked)}. Copied by hand: the Bank's database refuses automated requests.` : "Shown on your own copy only: the Bank's terms allow its website material for personal use."}</p>
      ${b ? `<p class="note">Next announcement: ${C.boeNext ? fmt.day(C.boeNext.d) + " " + C.boeNext.d.slice(0, 4) : "none on the Bank's calendar"} · <a href="${esc(b.src)}" target="_blank" rel="noopener">the Bank's page ↗</a></p>` : ""}</div>`;
  const chart = dfr?.s?.length > 1 ? `<div class="block"><h3>The ECB's deposit facility rate, every change since ${dfr.s[0][0].slice(0, 4)} <span class="note">percent</span></h3>
      ${tsLine([{ pts: steps(dfr.s, today) }], { W: 1240, H: 220, fmt: v => v.toFixed(1), zero: true, label: "The ECB deposit facility rate since 1999, as steps", xl: (() => { let py = ""; return d => { const y = d.slice(0, 4); if (y === py || +y % 3) return ""; py = y; return y; }; })() })}
      <p class="src">One step per change, dated the day it took effect (${dfr.s.length} of them). ECB Data Portal, free reuse with the ECB cited.</p></div>` : "";
  const meets = (C.meetings || []).slice(0, 12);
  const list = meets.length ? `<ul class="rows">${meets.map(m => `<li><span class="d">${fmt.day(m.d)} ${m.d.slice(0, 4)}</span><span class="t">${esc(m.what)}</span><span class="note">${esc(m.note)}</span></li>`).join("")}</ul>` : "";
  return `<div class="section-head"><h2 class="display d2">${PRIVATE ? "Three central banks" : "Central bank rates"}</h2><span class="note">${PRIVATE ? "Each one's policy rate and next decision" : "ECB policy rates and scheduled decisions"}</span></div>
    ${PRIVATE ? `<div class="grid3">${fed}${ecb}${boe}</div>` : `<div>${ecb}</div>`}${chart}
    ${list ? `<div class="section-head"><h2 class="display d2">Next decisions</h2><span class="note">From each bank's own calendar${PRIVATE ? "" : "; the Bank of England's on your own copy only"}</span></div>${list}` : ""}`;
}
page("fed", "markets", () => {
  const today = daysAgo(0), meetings = D.fed?.fomc || [], next = meetings.find(m => m.d >= today);
  const macroSpark = (pts, col = "#00e5b0") => {
    if (!pts || pts.length < 2) return "";
    const lo = Math.min(...pts), hi = Math.max(...pts), span = hi - lo || 1;
    const d = pts.map((v, i) => `${i ? "L" : "M"}${(i / (pts.length - 1) * 200).toFixed(1)} ${(30 - (v - lo) / span * 26).toFixed(1)}`).join("");
    return `<svg class="mspark" viewBox="0 0 200 34" preserveAspectRatio="none" aria-hidden="true"><path d="${d}" fill="none" stroke="${col}" stroke-width="1.6"/></svg>`;
  };
  const fiscalHtml = (D.fiscal || D.bls) ? `<div class="section-head"><h2 class="display d2">US fiscal &amp; BLS macro</h2><span class="note">Treasury Fiscal Data API &amp; Bureau of Labor Statistics · public domain</span></div>
    <div class="grid3">
      ${D.fiscal?.debt ? `<div class="pnl"><h3>US Total Public Debt</h3><div class="fig">$${D.fiscal.debt[1].toFixed(2)}T</div>${macroSpark(D.fiscal.debt_s, "#38bdf8")}<p>Debt held by the public: $${D.fiscal.debt[2].toFixed(2)}T (as of ${fmt.day(D.fiscal.debt[0])}).</p><p class="note">Treasury Fiscal Data · Debt to the Penny</p></div>` : ""}
      ${D.fiscal?.tga ? `<div class="pnl"><h3>Treasury Cash (TGA)</h3><div class="fig">$${D.fiscal.tga[1].toFixed(1)}B</div>${macroSpark(D.fiscal.tga_s, "#00e5b0")}<p>Treasury General Account opening balance on ${fmt.day(D.fiscal.tga[0])}.</p><p class="note">Daily Treasury Statement</p></div>` : ""}
      ${D.bls?.meta?.CUSR0000SA0?.latest ? `<div class="pnl"><h3>CPI-U Inflation (BLS)</h3><div class="fig">${D.bls.meta.CUSR0000SA0.latest.yoy != null ? D.bls.meta.CUSR0000SA0.latest.yoy.toFixed(2) + "%" : D.bls.meta.CUSR0000SA0.latest.value}</div>${macroSpark(D.bls.series?.CUSR0000SA0, "#fbbf24")}<p>12-month YoY change (${D.bls.meta.CUSR0000SA0.latest.ym}; index ${D.bls.meta.CUSR0000SA0.latest.value}).</p><p class="note">BLS CUSR0000SA0</p></div>` : ""}
      ${D.bls?.meta?.LNS14000000?.latest ? `<div class="pnl"><h3>Unemployment Rate</h3><div class="fig">${D.bls.meta.LNS14000000.latest.value.toFixed(1)}%</div>${macroSpark(D.bls.series?.LNS14000000, "#f0703c")}<p>Official US unemployment rate for ${D.bls.meta.LNS14000000.latest.ym}.</p><p class="note">BLS LNS14000000</p></div>` : ""}
      ${D.bls?.meta?.CES0000000001?.latest ? `<div class="pnl"><h3>Nonfarm Payrolls</h3><div class="fig">${(D.bls.meta.CES0000000001.latest.value / 1000).toFixed(2)}M</div>${macroSpark(D.bls.series?.CES0000000001, "#2bb3a3")}<p>Total nonfarm employment (${D.bls.meta.CES0000000001.latest.ym}${D.bls.meta.CES0000000001.latest.yoy != null ? `, ${D.bls.meta.CES0000000001.latest.yoy >= 0 ? "+" : ""}${D.bls.meta.CES0000000001.latest.yoy}% YoY` : ""}).</p><p class="note">BLS CES0000000001</p></div>` : ""}
      ${D.bls?.meta?.WPSFD4?.latest ? `<div class="pnl"><h3>PPI Final Demand</h3><div class="fig">${D.bls.meta.WPSFD4.latest.yoy != null ? D.bls.meta.WPSFD4.latest.yoy.toFixed(2) + "%" : D.bls.meta.WPSFD4.latest.value}</div>${macroSpark(D.bls.series?.WPSFD4, "#94a3b8")}<p>Producer Price Index YoY (${D.bls.meta.WPSFD4.latest.ym}; index ${D.bls.meta.WPSFD4.latest.value}).</p><p class="note">BLS WPSFD4</p></div>` : ""}
    </div>` : "";
  const html = head(crumbOf("markets", "Fed and rates"), "Fed and rates", PRIVATE ? "What the U.S. government pays to borrow, from 1 month to 30 years; US Treasury fiscal & BLS macro; the Fed's, the ECB's and the Bank of England's policy rates and next decisions; then the Fed's meetings and newest press releases." : "What the U.S. government pays to borrow, from 1 month to 30 years; US Treasury fiscal & BLS macro; ECB policy rates and scheduled decisions; then the Fed's meetings and newest press releases.") +
    ratesHtml() + fiscalHtml + centralBanksHtml() + `<div class="section-head"><h2 class="display d2">The Federal Reserve</h2></div>
    <div class="${PRIVATE ? "grid3" : "grid2"}"><div class="pnl"><h3>Next FOMC decision</h3><div class="fig">${next ? fmt.day(next.d) : "–"}</div><p>${next ? esc(next.what) + "; " + esc(next.note) : "None on the published schedule."}</p></div>
      ${PRIVATE ? `<div class="pnl"><h3>Fed funds rate</h3><div class="fig" id="fedRate">…</div><p id="fedRateNote">Asking FRED…</p></div>` : ""}
      <div class="pnl"><h3>Meetings listed</h3><div class="fig">${meetings.length}</div><p>From a year back to the end of the Fed's published calendar.</p></div></div>
    <div class="section-head"><h2 class="display d2">FOMC meetings</h2><span class="note"><a href="https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm" target="_blank" rel="noopener">The Fed's calendar ↗</a></span></div>
    <ul class="rows">${meetings.map(m => `<li${m.d < today ? ' class="past"' : ""}><span class="d">${fmt.day(m.d)} ${m.d.slice(0, 4)}</span><span class="t">${esc(m.what)}</span><span class="note">${m.d < today ? "held" : esc(m.note)}</span></li>`).join("")}</ul>
    <div class="section-head"><h2 class="display d2">Newest press releases</h2><span class="note">The Fed's own RSS feeds, titles and links only</span></div>
    ${(D.fed?.news || []).length ? `<ul class="rows">${D.fed.news.map(n => `<li><span class="d">${n.d ? fmt.day(n.d) : ""}</span><a class="t" href="${esc(n.link)}" target="_blank" rel="noopener">${esc(n.title)}</a><span class="note">${esc(n.topics.join(", "))}</span></li>`).join("")}</ul>`
      : missing("No Fed press releases saved yet: the next check fetches them.")}` + legal("U.S. Treasury: Daily Par Yield Curve Rates. European Central Bank: key interest rates (ECB Data Portal) and the Governing Council's calendar (copied by hand, checked 2026-12-13)." + (PRIVATE ? " Bank of England: Bank Rate and MPC dates copied by hand from its website (checked 2026-12-13), personal use." : "") + " Federal Reserve Board: FOMC calendar (copied by hand, checked 2026-12-12) and press-release RSS feeds." + (PRIVATE ? " Fed funds rate: FRED, live, not saved." : ""), "Describes rates as published; no forecast.");
  return { title: "Fed and rates", html, after: () => {
    if (!PRIVATE) return;
    const show = d => { const s = d.series?.DFF?.summary;
      if (d.status === "ok" && s) { $("#fedRate").textContent = s.value.toFixed(2) + "%"; if ($("#cbFed")) { $("#cbFed").textContent = s.value.toFixed(2) + "%"; $("#cbFedNote").textContent = `Federal funds effective rate on ${fmt.day(s.date)} (FRED, live).`; } $("#fedRateNote").textContent = `The effective rate on ${fmt.day(s.date)}${s.year_ago != null ? `; ${s.year_ago.toFixed(2)}% a year before` : ""}. ${FRED_NOTICE}`; }
      else { $("#fedRate").textContent = "no data"; $("#fedRateNote").textContent = liveWhy(d) + "."; if ($("#cbFed")) { $("#cbFed").textContent = "no data"; $("#cbFedNote").textContent = liveWhy(d) + "."; } } };
    if (fedRate) show(fedRate); else live("/api/economy").then(d => { fedRate = d; if ($("#fedRate")) show(d); });
  } };
});

// PRIVATE BEGIN
// ===================== Tools: simulated paper trading =====================
function paperView(part, label, cls) {
  const s = part.summary || part.state?.summary || {};
  const eq = part.equity || [];
  const trades = (part.trades || []).filter(t => t.kind !== "decided").slice().reverse();
  const pos = part.state?.positions || null;
  return `<p><span class="${cls}">${label}</span></p>
    <div class="kf"><div><span>Simulated equity</span>${s.equity != null ? "$" + Math.round(s.equity).toLocaleString() : "–"}</div><div><span>Simulated return</span><b class="${dirc(s.return)}">${pct(s.return)}</b></div>
      <div><span>SPY over the same days</span>${pct(s.spy_return)}</div><div><span>Sharpe (0% rate)</span>${s.sharpe == null ? "–" : s.sharpe.toFixed(2)}</div>
      <div><span>Deepest fall</span>${s.drawdown ? pct(s.drawdown.drawdown) : "–"}</div><div><span>Positions opened / closed</span>${s.opened ?? 0} / ${s.closed ?? 0}${s.closed ? ` (${s.won} gained)` : ""}</div></div>
    ${eq.length > 1 ? `<div class="block"><h3>Simulated equity and SPY, from 100</h3><div class="chart-host" id="eqChart"></div></div>` : missing("Not enough trading days yet to draw the equity curve.")}
    ${pos && Object.keys(pos).length ? `<div class="block"><h3>The strategy's simulated positions</h3><table><thead><tr><th>Company</th><th>Opened</th><th class="n">Shares</th><th class="n">Entry</th></tr></thead><tbody>${Object.entries(pos).map(([t, p]) => `<tr><td class="tk">${t}</td><td>${p.opened}</td><td class="n">${p.shares}</td><td class="n">$${p.entry.toFixed(2)}</td></tr>`).join("")}</tbody></table></div>` : ""}
    <div class="block"><h3>Trade log</h3>${trades.length ? `<table><thead><tr><th>Day</th><th>What</th><th>Company</th><th class="n">Shares</th><th class="n">Price</th><th class="n">Result</th><th>Why</th></tr></thead><tbody>${trades.slice(0, 120).map(t =>
      `<tr><td>${t.day}</td><td>${t.kind === "open" ? "simulated position opened" : t.kind === "close" ? "simulated position closed" : "skipped"}</td><td class="tk">${t.ticker}</td><td class="n">${t.shares ?? ""}</td><td class="n">${t.price != null ? "$" + t.price.toFixed(2) : ""}</td>
       <td class="n ${dirc(t.pnl)}">${t.pnl != null ? (t.pnl >= 0 ? "+" : "−") + "$" + Math.abs(t.pnl).toFixed(0) : ""}</td><td class="note">${esc(t.kind === "skipped" ? t.skip : t.why)}${t.link ? ` <a href="${esc(t.link)}" target="_blank" rel="noopener">finding ↗</a>` : ""}</td></tr>`).join("")}</tbody></table>` : missing("No trades yet.")}</div>
    <p class="src">Rules in paper/strategy.py: long only, on insider-buying findings; 5% per position, caps of 10% per company and 25% per sector; held 20 trading days or closed after a 15% fall; filled at the first open after the finding was public, plus 0.1% costs each way.</p>
    <p class="legal">Simulated research with fake money. No brokerage, no real orders, ever. Not investment advice.</p>`;
}
function eqChart(part) {
  const eq = part.equity || []; if (eq.length < 2) return;
  const spy = eq.map(e => e.spy);
  lineChart($("#eqChart"), { dates: eq.map(e => e.day), series: [{ name: "Simulated", values: rebase(eq.map(e => e.equity)), cls: "paper" }, ...(spy.some(v => v != null) ? [{ name: "SPY", values: rebase(spy), cls: "spy", dash: "4 3" }] : [])], labelEnds: true, height: 260 });
}
page("sim/paper", "tools", () => {
  const P = D.paper;
  const body = !PRIVATE ? privateOnly("Simulated paper trading stays on the private copy.")
    : !P?.live ? missing("Live paper hasn't started. It starts with the first daily run (<code>python3 -m paper</code>), and acts only on findings that become public after that.") + (P?.backtest ? `<p class="note">The backtest on past data is in <a href="#research/past/replay">Replay</a>.</p>` : "")
    : paperView(P.live, "Live paper (simulated)", "sim");
  return { title: "Paper account", html: head(crumbOf("tools", "Paper account"), "Paper account", "A strategy run by written rules with fake money, on the crawler's own findings, from the day it started.") + body,
    after: () => P?.live && eqChart(P.live) };
});
page("sim/replay", "tools", () => {
  const P = D.paper;
  const body = !PRIVATE ? privateOnly("The backtest uses licensed prices and stays on the private copy.")
    : !P?.backtest ? missing("Not run yet: <code>python3 -m paper --backtest</code>.")
    : paperView(P.backtest, "Backtest (simulated, past data)", "sim bt") + `<p class="note">Kept apart from live paper: past findings here include ones replayed on old data, and the rules were written before the event study's results were seen.</p>`;
  return { title: "Replay", html: head(crumbOf("tools", "Replay"), "Replay", "The same written rules run over the past: every finding since the prices start, filled at the first open after it was public.") + body,
    after: () => P?.backtest && eqChart(P.backtest) };
});
page("league", "tools", () => ({ title: "League", html: head(crumbOf("tools", "League"), "League", "Simple written up/down rules against two plain guesses: \"always up\" and \"repeat the last move\".") +
  (PRIVATE ? "" : privateOnly("The League stays on the private copy.")) }), PRIVATE ? ["league"] : []);

// ===================== Research -> Live simulated: Bot Arena (private, simulated only) =====================
// Each bot runs on the same paper engine with fake $100,000. Distinct teal/amber/slate colours plus dash
// patterns so every curve still reads for colour-blind users; SPY stays a neutral dashed line.
const ARENA_STYLE = {
  original:         { color: "#fbbf24", dash: "",        w: 2.2 },
  first_buyer:      { color: "#7dd3c8", dash: "8 3",     w: 1.8 },
  shrinking_shares: { color: "#38bdf8", dash: "",        w: 1.8 },
  dip_buyer:        { color: "#d99b43", dash: "6 3 2 3", w: 1.7 },
  momentum:         { color: "#2bb3a3", dash: "",        w: 2.2 },
  spy_hold:         { color: "#cbd5e1", dash: "2 3",     w: 1.7 },
  random:           { color: "#94a3b8", dash: "3 3",     w: 1.6 },
};
const ARENA_FALLBACK = { color: "#94a3b8", dash: "", w: 1.6 };
const arenaStyle = id => ARENA_STYLE[id] || ARENA_FALLBACK;
const arenaSwatch = (color, dash) => `<svg width="20" height="10" aria-hidden="true"><line x1="0" y1="5" x2="20" y2="5" stroke="${color}" stroke-width="2"${dash ? ` stroke-dasharray="${dash}"` : ""}/></svg>`;
const arenaHasPos = sec => Boolean(sec?.summary && sec.summary.opened > 0);
const arenaNum = (v, fn) => v != null && isFinite(v) ? fn(v) : "–";
const arenaBanner = () => `<div class="arena-banner"><span class="sim">Simulated</span><strong>Simulated: fake money, no real orders, ever.</strong><span>Past results don't say what comes next.</span></div>`;
const ARENA_SURV = `<p class="arena-surv">The watchlist was chosen in 2026, so it includes companies that already did well. Backtests on it look better than they would have in real time.</p>`;

// Slice arena.days and SPY down to the days where at least one shown bot has a saved mark, and scale SPY from $100k.
function arenaSlice(arena, mode, bots) {
  const days = arena.days || [], spy = arena.spy || [], idx = [];
  for (let i = 0; i < days.length; i++) {
    if (bots.some(b => { const v = b[mode]?.eq?.[i]; return v != null && isFinite(v); })) idx.push(i);
  }
  const slicedDays = idx.map(i => days[i]);
  let spy0 = null;
  for (const i of idx) { if (spy[i] != null && isFinite(spy[i]) && spy[i] > 0) { spy0 = spy[i]; break; } }
  const spyEq = spy0 ? idx.map(i => spy[i] != null && isFinite(spy[i]) ? Math.round(spy[i] / spy0 * 100000) : null) : null;
  const botSeries = bots.map(b => {
    const st = arenaStyle(b.id);
    return { id: b.id, name: b.name, values: idx.map(i => { const v = b[mode]?.eq?.[i]; return v != null && isFinite(v) ? v : null; }),
      color: st.color, dash: st.dash, width: st.w };
  });
  return { days: slicedDays, spyEq, botSeries };
}

// Newest simulated position for a bot in one mode (prefers an opened position; ignores skipped orders).
function arenaLatestPos(bot, mode) {
  const trades = bot[mode]?.trades || [];
  return trades.find(t => t.kind === "open") || trades.find(t => t.kind === "close") || null;
}

// One leaderboard table for either "live" or "backtest" (never mixed).
function arenaLeaderboard(arena, mode) {
  const bots = arena.bots || [];
  const randSec = bots.find(b => b.id === "random")?.[mode];
  const randRet = arenaHasPos(randSec) && isFinite(randSec.summary.return) ? randSec.summary.return : null;
  // Rank active bots by simulated return descending; keep bots with no positions at the bottom in display order.
  const order = bots.map((b, i) => ({ b, i, active: arenaHasPos(b[mode]) }));
  order.sort((a, b) => {
    if (a.active !== b.active) return a.active ? -1 : 1;
    if (a.active && b.active) {
      const ra = a.b[mode].summary.return ?? -Infinity, rb = b.b[mode].summary.return ?? -Infinity;
      if (ra !== rb) return rb - ra;
    }
    return a.i - b.i;
  });
  const rows = order.map(({ b, active }) => {
    const s = b[mode]?.summary || {}, st = arenaStyle(b.id);
    const ret = active && isFinite(s.return) ? s.return : null;
    const vsSpy = ret != null && isFinite(s.spy_return) ? ret - s.spy_return : null;
    const vsRand = ret != null && randRet != null ? ret - randRet : null;
    const dd = active && isFinite(s.drawdown?.drawdown) ? s.drawdown.drawdown : null;
    const sharpe = active && isFinite(s.sharpe) ? s.sharpe : null;
    return `<tr class="click${active ? "" : " arena-empty"}" data-go="#research/live/arena/${esc(b.id)}">
      <td class="bot-cell"><a class="bot-link" href="#research/live/arena/${esc(b.id)}"><span class="arena-dot" style="background:${st.color}"></span>${esc(b.name)}</a><span class="arena-kind">${esc(b.kind)}</span>
        <span class="bot-sub">${active ? esc(b.blurb) : "no simulated positions yet"}</span></td>
      <td class="n ${ret != null ? dirc(ret) : ""}">${ret != null ? pct(ret) : "–"}</td>
      <td class="n ${vsSpy != null ? dirc(vsSpy) : ""}">${vsSpy != null ? pct(vsSpy) : "–"}</td>
      <td class="n ${vsRand != null ? dirc(vsRand) : ""}">${vsRand != null ? pct(vsRand) : "–"}</td>
      <td class="n">${sharpe != null ? sharpe.toFixed(2) : "–"}</td>
      <td class="n">${dd != null ? pct(dd) : "–"}</td>
      <td class="n">${active ? s.opened.toLocaleString("en-US") : "–"}</td>
    </tr>`;
  }).join("");
  return `<div class="arena-table-wrap"><table class="arena-lb"><thead><tr>
    <th>Bot</th><th class="n">Simulated return</th><th class="n">Against SPY</th><th class="n">Against Random</th>
    <th class="n">Sharpe</th><th class="n">Deepest fall</th><th class="n">Positions opened</th>
  </tr></thead><tbody>${rows}</tbody></table></div>`;
}

// Multi-bot equity curve race from $100k with SPY as a neutral dashed reference line and click-to-spotlight legend.
function arenaMountRace(hostId, legendId, arena, mode) {
  const host = $("#" + hostId), leg = $("#" + legendId);
  if (!host) return;
  const slice = arenaSlice(arena, mode, arena.bots || []);
  if (slice.days.length < 2) {
    host.innerHTML = missing(mode === "live"
      ? "Not enough live trading days yet to draw the equity curves. Live runs record marks after each completed session."
      : "Not enough backtest days saved yet to draw the equity curves.");
    if (leg) leg.innerHTML = "";
    return;
  }
  const spyColor = getComputedStyle(root).getPropertyValue("--spy").trim() || "#8d9396";
  let focus = null;   // null = show every bot at full strength; bot id = highlight that bot against SPY
  const draw = () => {
    const series = slice.botSeries.map(s => ({
      name: s.name, values: s.values, color: s.color, dash: s.dash,
      width: focus === s.id ? s.width + 0.9 : s.width,
      opacity: focus && focus !== s.id ? 0.2 : 1,
    }));
    if (slice.spyEq) series.push({ name: "SPY (index)", values: slice.spyEq, cls: "spy", color: spyColor, dash: "5 4", width: 1.6, opacity: 1 });
    lineChart(host, { dates: slice.days, series, money: true, yRight: false, height: 300,
      label: `Simulated Bot Arena ${mode} equity curves from $100k against SPY` });
  };
  if (leg) {
    const lastVal = vals => { for (let k = vals.length - 1; k >= 0; k--) if (vals[k] != null) return vals[k]; return null; };
    const spyLast = slice.spyEq ? lastVal(slice.spyEq) : null;
    leg.innerHTML = slice.botSeries.map(s => {
      const lv = lastVal(s.values);
      return `<button type="button" class="arena-leg-btn" data-bot="${esc(s.id)}" aria-pressed="false">${arenaSwatch(s.color, s.dash)}<span>${esc(s.name)}</span><span class="num">${lv != null ? fmt.usd(lv, 0) : "–"}</span></button>`;
    }).join("") + (slice.spyEq ? `<span class="arena-leg-ref">${arenaSwatch(spyColor, "5 4")}<span>SPY</span><span class="num">${spyLast != null ? fmt.usd(spyLast, 0) : "–"}</span></span>` : "");
    leg.addEventListener("click", e => {
      const btn = e.target.closest("button[data-bot]"); if (!btn) return;
      focus = focus === btn.dataset.bot ? null : btn.dataset.bot;
      $$("button[data-bot]", leg).forEach(b => {
        b.setAttribute("aria-pressed", String(focus === b.dataset.bot));
        b.classList.toggle("dim", Boolean(focus && focus !== b.dataset.bot));
      });
      draw();
    });
  }
  draw();
}

// Small Arena web scene: reuses Web.draw on its own canvas with one marker per bot lighting its newest simulated
// position's ticker. Never touches Web.spider (Live crawl owns that token) and respects reduced motion.
function arenaMountWeb(cv, tip, stripEl, arena, initialMode) {
  if (!cv) return { stop: () => {}, setMode: () => {} };
  let mode = initialMode, alive = true, raf = 0, spun = Web.reduce() ? 1 : 0, t0 = null, lastPulse = 0, hits = [];
  const bots = arena.bots || [];
  const renderStrip = () => {
    if (!stripEl) return;
    stripEl.innerHTML = bots.map(b => {
      const pos = arenaLatestPos(b, mode), st = arenaStyle(b.id);
      return `<a class="arena-pill" href="#research/live/arena/${esc(b.id)}"><span class="arena-dot" style="background:${st.color}"></span><span>${esc(b.name)}</span>${pos ? `<span class="tk">${esc(pos.ticker)}</span>` : `<span class="none">no positions</span>`}</a>`;
    }).join("");
  };
  const paint = (now, force = false) => {
    raf = 0; if (!alive || !cv.isConnected) return;
    const still = Web.reduce();
    if (still) spun = 1;
    else if (spun < 1 && now) { t0 ??= now; spun = Math.min(1, (now - t0) / 1100); }
    // Throttle gentle breathing frames to ~24fps once the web finishes spinning in.
    if (!force && !still && spun >= 1 && (now || 0) - lastPulse < 42) {
      if (!document.hidden) raf = requestAnimationFrame(paint);
      return;
    }
    lastPulse = now || 0;
    const { c, W, H } = Web.fit(cv);
    if (!W || !H) return;
    const small = W < 540, spokes = Math.max(bots.length * 2, 14);
    const R = small ? Math.min(W * 0.28, H * 0.34) : Math.min(W * 0.34, H * 0.38);
    const cx = W / 2, cy = H / 2;
    const { at } = Web.draw(c, { cx, cy, R, spokes, rings: 8, seed: 29, t: spun, tint: "56 189 248", rot: 0.15 });
    const font = getComputedStyle(root).getPropertyValue("--font");
    const mono = getComputedStyle(root).getPropertyValue("--mono");
    const bg = getComputedStyle(root).getPropertyValue("--bg").trim() || "#080b10";
    const pulse = still ? 0.5 : 0.5 + 0.5 * Math.sin((now || 0) * 0.0028);
    hits = [];
    if (spun >= 0.99) {
      bots.forEach((b, k) => {
        const sp = Math.round(k * spokes / bots.length) % spokes;
        const pos = arenaLatestPos(b, mode), st = arenaStyle(b.id);
        const [x, y] = at(sp, pos ? 0.68 : 0.30);
        const [lx, ly] = at(sp, 1.12);
        // Marker on the bot's spoke: lit glow + ticker when it has a simulated position, quiet ring otherwise.
        c.save();
        if (pos) {
          c.beginPath(); c.arc(x, y, 8 + pulse * 4, 0, Math.PI * 2);
          c.strokeStyle = st.color; c.globalAlpha = 0.28 + pulse * 0.22; c.lineWidth = 1.2; c.stroke();
          c.globalAlpha = 1; c.shadowColor = st.color; c.shadowBlur = 10;
          c.fillStyle = st.color; c.beginPath(); c.arc(x, y, 5, 0, Math.PI * 2); c.fill();
          c.shadowBlur = 0; c.strokeStyle = bg; c.lineWidth = 1.5; c.stroke();
          // Ticker label beside the lit marker.
          const side = x >= cx ? 1 : -1;
          c.font = `600 11.5px ${mono}`; c.fillStyle = "#f1f5f9";
          c.textAlign = side > 0 ? "left" : "right";
          c.fillText(pos.ticker, x + side * 10, y + 4);
        } else {
          c.fillStyle = bg; c.strokeStyle = st.color; c.globalAlpha = 0.65; c.lineWidth = 1.5;
          c.beginPath(); c.arc(x, y, 4.2, 0, Math.PI * 2); c.fill(); c.stroke();
        }
        // Bot name near the outer rim, measured and clamped so 390px screens never clip text.
        const cs = lx - cx;
        c.globalAlpha = pos ? 0.92 : 0.6;
        c.font = `500 ${small ? 11 : 12}px ${font}`; c.fillStyle = "#cbd5e1";
        const align = Math.abs(cs) < 18 ? "center" : cs > 0 ? "left" : "right";
        const tw = c.measureText(b.name).width;
        let clampedX = lx;
        if (align === "left") clampedX = Math.min(lx, W - tw - 8);
        else if (align === "right") clampedX = Math.max(lx, tw + 8);
        else clampedX = Math.max(tw / 2 + 8, Math.min(W - tw / 2 - 8, lx));
        c.textAlign = align;
        const clampedY = Math.max(14, Math.min(H - 8, ly + 4));
        c.fillText(b.name, clampedX, clampedY);
        c.restore();
        hits.push({ x, y, b, pos, st });
      });
    }
    if (!still && alive && !document.hidden) raf = requestAnimationFrame(paint);
  };
  const near = ev => {
    const r = cv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
    return hits.map(h => ({ h, d: Math.hypot(h.x - x, h.y - y) })).filter(o => o.d < 22).sort((a, b) => a.d - b.d)[0]?.h || null;
  };
  const onMove = ev => {
    const h = near(ev); cv.style.cursor = h ? "pointer" : "";
    if (!tip) return;
    if (!h) { tip.hidden = true; return; }
    tip.hidden = false;
    const W = cv.clientWidth;
    tip.style.left = Math.max(6, h.x + 240 > W ? h.x - 242 : h.x + 12) + "px";
    tip.style.top = Math.max(6, h.y - 12) + "px";
    tip.innerHTML = `<b>${esc(h.b.name)}</b><br>` + (h.pos
      ? `Newest simulated position: <b>${esc(h.pos.ticker)}</b> (${esc(h.pos.day)})<br><span class="note">${esc(h.pos.why || h.b.blurb)}</span>`
      : `<span class="note">No simulated positions yet.</span>`);
  };
  const onLeave = () => { if (tip) tip.hidden = true; };
  const onClick = ev => { const h = near(ev); if (h) location.hash = "#research/live/arena/" + encodeURIComponent(h.b.id); };
  const onVis = () => { if (!document.hidden && alive && !Web.reduce() && !raf) raf = requestAnimationFrame(paint); };
  const ro = new ResizeObserver(() => { if (alive && cv.isConnected) paint(performance.now(), true); });
  cv.addEventListener("mousemove", onMove);
  cv.addEventListener("mouseleave", onLeave);
  cv.addEventListener("click", onClick);
  document.addEventListener("visibilitychange", onVis);
  ro.observe(cv);
  renderStrip();
  raf = requestAnimationFrame(paint);
  return {
    setMode: m => { mode = m; renderStrip(); paint(performance.now(), true); },
    stop: () => {
      alive = false; cancelAnimationFrame(raf); ro.disconnect();
      cv.removeEventListener("mousemove", onMove); cv.removeEventListener("mouseleave", onLeave);
      cv.removeEventListener("click", onClick); document.removeEventListener("visibilitychange", onVis);
    },
  };
}

// Single-bot detail section for one mode ("live" or "backtest"), kept strictly separate.
function arenaBotSection(arena, bot, mode) {
  const sec = bot[mode], s = sec?.summary || {}, active = arenaHasPos(sec);
  const isBt = mode === "backtest";
  const randSec = (arena.bots || []).find(b => b.id === "random")?.[mode];
  const randRet = arenaHasPos(randSec) && isFinite(randSec.summary.return) ? randSec.summary.return : null;
  const ret = active && isFinite(s.return) ? s.return : null;
  const vsSpy = ret != null && isFinite(s.spy_return) ? ret - s.spy_return : null;
  const vsRand = ret != null && randRet != null ? ret - randRet : null;
  const dd = active && isFinite(s.drawdown?.drawdown) ? s.drawdown.drawdown : null;
  const chartId = "arenaBotChart_" + mode;
  // Map trade id -> open row so closed rows can still link back to their source finding if present.
  const trades = sec?.trades || [];
  const openById = Object.fromEntries(trades.filter(t => t.kind === "open" && t.id).map(t => [t.id, t]));
  const posRows = trades.map(t => {
    const ref = t.kind === "close" ? openById[t.id] : null;
    const findingText = t.text || "";
    const reason = t.kind === "skipped" ? (t.skip || t.why || "") : (t.why || "");
    const link = t.link || ref?.link || "";
    const action = t.kind === "open" ? "simulated position opened" : t.kind === "close" ? "simulated position closed" : "skipped";
    const tkHtml = coBy[t.ticker] ? `<a href="#company/${esc(t.ticker)}">${esc(t.ticker)}</a>` : esc(t.ticker || "–");
    const pnlHtml = t.pnl != null && isFinite(t.pnl) ? (t.pnl >= 0 ? "+" : "−") + "$" + Math.abs(t.pnl).toFixed(0) : "–";
    return `<tr>
      <td>${esc(t.day || "–")}</td>
      <td>${action}</td>
      <td class="tk">${tkHtml}</td>
      <td class="n">${t.shares != null && isFinite(t.shares) ? t.shares : "–"}</td>
      <td class="n">${t.price != null && isFinite(t.price) ? "$" + t.price.toFixed(2) : "–"}</td>
      <td class="n ${t.pnl != null && isFinite(t.pnl) ? dirc(t.pnl) : ""}">${pnlHtml}</td>
      <td class="why-col">${findingText ? `<span class="find-txt">${esc(findingText)}</span>` : ""}${reason ? `<span class="find-why">${esc(reason)}</span>` : ""}${link ? ` <a href="${esc(link)}" target="_blank" rel="noopener">source ↗</a>` : ""}</td>
    </tr>`;
  }).join("");
  const kfHtml = active
    ? `<div class="kf">
        <div><span>Simulated equity</span>${arenaNum(s.equity, v => "$" + Math.round(v).toLocaleString("en-US"))}</div>
        <div><span>Simulated return</span><b class="${ret != null ? dirc(ret) : ""}">${ret != null ? pct(ret) : "–"}</b></div>
        <div><span>Against SPY</span><strong class="${vsSpy != null ? dirc(vsSpy) : ""}">${vsSpy != null ? pct(vsSpy) : "–"}</strong></div>
        <div><span>Against Random</span><strong class="${vsRand != null ? dirc(vsRand) : ""}">${vsRand != null ? pct(vsRand) : "–"}</strong></div>
        <div><span>Sharpe (0% rate)</span>${arenaNum(s.sharpe, v => v.toFixed(2))}</div>
        <div><span>Deepest fall</span>${dd != null ? pct(dd) + (s.drawdown?.peak && s.drawdown?.trough ? ` <em class="note">(${esc(s.drawdown.peak)} to ${esc(s.drawdown.trough)})</em>` : "") : "–"}</div>
        <div><span>Positions opened / closed</span>${s.opened} / ${s.closed ?? 0}${s.closed ? ` (${s.won ?? 0} gained)` : ""}</div>
        <div><span>Window</span>${s.first && s.last ? `${esc(s.first)} to ${esc(s.last)}` : "–"}</div>
      </div>`
    : `<div class="kf">
        <div><span>Simulated equity</span>–</div><div><span>Simulated return</span>–</div>
        <div><span>Against SPY</span>–</div><div><span>Against Random</span>–</div>
        <div><span>Sharpe (0% rate)</span>–</div><div><span>Deepest fall</span>–</div>
        <div><span>Positions opened</span>–</div><div><span>Status</span>no simulated positions yet</div>
      </div>`;
  const hasCurve = arenaSlice(arena, mode, [bot]).days.length >= 2;
  const st = arenaStyle(bot.id);
  const botLeg = `<div class="arena-legend"><span class="arena-leg-ref">${arenaSwatch(st.color, st.dash)}<span>${esc(bot.name)}</span></span><span class="arena-leg-ref">${arenaSwatch("var(--spy)", "5 4")}<span>SPY (index)</span></span></div>`;
  return `<div class="block">
    <div class="section-head"><h3 class="display d2">${isBt ? "Backtest (past data)" : "Live simulated"}</h3><span class="${isBt ? "sim bt" : "sim"}">${isBt ? "Backtest (simulated, past data)" : "Live (simulated)"}</span></div>
    ${isBt ? ARENA_SURV : ""}
    ${kfHtml}
    ${hasCurve ? `<div class="block"><h3>The bot's simulated equity against SPY (from $100k)</h3>${botLeg}<div class="chart-host" id="${chartId}"></div></div>`
      : missing(isBt ? "Not enough backtest days saved yet to draw the equity curve." : "Not enough live trading days yet to draw the equity curve.")}
    <div class="block"><h3>The bot's simulated positions <span class="note">${trades.length ? `newest ${trades.length} logged events` : ""}</span></h3>
      ${trades.length
        ? `<div class="arena-table-wrap"><table class="arena-trades"><thead><tr><th>Day</th><th>What</th><th>Company</th><th class="n">Shares</th><th class="n">Price</th><th class="n">Result</th><th>Finding and reason</th></tr></thead><tbody>${posRows}</tbody></table></div>`
        : missing("No simulated positions yet.")}
    </div>
  </div>`;
}

function arenaBotPage(arena, botId) {
  const bot = (arena.bots || []).find(b => b.id === botId);
  if (!bot) {
    return { title: "Arena", html: arenaBanner() + `<a class="arena-back" href="#research/live/arena">← All bots in the Arena</a>` + missing("No simulated bot by that name.") };
  }
  const st = arenaStyle(bot.id);
  const writtenLine = bot.written
    ? (bot.results_seen ? `Written ${bot.written} (updated after earlier results were seen).` : `Written ${bot.written}, before any results were seen.`)
    : (bot.results_seen ? "Updated after earlier results were seen." : "Written before any results were seen.");
  const rulesHtml = (bot.rules || []).length
    ? `<ul class="arena-rules">${bot.rules.map(r => `<li>${esc(r)}</li>`).join("")}</ul>`
    : missing("No written rules saved.");
  const html = arenaBanner()
    + `<a class="arena-back" href="#research/live/arena">← All bots in the Arena</a>`
    + `<div class="arena-bot-head"><h2><span class="arena-dot" style="background:${st.color};margin-right:10px;vertical-align:3px"></span>${esc(bot.name)}</h2><span class="arena-kind">${esc(bot.kind)}</span></div>`
    + `<p class="lede" style="margin-top:0">${esc(bot.blurb)}</p>`
    + `<div class="arena-rules-box"><h3>Written rules</h3>${rulesHtml}<p class="arena-written">${esc(writtenLine)}</p></div>`
    + arenaBotSection(arena, bot, "live")
    + arenaBotSection(arena, bot, "backtest")
    + `<p class="legal">Simulated: fake money, no real orders, ever. Past results don't say what comes next. Says what happened. Not investment advice.</p>`;
  return {
    title: `Arena · ${bot.name}`,
    html,
    after: () => {
      const spyColor = getComputedStyle(root).getPropertyValue("--spy").trim() || "#8d9396";
      ["live", "backtest"].forEach(mode => {
        const host = $("#arenaBotChart_" + mode);
        if (!host) return;
        const slice = arenaSlice(arena, mode, [bot]);
        if (slice.days.length < 2) return;
        const series = [...slice.botSeries];
        if (slice.spyEq) series.push({ name: "SPY (index)", values: slice.spyEq, cls: "spy", color: spyColor, dash: "5 4", width: 1.6 });
        lineChart(host, { dates: slice.days, series, money: true, yRight: false, height: 260,
          label: `${bot.name} ${mode} simulated equity against SPY from $100k` });
      });
    },
  };
}

page("sim/arena", "research", botId => {
  if (!PRIVATE) {
    return { title: "Arena", html: head(crumbOf("research", "Arena"), "Bot Arena", "") + privateOnly("The simulated Bot Arena uses licensed prices and stays on the private copy.") };
  }
  const A = D.arena;
  if (!A || !(A.bots || []).length) {
    return { title: "Arena", html: head(crumbOf("research", "Arena"), "Bot Arena", "") + arenaBanner() + missing("No Bot Arena results saved yet. Run <code>python3 -m paper --arena</code> to run the simulated backtests.") };
  }
  if (botId) return arenaBotPage(A, botId);

  const anyLivePos = A.bots.some(b => arenaHasPos(b.live));
  const initWebMode = anyLivePos ? "live" : "backtest";
  const html = head(crumbOf("research", "Arena"), "Bot Arena", "Seven simulated bots on the same paper engine and fake $100,000, measured against SPY and a random bot. Click any bot to read its written rules and simulated positions.")
    + arenaBanner()
    + `<section class="arena-web-stage" aria-label="Bot Arena web">
        <div class="arena-web-bar">
          <div class="arena-web-bar-l"><strong>Bots on the web</strong><span id="arenaWebTag" class="${initWebMode === "live" ? "sim" : "sim bt"}">${initWebMode === "live" ? "Live (simulated)" : "Backtest (simulated, past data)"}</span><span>Each marker lights the ticker of that bot's newest simulated position</span></div>
          <div class="seg" id="arenaWebMode" role="group" aria-label="Web scene mode">
            <button type="button" data-m="backtest" aria-pressed="${initWebMode === "backtest"}">Backtest</button>
            <button type="button" data-m="live" aria-pressed="${initWebMode === "live"}">Live</button>
          </div>
        </div>
        <div class="arena-web-wrap"><canvas id="arenaWebCv" aria-label="Each simulated bot on its spoke, lighting its newest simulated position"></canvas><div class="tip web-tip" id="arenaWebTip" hidden></div></div>
        <div class="arena-web-strip" id="arenaWebStrip"></div>
      </section>`
    + `<div class="section-head"><h2 class="display d2">Live simulated</h2><span class="sim">Live (simulated)</span></div>`
    + `<p class="note">Each bot starts from its launch day and acts only on findings and closes public after that day. Kept apart from backtests.</p>`
    + arenaLeaderboard(A, "live")
    + `<div class="block"><h3>Live equity curves (from $100k, SPY dashed)</h3><div class="arena-legend" id="arenaLiveLeg"></div><div class="chart-host" id="arenaLiveChart"></div></div>`
    + `<div class="section-head"><h2 class="display d2">Backtest (past data)</h2><span class="sim bt">Backtest (simulated, past data)</span></div>`
    + ARENA_SURV
    + arenaLeaderboard(A, "backtest")
    + `<div class="block"><h3>Backtest equity curves (from $100k, SPY dashed)</h3><p class="note">Click any bot in the legend to highlight its curve against SPY; click again to show all.</p><div class="arena-legend" id="arenaBtLeg"></div><div class="chart-host" id="arenaBtChart"></div></div>`
    + `<p class="src">All bots share one simulated engine (paper/engine.py), $100,000 fake starting cash, next-open fills after public_at, and 0.1% fill costs each way. SPY is total return (dividends included).${A.made ? ` Updated ${fmt.day(A.made.slice(0, 10))} ${A.made.slice(0, 4)}.` : ""}</p>`
    + `<p class="legal">Simulated: fake money, no real orders, ever. Past results don't say what comes next. Says what happened. Not investment advice.</p>`;

  let webCtrl = null;
  return {
    title: "Arena",
    html,
    stop: () => webCtrl?.stop(),
    after: () => {
      arenaMountRace("arenaLiveChart", "arenaLiveLeg", A, "live");
      arenaMountRace("arenaBtChart", "arenaBtLeg", A, "backtest");
      webCtrl = arenaMountWeb($("#arenaWebCv"), $("#arenaWebTip"), $("#arenaWebStrip"), A, initWebMode);
      $("#arenaWebMode")?.addEventListener("click", e => {
        const btn = e.target.closest("button[data-m]"); if (!btn) return;
        const m = btn.dataset.m;
        $$("#arenaWebMode button").forEach(b => b.setAttribute("aria-pressed", String(b === btn)));
        const tag = $("#arenaWebTag");
        if (tag) {
          tag.className = m === "live" ? "sim" : "sim bt";
          tag.textContent = m === "live" ? "Live (simulated)" : "Backtest (simulated, past data)";
        }
        webCtrl?.setMode(m);
      });
    },
  };
});

// PRIVATE END
// ===================== Crawler =====================
function mountCortex() {
  const cv = $("#cortexCv"), ro = $("#cortexReadout"), sel = $("#cortexTicker"), insp = $("#cortexInsp");
  if (!cv) return () => {};
  let focusTicker = "", selectedIn = null, hover = null, raf = 0, alive = true, nodes = [];

  const srcs = (D.sources || []).slice(0, 9).map((s, i) => ({
    side: "in", idx: i, name: s.name.replace(/^SEC /, "SEC "), status: s.status || "ok",
    count: s.count || 0, note: s.note || "",
    detail: `${s.status || "ok"}${s.count ? " · " + Number(s.count).toLocaleString() + " saved" : ""}${s.note ? " · " + s.note : ""}`,
    go: "#data"
  }));

  const tickerFindings = t => t ? D.findings.filter(f => f.t === t) : D.findings;
  const buildOuts = () => {
    const fs = tickerFindings(focusTicker), hi = fs.filter(f => f.s === "high").length;
    const conv = fs.filter(f => f.rule === "convergence").length;
    const coLink = focusTicker ? `#company/${focusTicker}` : "#companies";
    return [
      { side: "out", name: "Findings", detail: `${fs.length} findings (${hi} high strength)${focusTicker ? " for " + focusTicker : ""}`, go: focusTicker ? `#company/${focusTicker}/findings` : "#library" },
      { side: "out", name: "Convergence", detail: `${conv} multi-source alignments`, go: focusTicker ? `#company/${focusTicker}` : "#today" },
      { side: "out", name: focusTicker ? `${focusTicker} Hub` : "Companies", detail: focusTicker ? `Open ${focusTicker} full research workspace` : `${D.cos.length} workspaces across ${D.sectors.length} sectors`, go: coLink },
      ...(PRIVATE ? [{ side: "out", name: "Event study", detail: "Historical post-filing excess return windows", go: "#study" }] : []),
      { side: "out", name: "Ask Argus", detail: focusTicker ? `Query ${focusTicker} in plain English` : "Plain-English query interface over saved data", go: focusTicker ? `#ask/${encodeURIComponent(focusTicker)}` : "#ask" },
      ...(PRIVATE ? [{ side: "out", name: "Paper sim", detail: "Simulated strategy positions and weekly log", go: "#sim/paper" }] : []),
    ];
  };

  const defaultMsg = () => {
    const fs = tickerFindings(focusTicker), hi = fs.filter(f => f.s === "high").length;
    const scope = focusTicker ? `TRACE: ${focusTicker}` : `${srcs.filter(s => s.status === "ok" || s.status === "live").length}/${srcs.length} FEEDS ONLINE`;
    return `<span><strong>ARGUS CORTEX</strong> · ${focusTicker ? `Tracing <strong>${esc(focusTicker)}</strong>: ` : ""}${Number(fs.length).toLocaleString()} findings (${hi} high). Click any left source to inspect inline, or any right output to open.</span><span class="mono">${scope}</span>`;
  };

  const renderInspector = () => {
    if (!insp) return;
    if (selectedIn) {
      insp.hidden = false;
      insp.innerHTML = `<div class="cortex-inspector-h"><strong>${esc(selectedIn.name)} · Ingestion Feed</strong><a href="#data">Open Data Hub →</a></div>
        <ul class="cortex-inspector-list">
          <li><span>Status</span><span class="tag">${esc(selectedIn.status.toUpperCase())}</span></li>
          <li><span>Saved records</span><span class="mono">${selectedIn.count ? Number(selectedIn.count).toLocaleString() : "live / metadata"}</span></li>
          ${selectedIn.note ? `<li><span>Telemetry note</span><span>${esc(selectedIn.note)}</span></li>` : ""}
        </ul>`;
      return;
    }
    if (focusTicker) {
      const fs = tickerFindings(focusTicker).slice(0, 4);
      insp.hidden = false;
      insp.innerHTML = `<div class="cortex-inspector-h"><strong>${esc(focusTicker)} · Cortex Signal Trace (${tickerFindings(focusTicker).length} findings)</strong><a href="#company/${esc(focusTicker)}">Open ${esc(focusTicker)} Workspace →</a></div>
        <ul class="cortex-inspector-list">${fs.length ? fs.map(f => `<li><span>${esc(f.x || f.r)}</span><span class="tag">${esc((f.s || "").toUpperCase())} · ${esc(f.d || "")}</span></li>`).join("") : "<li><span>No active findings for this company.</span><span class='tag'>QUIET</span></li>"}</ul>`;
      return;
    }
    insp.hidden = true;
  };

  if (ro) ro.innerHTML = defaultMsg();

  const layout = (W, H) => {
    const cx = W / 2, cy = H / 2, padX = Math.max(96, W * 0.14), padY = 34;
    const outs = buildOuts();
    const inN = srcs.map((s, i) => ({ ...s, x: padX, y: padY + (H - padY * 2) * (srcs.length > 1 ? i / (srcs.length - 1) : 0.5) }));
    const outN = outs.map((o, i) => ({ ...o, x: W - padX, y: padY + (H - padY * 2) * (outs.length > 1 ? i / (outs.length - 1) : 0.5) }));
    return { cx, cy, inN, outN, all: [...inN, ...outN] };
  };

  const paint = now => {
    raf = 0; if (!alive) return;
    const { c, W, H } = Web.fit(cv), still = Web.reduce(), t = (now || 0) * 0.00045;
    const { cx, cy, inN, outN, all } = layout(W, H);
    nodes = all;
    const font = getComputedStyle(root).getPropertyValue("--font");
    const mono = getComputedStyle(root).getPropertyValue("--mono");

    const drawPath = (ax, ay, bx, by, active, col, phase) => {
      const mx = (ax + bx) / 2;
      c.beginPath(); c.moveTo(ax, ay); c.bezierCurveTo(mx, ay, mx, by, bx, by);
      c.strokeStyle = active ? `rgb(${col} / .88)` : `rgb(${col} / .22)`;
      c.lineWidth = active ? 2 : 1;
      c.stroke();
      if (!still) {
        const u = (t + phase) % 1, inv = 1 - u;
        const px = inv ** 3 * ax + 3 * inv ** 2 * u * mx + 3 * inv * u ** 2 * mx + u ** 3 * bx;
        const py = inv ** 3 * ay + 3 * inv ** 2 * u * ay + 3 * inv * u ** 2 * by + u ** 3 * by;
        c.fillStyle = `rgb(${col} / ${active ? 1 : .75})`;
        c.beginPath(); c.arc(px, py, active ? 3.2 : 2.1, 0, Math.PI * 2); c.fill();
      }
    };

    inN.forEach((n, i) => {
      const active = hover === n || selectedIn?.name === n.name, ok = n.status === "ok" || n.status === "live";
      const col = ok ? "56 189 248" : "251 191 36";
      drawPath(n.x, n.y, cx - 38, cy, active, col, i * 0.13);
    });
    outN.forEach((n, i) => {
      const active = hover === n || Boolean(focusTicker && i < 3);
      drawPath(cx + 38, cy, n.x, n.y, active, "0 229 176", 0.5 + i * 0.16);
    });

    const pulse = still ? 0 : Math.sin(t * 4) * 2.5;
    c.save(); c.translate(cx, cy);
    c.strokeStyle = "rgb(37 46 59 / .9)"; c.lineWidth = 1.2; c.setLineDash([4, 4]);
    c.beginPath(); c.arc(0, 0, 52 + pulse * 0.4, 0, Math.PI * 2); c.stroke();
    c.setLineDash([]);
    c.fillStyle = "#10151d"; c.strokeStyle = "#f1f5f9"; c.lineWidth = 2;
    c.beginPath();
    c.moveTo(-36, 0); c.bezierCurveTo(-18, -24, 18, -24, 36, 0); c.bezierCurveTo(18, 24, -18, 24, -36, 0);
    c.closePath(); c.fill(); c.stroke();
    c.strokeStyle = "#00e5b0"; c.lineWidth = 2.2;
    c.beginPath(); c.arc(0, 0, 12.5, 0, Math.PI * 2); c.stroke();
    c.fillStyle = "#00e5b0";
    c.beginPath(); c.arc(0, 0, 4.8, 0, Math.PI * 2); c.fill();
    c.fillStyle = "#38bdf8";
    c.beginPath(); c.arc(-36, 0, 2.8, 0, Math.PI * 2); c.arc(36, 0, 2.8, 0, Math.PI * 2); c.fill();
    c.fillStyle = focusTicker ? "#00e5b0" : "#94a3b8"; c.font = `600 10px ${mono}`; c.textAlign = "center";
    c.fillText(focusTicker ? `CORTEX · ${focusTicker}` : "ARGUS CORTEX", 0, 70);
    c.restore();

    all.forEach(n => {
      const active = hover === n || selectedIn?.name === n.name, isIn = n.side === "in";
      const ok = !isIn || n.status === "ok" || n.status === "live";
      const fill = isIn ? (ok ? "#38bdf8" : "#fbbf24") : "#00e5b0";
      c.fillStyle = active ? "#f1f5f9" : fill;
      c.beginPath(); c.arc(n.x, n.y, active ? 5.5 : 4, 0, Math.PI * 2); c.fill();
      c.fillStyle = active ? "#f1f5f9" : "#cbd5e1";
      c.font = `${active ? 600 : 500} 12px ${font}`;
      c.textAlign = isIn ? "right" : "left";
      c.fillText(n.name, isIn ? n.x - 10 : n.x + 10, n.y + 4);
    });

    if (!still && alive && !document.hidden) raf = requestAnimationFrame(paint);
  };

  const hitAt = ev => {
    const r = cv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
    return nodes.find(n => Math.hypot(n.x - x, n.y - y) < 24) || null;
  };
  const onMove = ev => {
    const h = hitAt(ev);
    if (h !== hover) {
      hover = h;
      if (ro) ro.innerHTML = h ? `<span><strong>${esc(h.name)}</strong> · ${esc(h.detail)}</span><span class="mono">${h.side === "in" ? "CLICK TO INSPECT" : "CLICK TO OPEN →"}</span>` : defaultMsg();
      if (Web.reduce()) paint(0);
    }
  };
  const onClick = ev => {
    const h = hitAt(ev);
    if (!h) return;
    if (h.side === "in") {
      selectedIn = selectedIn?.name === h.name ? null : h;
      renderInspector();
      if (Web.reduce()) paint(0);
    } else if (h.go) {
      location.hash = h.go;
    }
  };
  const onSelect = () => {
    focusTicker = sel.value;
    selectedIn = null;
    if (ro) ro.innerHTML = defaultMsg();
    renderInspector();
    if (Web.reduce()) paint(0);
  };
  const onResize = () => { if (!raf) paint(performance.now()); };
  cv.addEventListener("mousemove", onMove);
  cv.addEventListener("mouseleave", () => { hover = null; if (ro) ro.innerHTML = defaultMsg(); });
  cv.addEventListener("click", onClick);
  if (sel) sel.addEventListener("change", onSelect);
  addEventListener("resize", onResize);
  paint(performance.now());
  return () => { alive = false; cancelAnimationFrame(raf); cv.removeEventListener("mousemove", onMove); cv.removeEventListener("click", onClick); if (sel) sel.removeEventListener("change", onSelect); removeEventListener("resize", onResize); };
}

page("crawler", "crawler", () => {
  let stop = () => {};
  const docsRead = D.web?.rows?.length || 0;
  const sortedCos = [...D.cos].sort((a, b) => (b.top === "high") - (a.top === "high") || b.n - a.n || a.t.localeCompare(b.t));
  const opts = `<option value="">All ${D.cos.length} companies</option>` + sortedCos.map(c => `<option value="${esc(c.t)}">${esc(c.t)}${c.n ? ` (${c.n})` : ""}</option>`).join("");
  const html = head("Cortex", "Argus Cortex", "Every official data stream feeds into Argus Cortex, where filings are parsed, verified against SEC data, and evaluated into findings.")
    + `<section class="cortex-stage" aria-label="Argus Cortex neural pipeline">
         <div class="cortex-bar">
           <span><b>ARGUS CORTEX</b> · LIVE INTELLIGENCE PIPELINE</span>
           <span class="cortex-bar-right"><label for="cortexTicker" class="sr-only">Trace company</label><select id="cortexTicker" class="cortex-select" aria-label="Trace a company through Argus Cortex">${opts}</select><span>${okSources} / ${(D.sources || []).length} ONLINE</span></span>
         </div>
         <div class="cortex-canvas-wrap"><canvas id="cortexCv"></canvas></div>
         <div class="cortex-readout" id="cortexReadout"></div>
         <div class="cortex-inspector" id="cortexInsp" hidden></div>
       </section>
       <div class="cortex-grid">
         <div class="cortex-card"><div class="k">01 · Ingestion</div><div class="v">${Number((D.sources || []).length).toLocaleString()}</div><div class="s">${okSources} official feeds answered on the last check.</div></div>
         <div class="cortex-card"><div class="k">02 · Recent Filings</div><div class="v">${Number(docsRead).toLocaleString()}</div><div class="s">Filings scanned in the last ${D.web?.days || 30} days across ${D.cos.length} companies.</div></div>
         <div class="cortex-card"><div class="k">03 · Signals Flagged</div><div class="v">${Number(counts.all).toLocaleString()}</div><div class="s">${counts.high} high-strength findings with verified source links.</div></div>
         <div class="cortex-card"><div class="k">04 · Convergence</div><div class="v">${Number(D.findings.filter(f => f.rule === "convergence").length).toLocaleString()}</div><div class="s">Independent source types aligning on the same company.</div></div>
       </div>
       <section class="cortex-feed" aria-label="Cortex live signal stream">
         <div class="cortex-feed-h"><b>Cortex Signal Stream</b><div class="cortex-feed-pills" id="cortexFeedPills"><button type="button" data-f="all" aria-pressed="true">All</button><button type="button" data-f="high" aria-pressed="false">High</button><button type="button" data-f="insider" aria-pressed="false">Insiders</button><button type="button" data-f="filing" aria-pressed="false">Filing Text</button></div></div>
         <ul class="cortex-feed-list" id="cortexFeedList"></ul>
       </section>`;
  const mountFeed = () => {
    const ul = $("#cortexFeedList"), pills = $("#cortexFeedPills");
    if (!ul) return;
    const sorted = [...D.findings].sort((a, b) => String(b.d || "").localeCompare(String(a.d || "")));
    const draw = mode => {
      const list = sorted.filter(f => mode === "all" ? true : mode === "high" ? f.s === "high" : mode === "insider" ? /sale|buy|insider/.test(f.r) : /red_flag|risk_factor/.test(f.r)).slice(0, 30);
      ul.innerHTML = list.length ? list.map(f => `<li><span class="cf-d">${esc(f.d || "")}</span><a href="#company/${esc(f.t)}">${esc(f.t)}</a><span>${esc(f.x || f.r)}</span><span class="cf-s ${esc(f.s || "")}">${esc(f.s || "")}</span></li>`).join("") : "<li><span class='cf-d'>—</span><span></span><span>No matching signals.</span><span></span></li>";
    };
    draw("all");
    if (pills) pills.addEventListener("click", ev => {
      const b = ev.target.closest("button"); if (!b) return;
      pills.querySelectorAll("button").forEach(x => x.setAttribute("aria-pressed", x === b));
      draw(b.dataset.f);
    });
  };
  return { title: "Argus Cortex", html, after: () => later(() => { stop = mountCortex(); mountFeed(); }), stop: () => stop() };
}, ["crawl", "read", "filings"]);

// ===================== Methodology =====================
page("method", "about", () => ({ title: "Methodology", html: head("About / Methodology", "Methodology", "How each figure is made, what's held back and why.") + `<div class="memo">
  <h4>Findings</h4><p>Written rules run on saved SEC filings and outside data. Every finding has the company, the date, one plain sentence, the actual numbers, a source link, and a strength (low, medium, high) with the rule that set it. A rule that fires for more than 30% of the companies it could check ranks one level lower.</p>
  <h4>When a finding was public</h4><p>A finding's date is the event (a trade, a quarter end). Its <i>public_at</i> is the end of the filing day of the newest filing behind it, or the SEC's acceptance time if later. Anything acting on a finding starts at the first market open on the next trading day (timing.py).</p>
  <h4>Prices and stats</h4><p>Five years of licensed daily prices, then each day's close. Returns are total returns from the raw close plus dividends and splits. Volatility, beta against SPY, correlation, deepest fall and Sharpe are in docs/quant-math.md with a five-day example you can check by hand. Private copy only.</p>
  <h4>Event study</h4><p>Rules frozen before any result (docs/event-study-rules.md). Insider and accounting rules are replayed on the past point in time; returns are measured against SPY over 1, 5 and 20 trading days from the first open after a finding was public. Under 30 events: "sample too small".</p>
  <h4>Simulated paper trading</h4><p>Fake money only, no brokerage, no real orders, ever. Written rules in paper/strategy.py; live paper and the backtest are kept apart.</p>
  <h4>News</h4><p>Titles and links only, never article text. Copies of one story count once. An 8-K "with no news" is said only when the news source's coverage of those days is known to be complete.</p>
  <h4>Held back</h4><p>FINRA data, licensed prices and headlines, FRED numbers, predictions and paper trading never reach the public copy. FRED numbers are never saved at all.</p></div>
  <p class="legal">Says what happened, never why or what to do. Not investment advice.</p>` }));

// ===================== search palette and keys =====================
function palette() {
  const PAGES_LIST = { Home: "#home", Workspace: "#ws", Cortex: "#crawler", "Argus Cortex": "#crawler", Today: "#today", Dashboards: "#dashboards", Calendar: "#calendar", Companies: "#companies", Compare: "#compare", "Findings library": "#library", "Ask Argus": "#ask", Workflows: "#workflows", Power: "#data/power", "Bond price": "#lab/bond", Duration: "#lab/bond", "Yield to maturity": "#lab/ytm", "Options payoff": "#lab/payoff", FX: "#fx", "Exchange rates": "#fx", Currencies: "#fx", Positioning: "#data/positioning", "Commitments of Traders": "#data/positioning", "Futures positions": "#data/positioning", "Fed and rates": "#fed", "Yield curve": "#fed", "Treasury yields": "#fed", "Central banks": "#fed", "Electricity demand": "#data/power", Attention: "#data/attention", "Wikipedia views": "#data/attention", Games: "#games", "Higher or lower": "#games/hl", "Name the filing": "#games/name", "Before and after each report": "#workflows/reports", "Sector outliers this quarter": "#workflows/outliers", "Chart of the day": "#chart", "Filing reader": "#reader", "Insider history": "#insiders",
    Sources: "#sources", Coverage: "#coverage", Filings: "#filings", Calculators: "#lab", "Options pricer": "#lab/options", "Discounted cash flow": "#lab/dcf", Crawler: "#crawler", Methodology: "#method", ...(PRIVATE ? { "Daily note": "#notes", "Past-data research": "#research/past", Backtest: "#research/past/backtest", "Event study": "#research/past/study", Replay: "#research/past/replay", "Efficient frontier": "#lab/frontier", "Risk and correlation": "#lab/risk", "Drawdown and volatility": "#lab/drawdown", "Position size": "#lab/size", "Compare from 100": "#lab/compare", Prices: "#data/prices", "Live simulated": "#research/live", "Paper account": "#research/live/paper", Predictions: "#research/live/predictions",
      // PRIVATE BEGIN
      "Bot Arena": "#research/live/arena"
      // PRIVATE END
    } : {}) };
  const ITEMS = [...Object.entries(PAGES_LIST).map(([l, h]) => ({ g: "Pages", label: l, right: "", go: h })),
    ...D.cos.map(c => ({ g: "Companies", label: c.name, right: c.t, go: "#company/" + c.t })),
    ...D.findings.map(f => ({ g: "Findings", label: f.text.slice(0, 110), right: f.t, go: "#company/" + f.t + "/findings" }))];
  let sel = 0, shown = [];
  const draw = () => { const qv = $("#palIn").value.trim().toLowerCase();
    const m = ITEMS.filter(it => !qv || (it.label + " " + it.right).toLowerCase().includes(qv)); shown = [];
    if (qv.includes(" ")) shown.push({ g: "Ask Argus", label: $("#palIn").value.trim(), right: "↵", go: "#ask/" + encodeURIComponent($("#palIn").value.trim()) });
    ["Pages", "Companies", "Findings"].forEach(g => shown.push(...m.filter(it => it.g === g).slice(0, qv ? 8 : 4)));
    sel = Math.max(0, Math.min(sel, shown.length - 1)); let last = "";
    $("#palList").innerHTML = shown.map((it, i) => { const h = it.g !== last ? `<li class="g">${it.g}</li>` : ""; last = it.g;
      return h + `<li class="r" role="option" data-i="${i}" aria-selected="${i === sel}">${esc(it.label)}<span>${esc(it.right)}</span></li>`; }).join("") || `<li class="g">Nothing matches. Try a ticker.</li>`; };
  const open = on => { $("#pal").hidden = !on; if (on) { $("#palIn").value = ""; sel = 0; draw(); $("#palIn").focus(); } };
  $("#openPal").addEventListener("click", () => open(true));
  $("#pal").addEventListener("click", e => { const li = e.target.closest("li.r"); if (li) { location.hash = shown[+li.dataset.i].go; open(false); } else if (e.target.id === "pal") open(false); });
  $("#palIn").addEventListener("input", () => { sel = 0; draw(); });
  addEventListener("keydown", e => {
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); open($("#pal").hidden); return; }
    if ($("#pal").hidden) return;
    if (e.key === "Escape") open(false);
    else if (e.key === "ArrowDown") { e.preventDefault(); sel = Math.min(sel + 1, shown.length - 1); draw(); }
    else if (e.key === "ArrowUp") { e.preventDefault(); sel = Math.max(sel - 1, 0); draw(); }
    else if (e.key === "Enter" && shown[sel]) { location.hash = shown[sel].go; open(false); } });
}
// the site's own keys, taken before the older handlers (which used 1-9 for the old tabs); KEYS is checked by a test.
// Company stepping (↑/↓ and j/k) is owned solely by workspace.py's document keydown listener so a key press never steps twice.
const KEYS = { "1": "#markets", "2": "#research", "3": "#data", "4": "#tools", "5": "#crawler", h: "#home" };
addEventListener("keydown", e => {
  const typing = e.target.closest && e.target.closest("input, textarea, select, [contenteditable]");
  if (typing || e.metaKey || e.ctrlKey || e.altKey || !$("#pal").hidden) return;
  if (KEYS[e.key]) { e.preventDefault(); e.stopImmediatePropagation(); location.hash = KEYS[e.key]; }
}, true);

// ===================== start =====================
if (!PRIVATE) $$("[data-private]").forEach(el => { el.hidden = true; });
const sky = $("#sky"); Web.sky(sky); addEventListener("resize", () => Web.sky(sky));
const twinkles = Web.twinkle($("#twinkle"));   // the breathing stars; Settings → motion off clears them
document.addEventListener("click", () => setTimeout(twinkles.go, 0));   // a settings change restarts them if motion came back on
palette();
addEventListener("hashchange", route); route();
// an address like #findings is also an old section's id, and the browser jumps to it once the page has loaded: back to the top
if ("scrollRestoration" in history) history.scrollRestoration = "manual";
addEventListener("load", () => { if (!current?.keepScroll) scrollTo(0, 0); });
})();
