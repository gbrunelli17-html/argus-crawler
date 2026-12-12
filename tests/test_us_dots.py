"""tools/us_dots.py: the dot grid for the agents map (made-up outlines, no download)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import us_dots


def square(code, west, south, size, iso="US"):
    ring = [[west, south], [west + size, south], [west + size, south + size], [west, south + size], [west, south]]
    return {"properties": {"iso_a2": iso, "postal": code}, "geometry": {"type": "Polygon", "coordinates": [ring]}}


class DotsTest(unittest.TestCase):
    def test_inside_counts_crossings(self):
        ring = [[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]
        self.assertTrue(us_dots.inside(1, 1, ring))
        self.assertFalse(us_dots.inside(3, 1, ring))

    def test_dots_carry_their_state_and_alaska_and_other_countries_are_left_out(self):
        grid = us_dots.dots([square("KS", -100, 37, 3), square("AK", -100, 44, 3), square("ON", -90, 40, 3, iso="CA")])
        self.assertTrue(grid["dots"])
        self.assertEqual({d[2] for d in grid["dots"]}, {"KS"})
        self.assertEqual(set(grid["centers"]), {"KS"})
        for x, y, _ in grid["dots"]:
            self.assertTrue(0 <= x <= 1 and 0 <= y <= grid["aspect"] + 1e-9)

    def test_a_state_too_small_for_a_dot_still_has_a_centre(self):
        grid = us_dots.dots([square("DC", -77.1, 38.8, .1)])
        self.assertEqual(grid["dots"], [])
        self.assertIn("DC", grid["centers"])


if __name__ == "__main__":
    unittest.main()
