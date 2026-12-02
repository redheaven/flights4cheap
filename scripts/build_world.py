"""Natural Earth -> Equal Earth SVG paths for app/static/world.json, with Crimea in Ukraine.

Usage: python scripts/build_world.py ne_10m_admin_0_countries.geojson app/static/world.json 0.3 0.6 ne_10m_admin_0_countries_ukr.geojson
"""
import json
import math
import sys

A1, A2, A3, A4 = 1.340264, -0.081106, 0.000893, 0.003796
M = math.sqrt(3) / 2
XMAX, YMAX = 2.70644, 1.31731
S = 1000 / (2 * XMAX)
TOL = float(sys.argv[3]) if len(sys.argv) > 3 else 0.7   # simplification, in map units (map is 1000 wide)
MIN_AREA = float(sys.argv[4]) if len(sys.argv) > 4 else 1.5  # drop specks smaller than this (map units²)


def proj(lon, lat):
    lam, phi = math.radians(lon), math.radians(lat)
    th = math.asin(M * math.sin(phi))
    t2 = th * th
    t6 = t2 ** 3
    x = 2 * math.sqrt(3) * lam * math.cos(th) / (3 * (9 * A4 * t6 * t2 + 7 * A3 * t6 + 3 * A2 * t2 + A1))
    y = A4 * th * t6 * t2 + A3 * th * t6 + A2 * th * t2 + A1 * th
    return (x + XMAX) * S, (YMAX - y) * S


def dp(pts, tol):
    """Douglas-Peucker, iterative."""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        ax, ay = pts[a]
        bx, by = pts[b]
        dx, dy = bx - ax, by - ay
        norm = math.hypot(dx, dy) or 1e-12
        best, idx = -1.0, -1
        for i in range(a + 1, b):
            px, py = pts[i]
            d = abs(dy * (px - ax) - dx * (py - ay)) / norm if (dx or dy) else math.hypot(px - ax, py - ay)
            if d > best:
                best, idx = d, i
        if best > tol and idx > 0:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(pts, keep) if k]


def area(pts):
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))) / 2


def ring(coords, force=False):
    pts = [proj(lon, lat) for lon, lat in coords]
    if area(pts) < MIN_AREA and not force:
        return ""
    pts = dp(pts, TOL) if len(pts) > 8 else pts
    out, last = [], None
    for x, y in pts:
        p = (round(x, 1), round(y, 1))
        if p != last:
            out.append(p)
            last = p
    if len(out) < 4 and not force:
        return ""
    return "M" + "L".join(f"{x:g},{y:g}" for x, y in out) + "Z"


src, dst = sys.argv[1], sys.argv[2]
d = json.load(open(src))
# Crimea is Ukraine: take Ukraine's and Russia's borders from Natural Earth's Ukrainian worldview,
# everything else from the default file.
if len(sys.argv) > 5:
    ukr = {f["properties"]["ADM0_A3"]: f["geometry"] for f in json.load(open(sys.argv[5]))["features"]}
    for f in d["features"]:
        if f["properties"].get("ADM0_A3") in ("UKR", "RUS"):
            f["geometry"] = ukr[f["properties"]["ADM0_A3"]]
countries = {}
for f in d["features"]:
    p = f["properties"]
    if p.get("ADM0_A3") == "ATA":
        continue  # Antarctica: nobody's going, and it eats a fifth of the map
    code = p.get("ISO_A2_EH") if p.get("ISO_A2_EH") not in (None, "-99") else p.get("ISO_A2")
    if code in (None, "-99"):
        code = "_" + p["ADM0_A3"]  # areas without an ISO code keep a placeholder key and can't be selected
    g = f["geometry"]
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    path = "".join(ring(r) for poly in polys for r in poly[:1])  # outer rings: holes are lakes at this scale
    if not path:  # a small country (Malta, Andorra): keep its biggest piece anyway so it can be marked
        biggest = max((poly[0] for poly in polys), key=lambda r: area([proj(*c) for c in r]))
        path = ring(biggest, force=True)
    if code in countries:
        countries[code]["d"] += path
    else:
        countries[code] = {"n": p.get("NAME_EN") or p.get("NAME") or code, "d": path}
out = {"w": 1000, "h": round(2 * YMAX * S, 1),
       "src": "Natural Earth 1:10m (public domain), simplified; Ukraine and Russia from the Ukrainian worldview, so Crimea is Ukraine",
       "countries": countries}
json.dump(out, open(dst, "w"), ensure_ascii=False, separators=(",", ":"))
print(len(countries), "countries")
