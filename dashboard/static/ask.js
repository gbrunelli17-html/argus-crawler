/* dashboard/static/ask.js: "Ask the crawler". It turns a question typed in plain words into a filter, using written
   rules only (no AI, nothing leaves the page). It never guesses silently: every part it understood comes back as a
   chip ("sector = Banks"), and every word it didn't is listed as ignored. tests/test_ask.py runs it in node.

   Ask.parse(text, ctx) -> { f: filter, chips: [[kind, label]], ignored: [words] }
     ctx: { today: "YYYY-MM-DD", cos: [{t, name, sector}], sectors: [names], rules: [{rule, title, kind}] }
   Ask.run(f, data) -> { findings, trades }   data: { findings: D.findings, trades: D.trades, cos } */
const Ask = (() => {
  // words that carry no filter ("show me the insider sales in banks"), left out of the ignored list
  const STOP = new Set("a an and any are all at by did do does find for from get give has have how i in is it list look me my of on or please show tell that the their them there these this those to was were what when where which who with any anything everything filings finding findings company companies stock stocks shares there's what's whats".split(" "));
  // other ways people name a sector
  const SECTOR_WORDS = { bank: "Banks", banks: "Banks", banking: "Banks", chip: "Chips & AI", chips: "Chips & AI", semiconductor: "Chips & AI", semiconductors: "Chips & AI", ai: "Chips & AI",
    tech: "Big tech", technology: "Big tech", oil: "Energy", gas: "Energy", energy: "Energy", health: "Healthcare", healthcare: "Healthcare", pharma: "Healthcare", drug: "Healthcare", drugs: "Healthcare",
    crypto: "Crypto & trading", bitcoin: "Crypto & trading", car: "Autos", cars: "Autos", auto: "Autos", autos: "Autos", defense: "Industrials & defense", defence: "Industrials & defense",
    industrial: "Industrials & defense", industrials: "Industrials & defense", telecom: "Telecom", telecoms: "Telecom", consumer: "Consumer", retail: "Consumer", finance: "Finance", financial: "Finance" };
  // words for kinds of finding: each points at the rules it means (only rules that exist are kept)
  const KIND_WORDS = [
    [/\b(insiders?|executives?|directors?|form 4|form4)\b/, ["large_sale", "first_buy", "planned_sale", "8k_near_insider_trades", "insider_cluster"], "insider trades", "trades"],
    [/\b(form 144|144s?|planned sales?)\b/, ["planned_sale"], "planned sales (Form 144)"],
    [/\bclusters?\b/, ["insider_cluster"], "buying clusters"],
    [/\b(13d|activists?)\b/, ["activist_stake"], "13D stakes"],
    [/\b(13g|stakes?|5% owners?|big owners?)\b/, ["stake_change", "activist_stake"], "5%+ owners"],
    [/\b(13f|funds?|institutions?)\b/, ["fund_count"], "funds holding (13F)"],
    [/\b(8-?k|8ks)\b/, ["8k_near_insider_trades", "8k_no_coverage"], "8-K filings"],
    [/\b(news|stor(y|ies)|press)\b/, ["8k_no_coverage"], "news"],
    [/\brisk factors?\b/, ["risk_factor_changes"], "risk factors"],
    [/\bred[- ]flags?\b/, ["red_flag"], "red-flag phrases"],
    [/\b(margins?)\b/, ["margins"], "margins"],
    [/\breceivables?\b/, ["receivables_vs_revenue"], "receivables"],
    [/\binventor(y|ies)\b/, ["inventory_vs_revenue"], "inventory"],
    [/\bdebt\b/, ["debt_vs_cash"], "debt"],
    [/\bimpairments?\b/, ["impairment"], "impairments"],
    [/\b(share counts?|buybacks?|dilution)\b/, ["share_count"], "share count"],
    [/\boutliers?\b/, ["sector_outlier", "market_extreme"], "outliers"],
    // the short-selling rules are found by their kind, so no FINRA name is written here (the public copy has none)
    [/\bshort(s|ing)?( selling| vol\w*)?\b/, "Short data", "short selling data"],
    [/\b(lined up|convergence|several sources)\b/, ["convergence"], "several sources lined up"],
    [/\b(accounting|financials?|quarterly numbers)\b/, "F", "financials"],
  ];
  const MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"];
  const mon = w => MONTHS.findIndex(m => m.startsWith(w.toLowerCase().slice(0, 3)) && w.length >= 3);
  const iso = d => d.toISOString().slice(0, 10);
  const day = s => new Date(s + "T12:00:00Z");
  const add = (s, n) => { const d = day(s); d.setUTCDate(d.getUTCDate() + n); return iso(d); };
  const monthName = m => MONTHS[m][0].toUpperCase() + MONTHS[m].slice(1, 3);
  const short = s => { const d = day(s); return `${monthName(d.getUTCMonth())} ${d.getUTCDate()}${d.getUTCFullYear() !== day(Ask._today).getUTCFullYear() ? ", " + d.getUTCFullYear() : ""}`; };

  // dates: the phrase, and the window [from, to] it means, both inclusive
  function dates(q, today) {
    const t = day(today), y = t.getUTCFullYear(), m = t.getUTCMonth();
    const first = (yy, mm) => iso(new Date(Date.UTC(yy, mm, 1, 12)));
    let r;
    if ((r = q.match(/\b(?:in the |over the |the )?(?:last|past) (\d+) (day|week|month)s?\b/))) {
      const n = +r[1], back = r[2] === "day" ? n : r[2] === "week" ? 7 * n : 30 * n;
      return { hit: r[0], from: add(today, -back + 1), to: today, label: `the last ${n} ${r[2]}${n === 1 ? "" : "s"}` };
    }
    if ((r = q.match(/\b(?:in the |over the |the )?(?:last|past) (day|week|month|year)\b/))) {
      const back = { day: 1, week: 7, month: 30, year: 365 }[r[1]];
      return { hit: r[0], from: add(today, -back + 1), to: today, label: `the last ${back} days` };
    }
    if ((r = q.match(/\btoday\b/))) return { hit: r[0], from: today, to: today, label: "today" };
    if ((r = q.match(/\byesterday\b/))) return { hit: r[0], from: add(today, -1), to: add(today, -1), label: "yesterday" };
    if ((r = q.match(/\bthis week\b/))) { const mon0 = add(today, -((t.getUTCDay() + 6) % 7)); return { hit: r[0], from: mon0, to: today, label: `since Monday ${short(mon0)}` }; }
    if ((r = q.match(/\bthis month\b/))) return { hit: r[0], from: first(y, m), to: today, label: `since ${short(first(y, m))}` };
    if ((r = q.match(/\blast month\b/))) { const a = first(m ? y : y - 1, (m + 11) % 12); return { hit: r[0], from: a, to: add(first(y, m), -1), label: `${monthName((m + 11) % 12)} (last month)` }; }
    if ((r = q.match(/\bthis quarter\b/))) { const a = first(y, m - m % 3); return { hit: r[0], from: a, to: today, label: `this quarter, since ${short(a)}` }; }
    if ((r = q.match(/\b(this year|year to date|ytd)\b/))) return { hit: r[0], from: first(y, 0), to: today, label: `since ${short(first(y, 0))}` };
    // "since 2026-11-01", "since Dec 1", "since 1 December", "since November"
    if ((r = q.match(/\b(?:since|after|from) (\d{4}-\d{2}-\d{2})\b/))) return { hit: r[0], from: r[1], to: today, label: `since ${short(r[1])}` };
    if ((r = q.match(/\b(?:since|after|from) ([a-z]{3,9})\.? (\d{1,2})(?:st|nd|rd|th)?\b/)) && mon(r[1]) >= 0) { const s = since(mon(r[1]), +r[2], today); return { hit: r[0], from: s, to: today, label: `since ${short(s)}` }; }
    if ((r = q.match(/\b(?:since|after|from) (\d{1,2})(?:st|nd|rd|th)? ([a-z]{3,9})\b/)) && mon(r[2]) >= 0) { const s = since(mon(r[2]), +r[1], today); return { hit: r[0], from: s, to: today, label: `since ${short(s)}` }; }
    if ((r = q.match(/\b(?:since|after|from) ([a-z]{3,9})\b/)) && mon(r[1]) >= 0) { const s = since(mon(r[1]), 1, today); return { hit: r[0], from: s, to: today, label: `since ${short(s)}` }; }
    // "in November": the most recent November that has started
    if ((r = q.match(/\b(?:in|during) ([a-z]{3,9})\b/)) && mon(r[1]) >= 0) { const s = since(mon(r[1]), 1, today), d = day(s);
      const end = add(iso(new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1, 12))), -1); return { hit: r[0], from: s, to: end < today ? end : today, label: `${monthName(mon(r[1]))} ${d.getUTCFullYear()}` }; }
    return null;
  }
  // the most recent date with that month and day that isn't after today
  const since = (mm, dd, today) => { const t = day(today); let yy = t.getUTCFullYear(); const cand = yy2 => iso(new Date(Date.UTC(yy2, mm, dd, 12)));
    return cand(yy) <= today ? cand(yy) : cand(yy - 1); };

  // money: "over $10M", "more than 500k", "under $2 million"
  function money(q) {
    const r = q.match(/\b(over|above|more than|greater than|at least|bigger than|larger than|under|below|less than|smaller than)\s*\$?\s*([\d.,]+)\s*(k|m|mm|mn|b|bn|thousand|million|billion)?\b/);
    if (!r) return null;
    const mult = { k: 1e3, thousand: 1e3, m: 1e6, mm: 1e6, mn: 1e6, million: 1e6, b: 1e9, bn: 1e9, billion: 1e9 }[r[3]] || 1;
    const v = parseFloat(r[2].replace(/,/g, "")) * mult;
    if (!isFinite(v)) return null;
    const over = /over|above|more|greater|least|bigger|larger/.test(r[1]);
    return { hit: r[0], v, over };
  }
  const usd = v => "$" + (v >= 1e9 ? +(v / 1e9).toFixed(2) + "B" : v >= 1e6 ? +(v / 1e6).toFixed(2) + "M" : v >= 1e3 ? +(v / 1e3).toFixed(1) + "K" : v);

  function parse(text, ctx) {
    Ask._today = ctx.today;
    let q = " " + String(text || "").toLowerCase().replace(/[?!,;]/g, " ").replace(/\s+/g, " ").trim() + " ";
    const f = { tickers: [], sectors: [], strength: [], rules: [], side: null, from: null, to: null, minUsd: null, maxUsd: null, trades: false };
    const chips = [];
    const eat = s => { q = q.replace(s, " "); };
    const have = new Set((ctx.rules || []).map(r => r.rule));

    const d = dates(q, ctx.today); if (d) { f.from = d.from; f.to = d.to; chips.push(["when", d.label]); eat(d.hit); }
    const m = money(q); if (m) { if (m.over) f.minUsd = m.v; else f.maxUsd = m.v; f.trades = true; chips.push(["amount", `trades ${m.over ? "over" : "under"} ${usd(m.v)}`]); eat(m.hit); }
    // strength
    [["high", /\b(high|strong|strongest|serious)\b/], ["medium", /\bmedium\b/], ["low", /\b(low|weak)\b/]].forEach(([s, re]) => { const r = q.match(re); if (r) { f.strength.push(s); eat(r[0]); } });
    if (f.strength.length) chips.push(["strength", f.strength.join(" or ")]);
    // buy or sell side (insider trades)
    const sell = q.match(/\b(sales?|sell(ing|s)?|sold|dump(ing|ed)?)\b/), buy = q.match(/\b(buys?|buying|bought|purchases?|purchased)\b/);
    if (sell && !buy) { f.side = "sell"; eat(sell[0]); } else if (buy && !sell) { f.side = "buy"; eat(buy[0]); } else if (buy && sell) { eat(sell[0]); eat(buy[0]); }
    if (f.side) { f.trades = true; chips.push(["side", f.side === "sell" ? "insider sales" : "insider buys"]); }
    // kinds of finding
    KIND_WORDS.forEach(([re, rules, label, trades]) => { const r = q.match(re); if (!r) return;
      const byKind = { F: "Financials", "Short data": "Short data" }[rules];
      const ids = byKind ? (ctx.rules || []).filter(x => x.kind === byKind).map(x => x.rule) : rules.filter(x => have.has(x));
      if (trades) f.trades = true;
      if (ids.length) { ids.forEach(x => { if (!f.rules.includes(x)) f.rules.push(x); }); chips.push(["kind", label]); }
      else chips.push(["kind", label + " (none on this copy)"]);
      eat(r[0]); });
    // sectors: their own names first, then the other words for them
    (ctx.sectors || []).forEach(s => { const re = new RegExp("\\b" + s.toLowerCase().replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b"); if (re.test(q)) { if (!f.sectors.includes(s)) f.sectors.push(s); eat(re); } });
    q.split(" ").forEach(w => { const s = SECTOR_WORDS[w]; if (s && (ctx.sectors || []).includes(s)) { if (!f.sectors.includes(s)) f.sectors.push(s); eat(new RegExp("\\b" + w + "\\b")); } });
    f.sectors.forEach(s => chips.push(["sector", s]));
    // companies: by ticker (as typed) or by a word of the name ("apple", "jpmorgan")
    const words = String(text || "").replace(/[?!,;]/g, " ").split(/\s+/);
    (ctx.cos || []).forEach(c => {
      const byTicker = words.some(w => w.replace(/[^A-Za-z.-]/g, "").toUpperCase() === c.t && (w === w.toUpperCase() || w.startsWith("$")));
      const first = c.name.toLowerCase().replace(/[^a-z0-9 ]/g, "").split(" ")[0];
      const byName = first.length > 3 && new RegExp("\\b" + first + "\\b").test(q);
      if (byTicker || byName) { if (!f.tickers.includes(c.t)) f.tickers.push(c.t); eat(new RegExp("\\$?\\b" + (byName ? first : c.t.toLowerCase().replace(".", "\\.")) + "\\b")); }
    });
    f.tickers.forEach(t => chips.push(["company", t]));
    // anything else: listed, so it's clear what wasn't used
    const ignored = q.split(" ").filter(w => w && !STOP.has(w) && !/^\d+$/.test(w));
    return { f, chips, ignored };
  }

  function run(f, data) {
    const sectorOf = Object.fromEntries((data.cos || []).map(c => [c.t, c.sector]));
    const inDates = d => (!f.from || d >= f.from) && (!f.to || d <= f.to);
    const inCos = t => (!f.tickers.length || f.tickers.includes(t)) && (!f.sectors.length || f.sectors.includes(sectorOf[t]));
    // asked for insider sales (or buys): only the findings about that side
    const SIDE = { sell: ["large_sale", "planned_sale", "8k_near_insider_trades"], buy: ["first_buy", "insider_cluster"] };
    const fs = (data.findings || []).filter(x => inCos(x.t) && inDates(x.d) && (!f.strength.length || f.strength.includes(x.s))
      && (!f.rules.length || f.rules.includes(x.rule)) && (!f.side || SIDE[f.side].includes(x.rule)));
    const trades = !f.trades ? [] : Object.entries(data.trades || {}).flatMap(([t, xs]) => xs.map(x => ({ ...x, t })))
      .filter(x => inCos(x.t) && inDates(x.d) && (!f.side || (f.side === "buy") === !!x.buy)
        && (f.minUsd == null || (x.v != null && x.v >= f.minUsd)) && (f.maxUsd == null || (x.v != null && x.v <= f.maxUsd)))
      .sort((a, b) => b.d.localeCompare(a.d) || (b.v || 0) - (a.v || 0));
    return { findings: fs, trades };
  }

  return { parse, run, _today: null };
})();
if (typeof module !== "undefined") module.exports = Ask;   // lets the tests load it in node
