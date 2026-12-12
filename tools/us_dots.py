"""
tools/us_dots.py: turn a map of US state outlines into the dot grid the Data page's agents map draws.

Run once, by hand, when the map needs remaking:
    python3 tools/us_dots.py path/to/ne_110m_admin_1_states_provinces_lakes.geojson

The outlines are Natural Earth's (public domain: "No permission is needed to use Natural Earth. Crediting the authors
is unnecessary."). Only the dots this makes are kept, in dashboard/static/us-dots.json: the lower 48 states and DC
(Alaska and Hawaii would need insets; the watched companies' headquarters are all in the lower 48 or abroad).

How it works: a grid of points every STEP degrees over the lower 48; each point is kept if it falls inside a state's
outline (the "ray casting" test below), and remembers which state. Longitudes are squeezed by cos(38°) so the map
isn't stretched sideways (a degree of longitude is shorter than a degree of latitude away from the equator).
"""
import json
import math
import sys
from pathlib import Path

STEP = 0.75                     # degrees between dots: about 1,300 dots for the lower 48
LAT0 = 38.0                     # the middle of the lower 48, for the squeeze
WEST, EAST, SOUTH, NORTH = -125.0, -66.5, 24.3, 49.5
OUT = Path(__file__).resolve().parent.parent / "dashboard" / "static" / "us-dots.json"


def inside(x, y, ring):
    """Is the point (x, y) inside this outline? Count how many edges a line going right from the point crosses:
    an odd number means inside."""
    hit = False
    for i in range(len(ring)):
        (x1, y1), (x2, y2) = ring[i - 1], ring[i]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def polygons(geometry):
    """Every polygon's outer ring, whether the state is one shape or several (islands, the Upper Peninsula)."""
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"][0]]
    return [poly[0] for poly in geometry["coordinates"]]


def dots(features):
    states = [(f["properties"]["postal"], polygons(f["geometry"])) for f in features
              if f["properties"].get("iso_a2") == "US" and f["properties"].get("postal") not in ("AK", "HI")]
    squeeze = math.cos(math.radians(LAT0))
    width, height = (EAST - WEST) * squeeze, NORTH - SOUTH
    out = []
    lat = SOUTH
    while lat <= NORTH:
        lon = WEST
        while lon <= EAST:
            for code, rings in states:
                if any(inside(lon, lat, r) for r in rings):
                    # x from 0 (west) to 1 (east); y from 0 (north) to height/width, so the shape keeps its proportions
                    out.append([round((lon - WEST) * squeeze / width, 4), round((NORTH - lat) / width, 4), code])
                    break
            lon += STEP / squeeze   # the same spacing on the ground east-west as north-south
        lat += STEP
    # each state's centre, for beams: the average of its outline's corners (good enough to aim a line at; tiny
    # states like DC catch no grid dot, but still get a centre)
    place = lambda lon, lat: [round((lon - WEST) * squeeze / width, 4), round((NORTH - lat) / width, 4)]
    centers = {}
    for code, rings in states:
        pts = [p for ring in rings for p in ring]
        centers[code] = place(sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
    return {"source": "Natural Earth 1:110m admin-1 states (public domain)", "step_degrees": STEP,
            "aspect": round(height / width, 4), "dots": out, "centers": centers}


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python3 tools/us_dots.py path/to/states.geojson")
    features = json.loads(Path(sys.argv[1]).read_text())["features"]
    grid = dots(features)
    OUT.write_text(json.dumps(grid, separators=(",", ":")))
    print(f"Wrote {len(grid['dots'])} dots for {len({d[2] for d in grid['dots']})} states to {OUT}")


if __name__ == "__main__":
    main()
