"""The Lab calculators: the maths in quant.py, and calc.js (the page's copy) giving the same answers.
The node part is skipped if node isn't installed."""
import json
import math
import shutil
import subprocess
import unittest
from pathlib import Path

import quant

CALC = Path(__file__).resolve().parent.parent / "dashboard" / "static" / "calc.js"


class MathTest(unittest.TestCase):
    def test_black_scholes_textbook_case(self):
        b = quant.black_scholes(100, 100, 1, .05, .2)
        self.assertAlmostEqual(b["call"], 10.4506, places=4)       # the standard worked example
        self.assertAlmostEqual(b["put"], 5.5735, places=4)
        # put-call parity: call - put = S - K e^(-rT)
        self.assertAlmostEqual(b["call"] - b["put"], 100 - 100 * math.exp(-.05), places=9)
        self.assertAlmostEqual(b["delta_call"] - b["delta_put"], 1.0, places=9)
        self.assertIsNone(quant.black_scholes(100, 100, 0, .05, .2))

    def test_dcf(self):
        d = quant.dcf(100, .0, 2, .0, .1, cash=50, debt=20, shares=10)
        self.assertAlmostEqual(d["explicit"], 100 / 1.1 + 100 / 1.21)
        self.assertAlmostEqual(d["terminal"], 1000)                 # 100 / (0.10 - 0)
        self.assertAlmostEqual(d["equity"], d["explicit"] + 1000 / 1.21 + 30)
        self.assertAlmostEqual(d["per_share"], d["equity"] / 10)
        self.assertIsNone(quant.dcf(100, .05, 5, .1, .1))           # never-ending sum

    def test_compound_and_real_return(self):
        c = quant.compound(1000, .1, 2, 100)
        self.assertAlmostEqual(c["end"], (1000 * 1.1 + 100) * 1.1 + 100)
        self.assertEqual(c["put_in"], 1200)
        self.assertAlmostEqual(quant.real_return(.05, .03), 1.05 / 1.03 - 1)

    def test_var(self):
        r = [-.05] + [-.02] * 9 + [.01] * 90                           # 100 days
        v = quant.historical_var(r, .95, 1000)
        self.assertAlmostEqual(v["var"], 20)                          # the 6th worst day lost 2%: $20 of $1,000
        self.assertAlmostEqual(v["shortfall"], (.05 + .08) / 5 * 1000)   # the 5 worse days averaged 2.6%
        self.assertAlmostEqual(v["worst"], 50)
        self.assertIsNone(quant.historical_var([.01] * 99))

    def test_two_asset(self):
        t = quant.two_asset(.5, .2, .2, 1.0)
        self.assertAlmostEqual(t["vol"], .2)                          # perfectly together: no help
        self.assertAlmostEqual(quant.two_asset(.5, .2, .2, -1.0)["vol"], 0.0)
        self.assertLess(quant.two_asset(.5, .2, .3, .3)["vol"], quant.two_asset(.5, .2, .3, .3)["average_vol"])

    def test_bond_and_yield(self):
        b = quant.bond(100, .05, .05, 10, 2)
        self.assertAlmostEqual(b["price"], 100, places=9)              # coupon = yield: priced at face
        self.assertAlmostEqual(b["macaulay"], 7.9894, places=4)
        self.assertAlmostEqual(b["modified"], b["macaulay"] / 1.025)
        self.assertAlmostEqual(quant.bond(1000, .06, .07, 3, 1)["price"], 60 / 1.07 + 60 / 1.07 ** 2 + 1060 / 1.07 ** 3)
        zero = quant.bond(100, 0, .04, 5, 1)
        self.assertAlmostEqual(zero["macaulay"], 5)                    # one payment: its date is the duration
        exact = quant.bond(100, .05, .06, 10, 2)["price"] - b["price"]
        self.assertAlmostEqual(b["up_1pt"], exact, delta=0.02)        # duration + convexity: close to the real change,
        self.assertLess(abs(b["up_1pt"] - exact), abs(-b["modified"] * .01 * b["price"] - exact) / 10)   # far closer than duration alone
        self.assertAlmostEqual(quant.yield_to_maturity(quant.bond(100, .03, .045, 7, 2)["price"], 100, .03, 7, 2)["ytm"], .045, places=9)
        self.assertIsNone(quant.bond(100, .05, .05, 0))
        self.assertIsNone(quant.yield_to_maturity(1e9, 100, .05, 10))

    def test_fractional_coupon_period_maturity_is_rejected(self):
        self.assertIsNone(quant.bond(100, .05, .04, 1.25, 2))

    def test_payoff(self):
        call = {"kind": "call", "side": 1, "strike": 100, "premium": 5, "qty": 1}
        p = quant.payoff([call])
        self.assertEqual((p["breakevens"], p["max_gain"], p["max_loss"]), ([105.0], "unlimited", -5.0))
        spread = quant.payoff([call, {"kind": "call", "side": -1, "strike": 110, "premium": 2, "qty": 1}])
        self.assertAlmostEqual(spread["breakevens"][0], 103)
        self.assertEqual((spread["max_gain"], spread["max_loss"]), (7.0, -3.0))
        straddle = quant.payoff([call, {"kind": "put", "side": 1, "strike": 100, "premium": 4, "qty": 1}])
        self.assertEqual([round(x, 6) for x in straddle["breakevens"]], [91, 109])
        covered = quant.payoff([{"kind": "stock", "side": 1, "strike": 100, "premium": 0, "qty": 1}, {**call, "side": -1}])
        self.assertEqual(covered["max_gain"], 5.0)                     # the sold call caps the stock's gain
        self.assertIsNone(quant.payoff([]))

    def test_narrow_spread_extrema_and_break_even(self):
        legs = [{"kind":"call", "side":1, "strike":100.1, "premium":.1, "qty":1},
                {"kind":"call", "side":-1, "strike":100.2, "premium":.04, "qty":2},
                {"kind":"call", "side":1, "strike":100.3, "premium":0, "qty":1}]
        p = quant.payoff(legs)
        self.assertAlmostEqual(p["max_gain"], .08)
        self.assertAlmostEqual(p["max_loss"], -.02)
        self.assertAlmostEqual(p["breakevens"][0], 100.12)
        self.assertAlmostEqual(p["breakevens"][1], 100.28)

    def test_frontier(self):
        f = quant.frontier(.2, .3, .3, .08, .1)
        self.assertAlmostEqual(f["min_w"], (.09 - .3 * .06) / (.13 - .036))
        self.assertTrue(all(f["min"]["vol"] <= p["vol"] + 1e-12 for p in f["points"]))
        self.assertAlmostEqual(f["points"][0]["ret"], .1)              # weight 0 = all of the second


