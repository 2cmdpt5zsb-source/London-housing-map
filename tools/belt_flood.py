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
a district with no pixels gets null.  A third layer, Risk of Flooding from Rivers
and Sea (takes defences into account), is counted too but only written to
flood_detail.json.  Flood zones are also split by the layer's flood_source
(river / sea / river and sea) because the London page figures turn out to track
the river-source zones only (see NOTES_flood.md).

Steps (each caches its result, so a rerun does not download again):
  python3 -I tools/belt_flood.py fetch   OUT   # WMS tiles -> OUT/dl/wms/{fz,sw,rs}/
  python3 -I tools/belt_flood.py count   OUT   # OUT/counts.json
  python3 -I tools/belt_flood.py check   OUT [keys]  # exact polygon areas for a few districts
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

# Flood zones are drawn with our own fill-only style (the standard WMS "sld_body" option) for two
# reasons.  (1) The published default style draws a grey hairline (#6e6e6e) round every polygon,
# which hides the class of the pixels under it.  (2) We need the zone AND the layer's own
# "flood_source" attribute (river / sea / river and sea), which the default style does not show.
# The colours below are ours and only label the classes; the filters use the publisher's attributes.
FZ_CLASSES = [  # code, flood_zone, flood_source, colour
    (1, "FZ2", "river", "#010101"), (2, "FZ2", "river and sea", "#020202"), (3, "FZ2", "sea", "#030303"),
    (4, "FZ3", "river", "#040404"), (5, "FZ3", "river and sea", "#050505"), (6, "FZ3", "sea", "#060606"),
    (7, "FZ2", "unknown", "#070707"), (8, "FZ3", "unknown", "#080808")]
FZ_ELSE = (9, "#090909")    # any zone/source value not listed above: counted as "unexpected" and reported
FZ_SLD = (
    '<StyledLayerDescriptor version="1.0.0" xmlns="http://www.opengis.net/sld" '
    'xmlns:ogc="http://www.opengis.net/ogc"><NamedLayer><Name>' + FZ_LAYER + '</Name>'
    '<UserStyle><FeatureTypeStyle>' + "".join(
        '<Rule><ogc:Filter><ogc:And><ogc:PropertyIsEqualTo><ogc:PropertyName>flood_zone</ogc:PropertyName>'
        '<ogc:Literal>%s</ogc:Literal></ogc:PropertyIsEqualTo><ogc:PropertyIsEqualTo>'
        '<ogc:PropertyName>flood_source</ogc:PropertyName><ogc:Literal>%s</ogc:Literal></ogc:PropertyIsEqualTo>'
        '</ogc:And></ogc:Filter><PolygonSymbolizer><Fill><CssParameter name="fill">%s</CssParameter></Fill>'
        '</PolygonSymbolizer></Rule>' % (z, src, col) for _, z, src, col in FZ_CLASSES)
    + '<Rule><ElseFilter/><PolygonSymbolizer><Fill><CssParameter name="fill">%s</CssParameter></Fill>'
      '</PolygonSymbolizer></Rule>' % FZ_ELSE[1]
    + '</FeatureTypeStyle></UserStyle></NamedLayer></StyledLayerDescriptor>')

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

# class codes.  Surface water and rivers-and-sea colours are the publisher's (GetStyles, saved in dl/).
FZ_COL = {(c, c, c): c for c in range(1, 9)}                               # see FZ_CLASSES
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


FZ_ITEMS = ("https://environment.data.gov.uk/spatialdata/flood-map-for-planning-flood-zones/ogc/features/v1/"
            "collections/Flood_Zones_2_3_Rivers_and_Sea/items")


