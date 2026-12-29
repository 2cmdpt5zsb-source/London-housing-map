#!/usr/bin/env python3
"""Flood figures for the commuter belt districts and towns (and London, to validate).

Source (Environment Agency, Defra Data Services Platform, Open Government Licence v3):
  * Flood Map for Planning - Flood Zones (rivers and sea, zones 2 and 3)
    https://environment.data.gov.uk/dataset/04532375-a198-476e-985e-0579a0a11b47
  * Risk of Flooding from Surface Water (NaFRA2), extent layer "rofsw"
    https://environment.data.gov.uk/dataset/b5aaa28d-6eb9-460e-8d6f-43caa71fbe0e

Method: both layers are read through the publisher's OGC Web Map Service as
4 m pixels on the British National Grid (EPSG:27700), anti-aliasing off, so each
pixel carries exactly one class colour.  A district's figure is the share of its
pixels in each class (= share of its area).  Nothing is modelled or invented:
a district with no pixels gets null.

Steps (each caches its result, so a rerun does not download again):
  python3 -I tools/belt_flood.py fetch   OUT   # WMS tiles -> OUT/dl/wms/
  python3 -I tools/belt_flood.py count   OUT   # OUT/counts.json
  python3 -I tools/belt_flood.py report  OUT   # OUT/../flood.json + validation
OUT is the working folder (downloads go to OUT/dl, never next to this script).
Needs: numpy, shapely, pillow, pyproj.
"""
import io, json, math, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
INDEX = os.path.join(HERE, "..", "index.html")
PC_GEO = "/tmp/claude-0/s/769155835320/scratchpad/crime/pc_geo.json"

PX = 4            # metres per pixel
NPX = 2048        # pixels per tile side
TILE = PX * NPX   # 8192 m

FZ_WMS = "https://environment.data.gov.uk/spatialdata/flood-map-for-planning-flood-zones/wms"
FZ_LAYER = "Flood_Zones_2_3_Rivers_and_Sea"
SW_WMS = "https://environment.data.gov.uk/spatialdata/nafra2-risk-of-flooding-from-surface-water/wms"
SW_LAYER = "rofsw"
RS_WMS = "https://environment.data.gov.uk/spatialdata/nafra2-risk-of-flooding-from-rivers-and-sea/wms"
RS_LAYER = "rofrs_4band"

# Fill-only copy of the publisher's style for the flood zones layer.  The published
# default style draws a grey hairline (#6e6e6e) round every polygon, which hides the
# class of the pixels under it; this style keeps the publisher's two fill colours and
# filter (flood_zone = FZ3 / FZ2) and drops the outline.
FZ_SLD = (
    '<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld" '
    'xmlns:ogc="http://www.opengis.net/ogc"><NamedLayer><Name>' + FZ_LAYER + '</Name>'
    '<UserStyle><FeatureTypeStyle>'
    '<Rule><ogc:Filter><ogc:PropertyIsEqualTo><ogc:PropertyName>flood_zone</ogc:PropertyName>'
    '<ogc:Literal>FZ3</ogc:Literal></ogc:PropertyIsEqualTo></ogc:Filter><PolygonSymbolizer><Fill>'
    '<CssParameter name="fill">#394386</CssParameter></Fill></PolygonSymbolizer></Rule>'
    '<Rule><ogc:Filter><ogc:PropertyIsEqualTo><ogc:PropertyName>flood_zone</ogc:PropertyName>'
    '<ogc:Literal>FZ2</ogc:Literal></ogc:PropertyIsEqualTo></ogc:Filter><PolygonSymbolizer><Fill>'
    '<CssParameter name="fill">#9bcffb</CssParameter></Fill></PolygonSymbolizer></Rule>'
    '</FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>')

# Same idea for Risk of Flooding from Rivers and Sea (publisher's colours and risk_band filter, no outline).
RS_SLD = (
    '<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld" '
    'xmlns:ogc="http://www.opengis.net/ogc"><NamedLayer><Name>' + RS_LAYER + '</Name>'
    '<UserStyle><FeatureTypeStyle>' + "".join(
        '<Rule><ogc:Filter><ogc:PropertyIsEqualTo><ogc:PropertyName>risk_band</ogc:PropertyName>'
        '<ogc:Literal>%s</ogc:Literal></ogc:PropertyIsEqualTo></ogc:Filter><PolygonSymbolizer><Fill>'
        '<CssParameter name="fill">%s</CssParameter></Fill></PolygonSymbolizer></Rule>' % bc
        for bc in (("High", "#555b9d"), ("Medium", "#9a9fde"), ("Low", "#c3e0ff"), ("Very Low", "#c8f7ff"),
                   ("Very low", "#c8f7ff"), ("Unavailable", "#b0b3b4")))
    + '</FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>')

