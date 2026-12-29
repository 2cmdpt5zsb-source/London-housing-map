#!/usr/bin/env python3
"""Replace London's flood figures with the Environment Agency flood zones used for the commuter belt.
Districts come from the counts belt_flood.py already made; boroughs are counted here from the same
cached map tiles; each 350 m cell is 'high' when zone 3 covers at least half of it, 'medium' when
zones 2 and 3 together do, otherwise 'low'. Surface water, air and noise are left as they were.
Usage: python3 -I tools/london_flood.py <belt_flood OUT folder> [--write]"""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import belt_flood as B
import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import box, MultiPolygon, Polygon
import pyproj
out = os.path.abspath(sys.argv[1]); C = json.load(open(os.path.join(out, "counts.json")))
s = open(B.INDEX, encoding="utf-8").read()
def blob(tag):
    i = s.index(tag); j = s.index("{", i); v, n = json.JSONDecoder().raw_decode(s[j:]); return v, j, n
A, aj, an = blob("window.LHM_AREAS=")
tr = pyproj.Transformer.from_crs(4326, 27700, always_xy=True)
def conv(geom):
    ps = []
    for poly in geom:
        rs = [list(zip(*tr.transform([p[0] for p in r], [p[1] for p in r]))) for r in poly]
        ps.append(Polygon(rs[0], rs[1:]))
    return MultiPolygon(ps)
def fig(c): return [round(100 * sum(c["fz"][i] for i in codes) / c["n"]) for codes in (B.FZ2_ALL, B.FZ3_ALL)]
flips = []; nd = 0
for d in A["districts"]:
    c = C["areas"].get("L:" + d["id"])
    if not c or not c["n"] or "env" not in d: continue
    old = d["env"].get("flood"); new = fig(c); d["env"]["flood"] = new; nd += 1
    if old and (sum(old) > 10) != (sum(new) > 10): flips.append((d["id"], old, new))
bs = [(b, conv(b["geom"])) for b in A["boroughs"]]; cnt = {b["name"]: [0, 0, 0] for b, _ in bs}
tiles = set(B.tiles_for([(None, None, g, None) for _, g in bs])); missing = 0
for tx, ty in sorted(tiles):
    p = os.path.join(out, "dl", "wms", "fz", "%d_%d.png" % (tx, ty))
    if not os.path.exists(p): missing += 1; continue
    cls = B.classify(p, B.FZ_COL); x0, y0 = tx * B.TILE, ty * B.TILE; y1 = y0 + B.TILE; tb = box(x0, y0, x0 + B.TILE, y1)
    for b, g in bs:
        if not g.intersects(tb): continue
        im = Image.new("L", (B.NPX, B.NPX), 0); dr = ImageDraw.Draw(im)
        for poly in g.geoms:
            dr.polygon([((x - x0) / B.PX - 0.5, (y1 - y) / B.PX - 0.5) for x, y in poly.exterior.coords], fill=1)
            for h in poly.interiors: dr.polygon([((x - x0) / B.PX - 0.5, (y1 - y) / B.PX - 0.5) for x, y in h.coords], fill=0)
        m = np.array(im, dtype=bool); bc = np.bincount(cls[m], minlength=10); k = cnt[b["name"]]
        k[0] += int(m.sum()); k[1] += int(sum(bc[i] for i in B.FZ2_ALL)); k[2] += int(sum(bc[i] for i in B.FZ3_ALL))
print("borough tiles", len(tiles), "missing", missing)
for b, g in bs:
    n, z2, z3 = cnt[b["name"]]; cover = n * B.PX * B.PX / g.area
    assert 0.98 < cover < 1.02, (b["name"], cover)
    old = b["env"]["flood"]; b["env"]["flood"] = [round(100 * z2 / n), round(100 * z3 / n)]; print(" ", b["name"], old, "->", b["env"]["flood"])
s = s[:aj] + json.dumps(A, separators=(",", ":"), ensure_ascii=False) + s[aj + an:]
P, pj, pn = blob("window.LHM_POINTS="); ch = 0
for h, c in zip(P["hex"], C["hex"]):
    if not c["n"]: continue
    z3 = sum(c["fz"][i] for i in B.FZ3_ALL) / c["n"]; z2 = sum(c["fz"][i] for i in B.FZ2_ALL) / c["n"]
    v = 2 if z3 >= .5 else 1 if z2 + z3 >= .5 else 0; ch += v != h[2]; h[2] = v
s = s[:pj] + json.dumps(P, separators=(",", ":"), ensure_ascii=False) + s[pj + pn:]
print("districts", nd, "| cells changed", ch, "of", len(P["hex"]), "| districts crossing the 10% line:", len(flips))
for f in flips: print("  ", *f)
if "--write" in sys.argv: open(B.INDEX, "w", encoding="utf-8").write(s); print("written")