def cmd_check(out, keys):
    """Cross-check of the pixel method: exact polygon areas from the publisher's OGC API Features
    service for a few districts, against the pixel shares in counts.json."""
    import pyproj
    from shapely.geometry import shape
    from shapely.ops import transform, unary_union
    areas, _ = load_areas()
    C = json.load(open(os.path.join(out, "counts.json")))
    back = pyproj.Transformer.from_crs(27700, 4326, always_xy=True)
    fwd = pyproj.Transformer.from_crs(4326, 27700, always_xy=True)
    os.makedirs(os.path.join(out, "dl", "vector"), exist_ok=True)
    res = {}
    for key in keys:
        g = [a[2] for a in areas if a[0] == key][0].buffer(0)
        x0, y0, x1, y1 = g.bounds
        lons, lats = back.transform([x0, x0, x1, x1], [y0, y1, y0, y1])
        bbox = "%.5f,%.5f,%.5f,%.5f" % (min(lons), min(lats), max(lons), max(lats))
        feats, start = [], 0
        while True:
            path = os.path.join(out, "dl", "vector", "%s_%d.geojson" % (key.replace(":", "_"), start))
            if not os.path.exists(path):
                url = FZ_ITEMS + "?f=application%2Fgeo%2Bjson&limit=500&startIndex=" + str(start) + "&bbox=" + bbox
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "belt-flood/1.0"}), timeout=300) as r:
                    open(path, "wb").write(r.read())
            j = json.load(open(path))
            feats += j["features"]
            start += len(j["features"])
            if not j["features"] or start >= j["numberMatched"]:
                break
        zone = {"FZ2": [], "FZ3": []}
        for f in feats:
            geom = transform(fwd.transform, shape(f["geometry"])).buffer(0)
            if geom.intersects(g):
                zone[f["properties"]["flood_zone"]].append(geom.intersection(g))
        u3 = unary_union(zone["FZ3"]); u2 = unary_union(zone["FZ2"]).difference(u3)
        c = C["areas"][key]
        res[key] = {"features": len(feats),
                    "exact": [round(100 * u2.area / g.area, 2), round(100 * u3.area / g.area, 2)],
                    "pixels": [round(100.0 * sum(c["fz"][i] for i in (1, 2, 3, 7)) / c["n"], 2),
                               round(100.0 * sum(c["fz"][i] for i in (4, 5, 6, 8)) / c["n"], 2)],
                    "km2_exact": round(g.area / 1e6, 3), "km2_pixels": round(c["n"] * PX * PX / 1e6, 3)}
        print(key, res[key], flush=True)
    json.dump(res, open(os.path.join(out, "vector_check.json"), "w"), indent=1)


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


FZ2_ALL, FZ3_ALL = (1, 2, 3, 7), (4, 5, 6, 8)      # every flood_source
FZ2_RIV, FZ3_RIV = (1,), (4,)                        # flood_source = "river" only


def share(c, kind, codes):
    return None if not c["n"] else round(100.0 * sum(c[kind][i] for i in codes) / c["n"], 1)


def figures(c):
    """The published figures for one area from its counts (works for pixels and for postcode points)."""
    if not c["n"]:
        return {"flood": None, "surf": None, "flood_river": None}
    return {"flood": [share(c, "fz", FZ2_ALL), share(c, "fz", FZ3_ALL)],
            "surf": [share(c, "sw", (2,)), share(c, "sw", (3,))],
            "flood_river": [share(c, "fz", FZ2_RIV), share(c, "fz", FZ3_RIV)]}


def more(c):
    if not c["n"]:
        return {}
    return {"flood_zone2_by_source": {"river": share(c, "fz", (1,)), "river and sea": share(c, "fz", (2,)),
                                      "sea": share(c, "fz", (3,)), "unknown": share(c, "fz", (7,))},
            "flood_zone3_by_source": {"river": share(c, "fz", (4,)), "river and sea": share(c, "fz", (5,)),
                                      "sea": share(c, "fz", (6,)), "unknown": share(c, "fz", (8,))},
            "surface_water_low_medium_high": [share(c, "sw", (1,)), share(c, "sw", (2,)), share(c, "sw", (3,))],
            "rivers_and_sea_with_defences_verylow_low_medium_high": [share(c, "rs", (5,)), share(c, "rs", (1,)),
                                                                     share(c, "rs", (2,)), share(c, "rs", (3,))]}