# class codes.  Colours are the publisher's (GetStyles on each service, saved in dl/).
FZ_COL = {(0x39, 0x43, 0x86): 3, (0x9b, 0xcf, 0xfb): 2}                    # FZ3, FZ2
SW_COL = {(0x55, 0x5b, 0x9d): 3, (0x9a, 0x9f, 0xde): 2, (0xc3, 0xe0, 0xff): 1,   # High, Medium, Low
          (0xb0, 0xb3, 0xb4): 4}                                           # "Unavailable"
RS_COL = dict(SW_COL)
RS_COL[(0xc8, 0xf7, 0xff)] = 5                                            # Very low
OTHER = 9
HEX_R = 184       # m: circle with the area of a 350 m (flat-to-flat) hexagon


def embedded(name):
    s = open(INDEX, encoding="utf-8").read()
    i = s.index("window." + name + "=") + len("window." + name + "=")
    return json.JSONDecoder().raw_decode(s, i)[0]


def load_areas():
    """-> list of (key, kind, geom in BNG as shapely MultiPolygon, page env or None)"""
    import pyproj
    from shapely.geometry import MultiPolygon, Polygon
    tr = pyproj.Transformer.from_crs(4326, 27700, always_xy=True)

    def conv(geom):
        polys = []
        for poly in geom:
            rings = []
            for ring in poly:
                xs, ys = tr.transform([p[0] for p in ring], [p[1] for p in ring])
                rings.append(list(zip(xs, ys)))
            polys.append(Polygon(rings[0], rings[1:]))
        return MultiPolygon(polys)

    out = []
    for d in embedded("LHM_AREAS")["districts"]:
        out.append(("L:" + d["id"], "london", conv(d["geom"]), d.get("env")))
    for d in embedded("LHM_BELT")["districts"]:
        out.append(("d:" + d["id"], "belt", conv(d["geom"]), None))
    return out, tr