@unittest.skipUnless(shutil.which("node"), "node isn't installed")
class SameInThePageTest(unittest.TestCase):
    def js(self, expr):
        code = f"const Calc = require({json.dumps(str(CALC))}); console.log(JSON.stringify({expr}));"
        return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)

    def close(self, a, b):
        if isinstance(a, dict):
            for k in a:
                if k in b and b[k] is not None and not isinstance(b[k], (list, dict)):
                    self.assertAlmostEqual(a[k], b[k], places=6, msg=k)
        else:
            self.assertAlmostEqual(a, b, places=6)

    def test_every_calculator_agrees(self):
        for args in [(100, 100, 1, .05, .2), (50, 60, .25, .03, .45, .01), (200, 150, 2, 0, .3)]:
            self.close(self.js(f"Calc.blackScholes(...{json.dumps(args)})"), quant.black_scholes(*args))
        self.close(self.js("Calc.dcf(120, .08, 5, .025, .09, 40, 15, 7)"), quant.dcf(120, .08, 5, .025, .09, 40, 15, 7))
        self.close(self.js("Calc.compound(5000, .07, 20, 1200)"), quant.compound(5000, .07, 20, 1200))
        self.close(self.js("Calc.realReturn(.07, .031)"), quant.real_return(.07, .031))
        r = [((k * 37) % 101 - 50) / 1000 for k in range(250)]
        self.close(self.js(f"Calc.historicalVar({json.dumps(r)}, .99, 10000)"), quant.historical_var(r, .99, 10000))
        self.close(self.js("Calc.twoAsset(.3, .25, .18, .4, .1, .06)"), quant.two_asset(.3, .25, .18, .4, .1, .06))
        for args in [(100, .05, .05, 10, 2), (1000, .06, .07, 3, 1), (100, 0, .04, 5, 1), (100, .0425, .038, 30, 2)]:
            self.close(self.js(f"Calc.bond(...{json.dumps(args)})"), quant.bond(*args))
        self.close(self.js("Calc.yieldToMaturity(95.5, 100, .04, 8, 2)"), quant.yield_to_maturity(95.5, 100, .04, 8, 2))
        legs = [{"kind": "call", "side": 1, "strike": 100, "premium": 5, "qty": 2}, {"kind": "put", "side": -1, "strike": 90, "premium": 3, "qty": 1},
                {"kind": "stock", "side": -1, "strike": 98, "premium": 0, "qty": 1}]
        js, py = self.js(f"Calc.payoff({json.dumps(legs)})"), quant.payoff(legs)
        self.assertEqual(len(js["breakevens"]), len(py["breakevens"]))
        for a, b in zip(js["breakevens"] + js["vals"][::40], py["breakevens"] + py["vals"][::40]):
            self.assertAlmostEqual(a, b, places=9)
        self.assertEqual((js["max_gain"], js["max_loss"]), (py["max_gain"], py["max_loss"]))
        self.close(self.js("Calc.frontier(.22, .31, .15, .09, .12).min"), quant.frontier(.22, .31, .15, .09, .12)["min"])


if __name__ == "__main__":
    unittest.main()