def pool(cs):
    t = {"n": sum(c["n"] for c in cs)}
    for k in ("fz", "sw", "rs"):
        t[k] = [sum(c[k][i] for c in cs) for i in range(10)]
    return t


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

    areas, detail = {}, {}
    belt = [k for k in cnt if k.startswith("d:")]
    for k in belt:
        c = cnt[k]
        areas[k] = figures(c)
        detail[k] = dict(more(c), pixels=c["n"], km2_from_pixels=round(c["n"] * C["px"] ** 2 / 1e6, 2),
                         km2_outline=round(C["area_m2"][k] / 1e6, 2),
                         home_postcodes=dict(figures(pcs[k]), n=pcs[k]["n"]))
    missing_towns = []
    for town, ds in TOWNS.items():
        ks = ["d:" + d for d in ds.split()]
        have = [k for k in ks if k in cnt and cnt[k]["n"]]
        if len(have) != len(ks):
            missing_towns.append((town, [k for k in ks if k not in have]))
        tot = pool([cnt[k] for k in have])
        areas["b:" + town] = figures(tot)
        ptot = pool([pcs[k] for k in have])
        detail["b:" + town] = dict(more(tot), districts=have, pixels=tot["n"],
                                   home_postcodes=dict(figures(ptot), n=ptot["n"]))
    nd = sum(1 for k in belt if areas[k]["flood"] is not None)
    nt = sum(1 for k in areas if k.startswith("b:") and areas[k]["flood"] is not None)
    say("coverage: districts %d of %d, towns %d of %d" % (nd, len(belt), nt, len(TOWNS)))
    say("towns with a district missing:", missing_towns)
    say("pixels with an unexpected colour (flood zones, surface water, rivers-and-sea):",
        [sum(c[k][OTHER] for c in cnt.values()) for k in ("fz", "sw", "rs")],
        "; 'Unavailable' pixels (surface water, rivers-and-sea):", [sum(c[k][4] for c in cnt.values()) for k in ("sw", "rs")],
        "; flood zone pixels with source 'unknown':", sum(c["fz"][7] + c["fz"][8] for c in cnt.values()))
    worst = max(abs(d["km2_from_pixels"] / d["km2_outline"] - 1) for k, d in detail.items() if k.startswith("d:"))
    say("largest gap between pixel area and outline area, belt districts: %.2f%%" % (100 * worst))
    for name in ("flood", "flood_river"):
        over = [k for k, a in areas.items() if a[name] and a[name][0] + a[name][1] > 10]
        say("belt over the 10%% line on '%s': districts %d of %d, towns %d of %d" % (
            name, sum(k.startswith("d:") for k in over), nd, sum(k.startswith("b:") for k in over), nt))
    say("belt districts where 'flood' and 'flood_river' differ by more than 1 point:",
        sorted(k[2:] for k in belt if areas[k]["flood"] and abs(sum(areas[k]["flood"]) - sum(areas[k]["flood_river"])) > 1))

    # ---- validation on London -------------------------------------------------
    page = {"L:" + d["id"]: d.get("env") or {} for d in embedded("LHM_AREAS")["districts"]}
    val = {}

    def compare(label, mine, mine_key, page_key, line=None, only=None):
        rows = [(k, mine[k][mine_key], page[k][page_key]) for k in sorted(page)
                if page[k].get(page_key) and mine.get(k) and mine[k][mine_key] is not None and (only is None or k in only)]
        res = {"n": len(rows)}
        for name, fa in (("medium", lambda v: v[0]), ("high", lambda v: v[1]), ("sum", lambda v: v[0] + v[1])):
            a = np.array([fa(r[1]) for r in rows], float); b = np.array([fa(r[2]) for r in rows], float)
            d = np.abs(a - b)
            res[name] = {"pearson": round(corr(a, b), 3), "spearman": round(corr(rank(a), rank(b)), 3),
                         "median_abs_diff": round(float(np.median(d)), 1), "p90_abs_diff": round(float(np.percentile(d, 90)), 1),
                         "mean_mine": round(float(a.mean()), 1), "mean_page": round(float(b.mean()), 1)}
        if line is not None:
            a = np.array([r[1][0] + r[1][1] for r in rows]); b = np.array([r[2][0] + r[2][1] for r in rows])
            res["over_%d_line" % line] = {"page_over": int((b > line).sum()), "mine_over": int((a > line).sum()),
                                          "page_over_mine_not": int(((b > line) & ~(a > line)).sum()),
                                          "mine_over_page_not": int(((a > line) & ~(b > line)).sum()),
                                          "flips": int(((a > line) != (b > line)).sum())}
            # which cut on our measure agrees best with the page's "more than 10" (diagnostic only)
            best = min((int(((a > t) != (b > line)).sum()), t) for t in [x / 2 for x in range(0, 41)])
            res["cut_on_mine_that_best_matches_page_line"] = {"cut": best[1], "flips": best[0]}
            res["flipped"] = [[r[0][2:], round(r[1][0] + r[1][1], 1), r[2][0] + r[2][1]] for r in rows
                              if (r[1][0] + r[1][1] > line) != (r[2][0] + r[2][1] > line)]
        say(label, json.dumps({k: v for k, v in res.items() if k != "flipped"}))
        val[label] = res

    lon = {k: figures(c) for k, c in cnt.items() if k.startswith("L:")}
    lonp = {k: figures(c) for k, c in pcs.items() if k.startswith("L:")}
    inland = {k for k, c in cnt.items() if k.startswith("L:") and c["n"] and 100.0 * sum(c["fz"][i] for i in (2, 3, 5, 6)) / c["n"] < 1}
    say("London districts measured:", sum(1 for v in lon.values() if v["flood"]), "of", len(page),
        "; with a flood figure on the page:", sum(1 for v in page.values() if v.get("flood")),
        "; with under 1% of area in sea or river-and-sea zones:", len(inland))
    compare("flood, all sources, area share vs page", lon, "flood", "flood", 10)
    compare("flood, river source only, area share vs page", lon, "flood_river", "flood", 10)
    compare("flood, all sources, area share vs page, districts with under 1% sea-source zones", lon, "flood", "flood", 10, inland)
    compare("flood, all sources, home-postcode share vs page", lonp, "flood", "flood", 10)
    compare("flood, river source only, home-postcode share vs page", lonp, "flood_river", "flood", 10)
    compare("surface water, area share vs page", lon, "surf", "surf")
    compare("surface water, home-postcode share vs page", lonp, "surf", "surf")
    zero = sorted(k[2:] for k in page if page[k].get("flood") == [0, 0] and lon[k]["flood"] and sum(lon[k]["flood"]) > 50)
    say("London districts the page shows as [0, 0] where more than half the area is in Flood Zone 2 or 3:", len(zero), zero)
    val["page_zero_but_over_half_in_flood_zones"] = zero

    # ---- cell-level look at the GLA classes -----------------------------------
    hexes = embedded("LHM_POINTS")["hex"]
    cells = {}
    for what, col, kind, med, high in (("flood, all sources", 2, "fz", FZ2_ALL, FZ3_ALL), ("flood, river only", 2, "fz", FZ2_RIV, FZ3_RIV),
                                       ("surface water", 3, "sw", (2,), (3,))):
        for cls in (0, 1, 2):
            rows = [c for h, c in zip(hexes, C["hex"]) if h[col] == cls and c["n"]]
            m = np.array([100.0 * sum(c[kind][i] for i in med) / c["n"] for c in rows])
            hi = np.array([100.0 * sum(c[kind][i] for i in high) / c["n"] for c in rows])
            cells["%s: GLA class %d" % (what, cls)] = r = {
                "cells": len(rows), "mean_pct_medium": round(float(m.mean()), 1), "mean_pct_high": round(float(hi.mean()), 1),
                "pct_of_cells_with_none": round(100 * float(((m + hi) == 0).mean()), 1),
                "pct_of_cells_over_half_covered": round(100 * float(((m + hi) > 50).mean()), 1)}
            say("GLA cells,", what, "class", cls, json.dumps(r))
    val["gla_cells_measured_within_%d_m_of_centre" % HEX_R] = cells
    try:
        val["pixel_method_vs_exact_polygons"] = json.load(open(os.path.join(out, "vector_check.json")))
    except FileNotFoundError:
        pass

    lic = "Open Government Licence (https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/)"
    att = "© Environment Agency copyright and/or database right 2025. All rights reserved."
    meta = {
        "source": [
            {"name": "Flood Map for Planning - Flood Zones", "publisher": "Environment Agency",
             "page": "https://environment.data.gov.uk/dataset/04532375-a198-476e-985e-0579a0a11b47",
             "service": FZ_WMS, "layer": FZ_LAYER,
             "version": "service default style is named Flood_Zones_2_3_Rivers_and_Sea_21_10_2026; catalogue record 'modified' 2026-10-21",
             "licence": lic, "attribution": att},
            {"name": "Risk of Flooding from Surface Water", "publisher": "Environment Agency",
             "page": "https://environment.data.gov.uk/dataset/b5aaa28d-6eb9-460e-8d6f-43caa71fbe0e",
             "service": SW_WMS, "layer": SW_LAYER,
             "version": "service default style is named rofsw_10_11_2026; catalogue record 'modified' 2026-11-10",
             "licence": lic, "attribution": att},
            {"name": "Risk of Flooding from Rivers and Sea (only in flood_detail.json)", "publisher": "Environment Agency",
             "page": "https://environment.data.gov.uk/dataset/96ab4342-82c1-4095-87f1-0082e8d84ef1",
             "service": RS_WMS, "layer": RS_LAYER,
             "version": "service default style is named rofrs_4band_15_12_2026; catalogue record 'modified' 2026-12-15",
             "licence": lic, "attribution": att}],
        "version": "Flood Zones 21 October 2026; Risk of Flooding from Surface Water 10 November 2026",
        "downloaded": T.get("fetched"),
        "definitions": {
            "unit": "percent of the area inside the district outline drawn on the map (LHM_BELT geom), one decimal place. "
                    "Towns pool the pixels of all their districts (so they are area-weighted). null = not measured.",
            "flood": "[% of area in Flood Zone 2 only, % of area in Flood Zone 3], rivers and sea, every flood_source. "
                     "Flood Zone 3 = 1 in 100 or greater annual chance from rivers, or 1 in 200 or greater from the sea; "
                     "Flood Zone 2 = between that and 1 in 1,000; both ignore flood defences. Water surfaces inside an outline count.",
            "flood_river": "the same two shares counting only polygons whose flood_source is 'river' (not 'sea', 'river and sea' or 'unknown'). "
                           "This is the variant that tracks the London page figures best; see NOTES_flood.md.",
            "surf": "[% of area in the Medium band, % of area in the High band] of Risk of Flooding from Surface Water, flood extent at any depth. "
                    "High = 3.3% (1 in 30) or greater chance a year; Medium = between 1% (1 in 100) and 3.3%. The Low band is not included.",
            "method": "the publisher's Web Map Service drawn at %d m pixels on the British National Grid with anti-aliasing off; "
                      "share of a district's pixels in each class" % PX},
        "validation_on_london": val}
    dest = os.path.join(out, "..", "flood.json")
    json.dump({"meta": meta, "areas": areas}, open(dest, "w"), indent=1, ensure_ascii=False)
    json.dump(detail, open(os.path.join(out, "flood_detail.json"), "w"), indent=1)
    open(os.path.join(out, "report.txt"), "w").write("\n".join(lines) + "\n")
    say("wrote", os.path.normpath(dest))


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("fetch", "count", "report", "check"):
        sys.exit(__doc__)
    if sys.argv[1] == "check":
        cmd_check(os.path.abspath(sys.argv[2]), sys.argv[3:] or ["d:AL1", "d:RG1", "d:CB4", "d:SL6", "d:BN3", "L:E5", "L:SE16"])
    else:
        {"fetch": cmd_fetch, "count": cmd_count, "report": cmd_report}[sys.argv[1]](os.path.abspath(sys.argv[2]))