def tiles_for(areas):
    from shapely.geometry import box
    need = set()
    for _, _, g, _ in areas:
        x0, y0, x1, y1 = g.bounds
        for tx in range(int(x0 // TILE), int(x1 // TILE) + 1):
            for ty in range(int(y0 // TILE), int(y1 // TILE) + 1):
                if g.intersects(box(tx * TILE, ty * TILE, (tx + 1) * TILE, (ty + 1) * TILE)):
                    need.add((tx, ty))
    return sorted(need)


def tile_url(kind, tx, ty):
    q = {"service": "WMS", "version": "1.3.0", "request": "GetMap", "crs": "EPSG:27700",
         "bbox": "%d,%d,%d,%d" % (tx * TILE, ty * TILE, (tx + 1) * TILE, (ty + 1) * TILE),
         "width": NPX, "height": NPX, "format": "image/png", "transparent": "true",
         "format_options": "antialias:none"}
    if kind == "fz":
        q.update(layers=FZ_LAYER, sld_body=FZ_SLD)
        return FZ_WMS + "?" + urllib.parse.urlencode(q)
    if kind == "rs":
        q.update(layers=RS_LAYER, sld_body=RS_SLD)
        return RS_WMS + "?" + urllib.parse.urlencode(q)
    q.update(layers=SW_LAYER, styles="")
    return SW_WMS + "?" + urllib.parse.urlencode(q)


def fetch_one(args):
    kind, tx, ty, path = args
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return "cached"
    url = tile_url(kind, tx, ty)
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "belt-flood/1.0"}), timeout=180) as r:
                body = r.read()
                ctype = r.headers.get("Content-Type", "")
            if body[:8] != b"\x89PNG\r\n\x1a\n":
                last = "not a PNG (%s): %r" % (ctype, body[:300])
            else:
                tmp = path + ".part"
                open(tmp, "wb").write(body)
                os.replace(tmp, path)
                return "ok"
        except Exception as e:  # network errors: retry, then report
            last = repr(e)
        time.sleep(3 * (attempt + 1))
    return "FAILED %s %d,%d: %s" % (kind, tx, ty, last)


def cmd_fetch(out):
    areas, _ = load_areas()
    tiles = tiles_for(areas)
    jobs = []
    for kind in ("fz", "sw", "rs"):
        os.makedirs(os.path.join(out, "dl", "wms", kind), exist_ok=True)
        for tx, ty in tiles:
            jobs.append((kind, tx, ty, os.path.join(out, "dl", "wms", kind, "%d_%d.png" % (tx, ty))))
    print("tiles:", len(tiles), "requests:", len(jobs))
    fails, done = [], 0
    with ThreadPoolExecutor(4) as ex:
        for res in ex.map(fetch_one, jobs):
            done += 1
            if res.startswith("FAILED"):
                fails.append(res)
                print(res)
            if done % 100 == 0:
                print(done, "/", len(jobs), flush=True)
    json.dump({"tiles": tiles, "px": PX, "npx": NPX, "fetched": time.strftime("%Y-%m-%d"),
               "failed": fails}, open(os.path.join(out, "tiles.json"), "w"))
    print("failed:", len(fails))
    if fails:
        sys.exit(1)


def classify(path, table):
    import numpy as np
    from PIL import Image
    a = np.array(Image.open(path).convert("RGBA"))
    cls = np.where(a[..., 3] == 0, 0, OTHER).astype(np.uint8)
    for (r, g, b), code in table.items():
        cls[(a[..., 0] == r) & (a[..., 1] == g) & (a[..., 2] == b) & (a[..., 3] == 255)] = code
    return cls


def cmd_count(out):
    """Pixel counts by class for every district, home postcode and GLA cell -> OUT/counts.json.
    Every count is {"n": pixels or points, "fz": [..10], "sw": [..10], "rs": [..10]} where the list
    index is the class code (see FZ_COL / SW_COL / RS_COL; 0 = no class, 9 = unexpected colour)."""
    import numpy as np
    from PIL import Image, ImageDraw
    from shapely.geometry import box
    areas, tr = load_areas()
    tiles = tiles_for(areas)
    keys = [a[0] for a in areas]
    kinds = (("fz", FZ_COL), ("sw", SW_COL), ("rs", RS_COL))

    def blank():
        return {"n": 0, "fz": [0] * 10, "sw": [0] * 10, "rs": [0] * 10}

    cnt = {k: blank() for k in keys}
    pcs = {k: blank() for k in keys}
    ids = {k.split(":")[1]: k for k in keys}
    pc = json.load(open(PC_GEO))
    names = [p for p in pc if p.split(" ")[0] in ids and pc[p] and pc[p][1] is not None and pc[p][2] is not None]
    px, py = tr.transform([pc[p][2] for p in names], [pc[p][1] for p in names])
    by_tile = {}
    for n, x, y in zip(names, px, py):
        by_tile.setdefault((int(x // TILE), int(y // TILE)), []).append((ids[n.split(" ")[0]], x, y))
    # GLA 350 m cells (centre points on the page), for the cell-level comparison
    hexes = embedded("LHM_POINTS")["hex"]
    hx, hy = tr.transform([h[1] for h in hexes], [h[0] for h in hexes])
    hcnt = [blank() for _ in hexes]
    hex_tile = {}
    for i, (x, y) in enumerate(zip(hx, hy)):
        for tx in range(int((x - HEX_R) // TILE), int((x + HEX_R) // TILE) + 1):
            for ty in range(int((y - HEX_R) // TILE), int((y + HEX_R) // TILE) + 1):
                hex_tile.setdefault((tx, ty), []).append(i)
    tileset = set(tiles)
    hex_missing = sum(1 for t in hex_tile if t not in tileset)
    pc_outside = 0
    for ti, (tx, ty) in enumerate(tiles):
        x0, y0 = tx * TILE, ty * TILE
        y1 = y0 + TILE
        cls = {k: classify(os.path.join(out, "dl", "wms", k, "%d_%d.png" % (tx, ty)), tab) for k, tab in kinds}
        tb = box(x0, y0, x0 + TILE, y1)
        for key, _, g, _ in areas:
            if not g.intersects(tb):
                continue
            im = Image.new("L", (NPX, NPX), 0)
            dr = ImageDraw.Draw(im)
            for poly in g.geoms:
                dr.polygon([((x - x0) / PX - 0.5, (y1 - y) / PX - 0.5) for x, y in poly.exterior.coords], fill=1)
                for hole in poly.interiors:
                    dr.polygon([((x - x0) / PX - 0.5, (y1 - y) / PX - 0.5) for x, y in hole.coords], fill=0)
            m = np.array(im, dtype=bool)
            n = int(m.sum())
            if not n:
                continue
            cnt[key]["n"] += n
            for k, _ in kinds:
                b = np.bincount(cls[k][m], minlength=10)
                for c in range(10):
                    cnt[key][k][c] += int(b[c])
        for key, x, y in by_tile.pop((tx, ty), ()):
            col = min(NPX - 1, int((x - x0) / PX)); row = min(NPX - 1, int((y1 - y) / PX))
            pcs[key]["n"] += 1
            for k, _ in kinds:
                pcs[key][k][int(cls[k][row, col])] += 1
        for i in hex_tile.get((tx, ty), ()):
            cx, cy = (hx[i] - x0) / PX, (y1 - hy[i]) / PX
            r = HEX_R / PX
            c0, c1 = max(0, int(cx - r)), min(NPX, int(cx + r) + 2)
            r0, r1 = max(0, int(cy - r)), min(NPX, int(cy + r) + 2)
            if c0 >= c1 or r0 >= r1:
                continue
            yy, xx = np.mgrid[r0:r1, c0:c1]
            m = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= r * r
            hcnt[i]["n"] += int(m.sum())
            for k, _ in kinds:
                b = np.bincount(cls[k][r0:r1, c0:c1][m], minlength=10)
                for c in range(10):
                    hcnt[i][k][c] += int(b[c])
        if ti % 25 == 0:
            print(ti, "/", len(tiles), flush=True)
    pc_outside = sum(len(v) for v in by_tile.values())   # postcode points on tiles no district outline touches
    json.dump({"px": PX, "areas": cnt, "postcodes": pcs, "hex": hcnt, "hex_tiles_not_fetched": hex_missing,
               "postcodes_outside_tiles": pc_outside, "area_m2": {a[0]: a[2].area for a in areas}},
              open(os.path.join(out, "counts.json"), "w"))
    print("wrote counts.json")


def pct(n, d):
    return None if not d else round(100.0 * n / d, 1)


def corr(xs, ys):
    import numpy as np
    return float(np.corrcoef(xs, ys)[0, 1])


def rank(v):
    import numpy as np
    v = np.asarray(v, float)
    order = v.argsort(); r = np.empty(len(v)); r[order] = np.arange(len(v))
    for val in set(v.tolist()):           # average ties
        m = v == val
        r[m] = r[m].mean()
    return r


def cmd_report(out):
    import numpy as np
    sys.path.insert(0, HERE)
    from commuter_towns import TOWNS
    C = json.load(open(os.path.join(out, "counts.json")))
    T = json.load(open(os.path.join(out, "tiles.json")))
    cnt, pcs = C["areas"], C["postcodes"]
    lines = []

    def say(*a):
        s = " ".join(str(x) for x in a)
        print(s); lines.append(s)

    def fig(c):
        return {"flood": [pct(c[1], c[0]), pct(c[2], c[0])], "surf": [pct(c[5], c[0]), pct(c[6], c[0])]}

    def figp(p):
        return {"flood": [pct(p[1], p[0]), pct(p[2], p[0])], "surf": [pct(p[4], p[0]), pct(p[5], p[0])], "n": p[0]}

    areas, detail = {}, {}
    belt = [k for k in cnt if k.startswith("d:")]
    for k in belt:
        c = cnt[k]
        areas[k] = fig(c) if c[0] else {"flood": None, "surf": None}
        detail[k] = {"pixels": c[0], "km2_from_pixels": round(c[0] * C["px"] ** 2 / 1e6, 2),
                     "km2_outline": round(C["area_m2"][k] / 1e6, 2),
                     "surf_low": pct(c[4], c[0]), "surf_unavailable_px": c[7],
                     "unclassified_px": [c[3], c[8]], "postcodes": figp(pcs[k])}
    missing_towns = []
    for town, ds in TOWNS.items():
        ks = ["d:" + d for d in ds.split()]
        have = [k for k in ks if k in cnt and cnt[k][0]]
        if len(have) != len(ks):
            missing_towns.append((town, [k for k in ks if k not in have]))
        if not have:
            areas["b:" + town] = {"flood": None, "surf": None}
            continue
        tot = [sum(cnt[k][i] for k in have) for i in range(9)]
        areas["b:" + town] = fig(tot)
        ptot = [sum(pcs[k][i] for k in have) for i in range(6)]
        detail["b:" + town] = {"districts": have, "pixels": tot[0], "surf_low": pct(tot[4], tot[0]),
                               "postcodes": figp(ptot)}
    nd = sum(1 for k in belt if areas[k]["flood"] is not None)
    nt = sum(1 for k in areas if k.startswith("b:") and areas[k]["flood"] is not None)
    say("coverage: districts %d of %d, towns %d of %d" % (nd, len(belt), nt, len(TOWNS)))
    say("towns with a district missing:", missing_towns)
    say("pixels with an unexpected colour (flood zones, surface water):",
        sum(c[3] for c in cnt.values()), sum(c[8] for c in cnt.values()),
        "; surface water 'Unavailable' pixels:", sum(c[7] for c in cnt.values()))
    over = sorted((round(a["flood"][0] + a["flood"][1], 1), k) for k, a in areas.items() if a["flood"] and a["flood"][0] + a["flood"][1] > 10)
    say("belt districts over the 10%% line: %d of %d; towns: %d of %d" % (
        sum(1 for _, k in over if k.startswith("d:")), nd, sum(1 for _, k in over if k.startswith("b:")), nt))

    # ---- validation on London -------------------------------------------------
    page = {"L:" + d["id"]: d.get("env") or {} for d in embedded("LHM_AREAS")["districts"]}
    val = {}

    def compare(label, mine, theirs_key, line=None):
        rows = [(k, mine[k], page[k][theirs_key]) for k in sorted(page) if page[k].get(theirs_key) and mine.get(k) and mine[k][0] is not None]
        res = {"n": len(rows)}
        for name, fa in (("medium", lambda v: v[0]), ("high", lambda v: v[1]), ("sum", lambda v: v[0] + v[1])):
            a = np.array([fa(r[1]) for r in rows], float); b = np.array([fa(r[2]) for r in rows], float)
            d = np.abs(a - b)
            res[name] = {"pearson": round(corr(a, b), 3), "spearman": round(corr(rank(a), rank(b)), 3),
                         "median_abs_diff": round(float(np.median(d)), 1), "p90_abs_diff": round(float(np.percentile(d, 90)), 1),
                         "mean_mine": round(float(a.mean()), 1), "mean_page": round(float(b.mean()), 1)}
        if line is not None:
            a = np.array([r[1][0] + r[1][1] for r in rows]); b = np.array([r[2][0] + r[2][1] for r in rows])
            res["line"] = {"page_over": int((b > line).sum()), "mine_over": int((a > line).sum()),
                           "page_over_mine_not": int(((b > line) & ~(a > line)).sum()),
                           "mine_over_page_not": int(((a > line) & ~(b > line)).sum())}
            res["flips"] = [(r[0][2:], round(r[1][0] + r[1][1], 1), r[2][0] + r[2][1]) for r in rows
                            if (r[1][0] + r[1][1] > line) != (r[2][0] + r[2][1] > line)]
        say(label, json.dumps(res))
        val[label] = res

    lon_area = {k: fig(c)["flood"] for k, c in cnt.items() if k.startswith("L:") and c[0]}
    lon_area_s = {k: fig(c)["surf"] for k, c in cnt.items() if k.startswith("L:") and c[0]}
    lon_pc = {k: figp(p)["flood"] for k, p in pcs.items() if k.startswith("L:") and p[0]}
    lon_pc_s = {k: figp(p)["surf"] for k, p in pcs.items() if k.startswith("L:") and p[0]}
    say("London districts measured:", len(lon_area), "of", len(page))
    compare("flood: area share vs page", lon_area, "flood", 10)
    compare("flood: home-postcode share vs page", lon_pc, "flood", 10)
    compare("surf: area share vs page", lon_area_s, "surf")
    compare("surf: home-postcode share vs page", lon_pc_s, "surf")

    # ---- cell-level look at the GLA classes -----------------------------------
    hexes = embedded("LHM_POINTS")["hex"]
    H = C["hex"]
    tab = {}
    for h, c in zip(hexes, H):
        if not c[0]:
            continue
        f2, f3 = 100.0 * c[1] / c[0], 100.0 * c[2] / c[0]
        s2, s3 = 100.0 * c[4] / c[0], 100.0 * c[5] / c[0]
        tab.setdefault(("flood", h[2]), []).append((f2, f3))
        tab.setdefault(("surf", h[3]), []).append((s2, s3))
    cells = {}
    for (what, cls), v in sorted(tab.items()):
        a = np.array(v)
        tot = a.sum(axis=1)
        cells["%s class %d" % (what, cls)] = {
            "cells": len(v), "mean_medium_pct": round(float(a[:, 0].mean()), 1), "mean_high_pct": round(float(a[:, 1].mean()), 1),
            "share_of_cells_with_any_medium_or_high": round(float((tot > 0).mean()) * 100, 1),
            "share_of_cells_more_than_half_covered": round(float((tot > 50).mean()) * 100, 1)}
        say("GLA cell", what, "class", cls, json.dumps(cells["%s class %d" % (what, cls)]))
    val["gla_cells_within_%dm_circle" % HEX_R] = cells
    val["gla_cells_measured"] = sum(1 for c in H if c[0])
    val["gla_cells_total"] = len(H)

    meta = {
        "source": [
            {"name": "Flood Map for Planning - Flood Zones", "publisher": "Environment Agency",
             "page": "https://environment.data.gov.uk/dataset/04532375-a198-476e-985e-0579a0a11b47",
             "service": FZ_WMS, "layer": FZ_LAYER, "version": "service style named Flood_Zones_2_3_Rivers_and_Sea_21_10_2026; catalogue record last modified 2026-10-21",
             "licence": "Open Government Licence (https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)",
             "attribution": "© Environment Agency copyright and/or database right 2025. All rights reserved."},
            {"name": "Risk of Flooding from Surface Water", "publisher": "Environment Agency",
             "page": "https://environment.data.gov.uk/dataset/b5aaa28d-6eb9-460e-8d6f-43caa71fbe0e",
             "service": SW_WMS, "layer": SW_LAYER, "version": "service style named rofsw_10_11_2026; catalogue record last modified 2026-11-10",
             "licence": "Open Government Licence (https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)",
             "attribution": "© Environment Agency copyright and/or database right 2025. All rights reserved."}],
        "downloaded": T.get("fetched"),
        "definitions": {
            "unit": "percent of the area inside the district outline drawn on the map (LHM_BELT geom), one decimal place; "
                    "towns are all their districts' pixels pooled (area-weighted); null = not measured",
            "flood": "[% of area in Flood Zone 2 only (between 1 in 1,000 and 1 in 100 a year from rivers, 1 in 200 from the sea, ignoring defences), "
                     "% of area in Flood Zone 3 (1 in 100 or more from rivers, 1 in 200 or more from the sea, ignoring defences)]",
            "surf": "[% of area in the Medium band (between 1 in 100 and 1 in 30 a year), % of area in the High band (1 in 30 or more a year)] "
                    "of Risk of Flooding from Surface Water, flood extent (any depth). The Low band (1 in 1,000 to 1 in 100) is not included; it is in flood_detail.json.",
            "method": "publisher's WMS sampled at %d m pixels on the British National Grid, anti-aliasing off; share of a district's pixels by class colour" % PX},
        "validation_on_london": val}
    dest = os.path.join(out, "..", "flood.json")
    json.dump({"meta": meta, "areas": areas}, open(dest, "w"), indent=1)
    json.dump(detail, open(os.path.join(out, "flood_detail.json"), "w"), indent=1)
    open(os.path.join(out, "report.txt"), "w").write("\n".join(lines) + "\n")
    say("wrote", os.path.normpath(dest))


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("fetch", "count", "report"):
        sys.exit(__doc__)
    {"fetch": cmd_fetch, "count": cmd_count, "report": cmd_report}[sys.argv[1]](os.path.abspath(sys.argv[2]))
