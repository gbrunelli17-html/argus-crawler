/* dashboard/static/calc.js: the Lab calculators' sums, the same as quant.py's (tests/test_calc.py runs both and
   checks they agree). Plain functions on numbers you type: none of them is a forecast or advice.
   Maths, in words: docs/quant-math.md. */
const Calc = (() => {
  // erf: JavaScript has none. Near zero, its power series (adding terms until they stop mattering); further out,
  // a continued fraction for 1 - erf, which converges fast there. Both agree with Python's math.erf to ~1e-14.
  function erf(x) {
    const a = Math.abs(x);
    if (a < 3) {
      let term = x, sum = x;
      for (let n = 1; n < 200 && Math.abs(term) > 1e-17 * Math.abs(sum); n++) { term *= -x * x / n; sum += term / (2 * n + 1); }
      return 2 / Math.sqrt(Math.PI) * sum;
    }
    // erfc(a) = exp(-a²)/√π · 1/(a + 1/2/(a + 1/(a + 3/2/(a + ...)))), worked from the far end inward
    let f = a;
    for (let k = 60; k >= 1; k--) f = a + (k / 2) / f;
    const erfc = Math.exp(-a * a) / Math.sqrt(Math.PI) / f;
    return Math.sign(x) * (1 - erfc);
  }
  const cdf = x => .5 * (1 + erf(x / Math.SQRT2));
  const pdf = x => Math.exp(-x * x / 2) / Math.sqrt(2 * Math.PI);

  function blackScholes(spot, strike, years, rate, vol, dividend = 0) {
    if (Math.min(spot, strike, years, vol) <= 0) return null;
    const sq = vol * Math.sqrt(years);
    const d1 = (Math.log(spot / strike) + (rate - dividend + vol * vol / 2) * years) / sq, d2 = d1 - sq;
    const dr = Math.exp(-rate * years), dq = Math.exp(-dividend * years);
    const decay = -spot * dq * pdf(d1) * vol / (2 * Math.sqrt(years));
    return {
      call: spot * dq * cdf(d1) - strike * dr * cdf(d2), put: strike * dr * cdf(-d2) - spot * dq * cdf(-d1), d1, d2,
      delta_call: dq * cdf(d1), delta_put: dq * (cdf(d1) - 1), gamma: dq * pdf(d1) / (spot * sq),
      vega: spot * dq * pdf(d1) * Math.sqrt(years) / 100,
      theta_call: (decay - rate * strike * dr * cdf(d2) + dividend * spot * dq * cdf(d1)) / 365,
      theta_put: (decay + rate * strike * dr * cdf(-d2) - dividend * spot * dq * cdf(-d1)) / 365,
      rho_call: strike * years * dr * cdf(d2) / 100, rho_put: -strike * years * dr * cdf(-d2) / 100,
    };
  }

  function dcf(fcf, growth, years, terminalGrowth, discount, cash = 0, debt = 0, shares = null) {
    if (discount <= terminalGrowth || years < 1) return null;
    const rows = []; let flow = fcf, today = 0;
    for (let y = 1; y <= Math.floor(years); y++) {
      flow *= 1 + growth; const pv = flow / (1 + discount) ** y;
      rows.push({ year: y, fcf: flow, pv }); today += pv;
    }
    const terminal = flow * (1 + terminalGrowth) / (discount - terminalGrowth), terminal_pv = terminal / (1 + discount) ** Math.floor(years);
    const enterprise = today + terminal_pv;
    const equity = (cash == null || debt == null) ? null : enterprise + cash - debt;
    return { rows, explicit: today, terminal, terminal_pv, enterprise, equity, per_share: (equity != null && shares) ? equity / shares : null };
  }

  function compound(start, rate, years, add = 0) {
    let v = start; const path = [start];
    for (let k = 0; k < Math.floor(years); k++) { v = v * (1 + rate) + add; path.push(v); }
    return { end: v, path, put_in: start + add * Math.floor(years) };
  }

  const realReturn = (nominal, inflation) => (1 + nominal) / (1 + inflation) - 1;

  function historicalVar(returns, level = .95, value = 1) {
    const r = returns.filter(x => x != null).sort((a, b) => a - b);
    if (r.length < 100) return null;
    const k = Math.floor((1 - level) * r.length), tail = r.slice(0, Math.max(1, k));
    return { var: -r[k] * value, shortfall: -tail.reduce((a, b) => a + b, 0) / tail.length * value, days: r.length, worst: -r[0] * value };
  }

  function twoAsset(wa, va, vb, rho, ra = null, rb = null) {
    const wb = 1 - wa, v = wa * wa * va * va + wb * wb * vb * vb + 2 * wa * wb * rho * va * vb;
    const out = { vol: Math.sqrt(Math.max(0, v)), average_vol: wa * va + wb * vb };
    if (ra != null && rb != null) out.ret = wa * ra + wb * rb;
    return out;
  }

  // a plain bond: price at a yield, Macaulay and modified duration, convexity (quant.bond)
  function bond(face, couponRate, yieldRate, years, freq = 2) {
    const n = Math.round(years * freq), y = yieldRate / freq;
    if (n < 1 || freq < 1 || years <= 0 || Math.abs(years * freq - n) > 1e-9 || face <= 0 || 1 + y <= 0) return null;
    const pay = face * couponRate / freq, rows = []; let price = 0, weighted = 0, bend = 0;
    for (let t = 1; t <= n; t++) {
      const cash = pay + (t === n ? face : 0), pv = cash / (1 + y) ** t;
      rows.push({ period: t, years: t / freq, cash, pv }); price += pv; weighted += t / freq * pv; bend += cash * t * (t + 1) / (1 + y) ** (t + 2);
    }
    const macaulay = weighted / price, modified = macaulay / (1 + y), convexity = bend / (price * freq * freq);
    return { price, macaulay, modified, convexity, rows, up_1pt: price * (-modified * .01 + .5 * convexity * .0001) };
  }

  // the yield that gives this price, by bisection (quant.yield_to_maturity)
  function yieldToMaturity(price, face, couponRate, years, freq = 2) {
    let lo = -.5, hi = 5; const f = y => bond(face, couponRate, y, years, freq)?.price;
    if (f(lo) == null || f(hi) == null || !(f(hi) <= price && price <= f(lo))) return null;
    for (let i = 0; i < 200; i++) { const mid = (lo + hi) / 2; if (f(mid) > price) lo = mid; else hi = mid; }
    return { ytm: (lo + hi) / 2, current: price > 0 ? face * couponRate / price : null };
  }

  // profit at expiry, leg by leg and together (quant.leg_value, quant.payoff)
  function legValue(leg, s) {
    const k = leg.strike, v = leg.kind === "call" ? Math.max(s - k, 0) - leg.premium : leg.kind === "put" ? Math.max(k - s, 0) - leg.premium : s - k;
    return leg.side * leg.qty * v;
  }
  function payoff(legs, top = null, steps = 400) {
    if (!legs.length) return null;
    top = top || 2 * Math.max(...legs.map(l => l.strike));
    const grid = [], vals = [];
    for (let i = 0; i <= steps; i++) { const s = top * i / steps; grid.push(s); vals.push(legs.reduce((a, l) => a + legValue(l, s), 0)); }
    const knots = [...new Set([0, top, ...legs.map(l => l.strike).filter(k => k > 0 && k < top)])].sort((a, b) => a - b);
    const kv = knots.map(s => legs.reduce((a, l) => a + legValue(l, s), 0)), breakevens = [];
    for (let i = 0; i < kv.length - 1; i++) {
      if (kv[i] === 0) breakevens.push(knots[i]);
      if (kv[i] * kv[i + 1] < 0) breakevens.push(knots[i] + (knots[i + 1] - knots[i]) * kv[i] / (kv[i] - kv[i + 1]));
    }
    if (kv.at(-1) === 0) breakevens.push(knots.at(-1));
    const uniqueBreaks = [...new Set(breakevens.map(x => +x.toFixed(12)))], extrema = [...kv, ...vals];
    const slope = legs.filter(l => l.kind !== "put").reduce((a, l) => a + l.side * l.qty, 0);
    return { grid, vals, breakevens: uniqueBreaks, max_gain: slope > 0 ? "unlimited" : Math.max(...extrema), max_loss: slope < 0 ? "unlimited" : Math.min(...extrema) };
  }

  // every mix of two holdings, and the one with the lowest volatility (quant.frontier)
  function frontier(va, vb, rho, ra, rb, steps = 20) {
    const points = []; for (let i = 0; i <= steps; i++) points.push({ w: i / steps, ...twoAsset(i / steps, va, vb, rho, ra, rb) });
    const den = va * va + vb * vb - 2 * rho * va * vb, w = den > 0 ? Math.min(1, Math.max(0, (vb * vb - rho * va * vb) / den)) : .5;
    return { points, min_w: w, min: twoAsset(w, va, vb, rho, ra, rb) };
  }

  return { cdf, blackScholes, dcf, compound, realReturn, historicalVar, twoAsset, bond, yieldToMaturity, legValue, payoff, frontier };
})();
if (typeof module !== "undefined") module.exports = Calc;   // lets the tests load it in node
