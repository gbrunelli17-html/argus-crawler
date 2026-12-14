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


if __name__ == "__main__":
    unittest.main()
