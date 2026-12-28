"""Builds the commuter belt data and writes it into index.html as window.LHM_BELT.

Inputs (downloaded, not kept in the repository; see data/SOURCES.md):
  pp/pp-YYYY.csv   Land Registry Price Paid yearly files 2015 to 2026, cut down to the needed columns
  poly/XX.geojson  postcode district outlines
  centres.json     centre of where homes sold in each district, and its main council (from Postcodes.io)
  tt.json          journey times from journeys.py
Usage: python3 build_commuter.py <work dir> <index.html>
The London data in index.html is not read or changed.
"""
import csv, json, sys, collections, statistics, math, re
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
from shapely.validation import make_valid
from commuter_towns import TOWNS
from price_stats import area_stats

work, index = sys.argv[1], sys.argv[2]
DIST = {d: t for t, ds in TOWNS.items() for d in ds.split()}
centres = json.load(open(f"{work}/work/centres.json"))
tt = json.load(open(f"{work}/work/tt.json"))

# ---- sold prices
rows = collections.defaultdict(list); recent = collections.defaultdict(list)
cap = lambda s: " ".join(w[:1].upper() + w[1:].lower() for w in s.split())
for y in range(2015, 2027):
    for price, date, pc, typ, new, ten, paon, saon, street, cat in csv.reader(open(f"{work}/pp/pp-{y}.csv")):
        oc = pc.split(" ")[0]
        if oc not in DIST or cat != "A" or typ not in "DSTF": continue
        if new == "N": rows[oc].append((int(price), date, pc, typ, ten))
        if date >= "2025-10-01":
            recent[oc].append((date, [date[:7], int(price), typ, cap(", ".join(x for x in (saon, (paon + ("," if paon and not any(ch.isdigit() for ch in paon) else "") + " " + street).strip()) if x)), pc, 1 if new == "Y" else 0, ten]))

# ---- outlines
def geom_of(g):
    g = make_valid(g).simplify(0.0003)
    polys = [g] if g.geom_type == "Polygon" else [p for p in getattr(g, "geoms", []) if p.geom_type == "Polygon"]
    polys = [p for p in polys if p.area > 2e-6]
    return [[[[round(x, 4), round(y, 4)] for x, y in ring.coords] for ring in [p.exterior, *p.interiors]] for p in polys]
def km2(g, lat): return round(g.area * 111.2 * 111.2 * math.cos(math.radians(lat)), 1)
shapes = {}
for area in sorted({re.match(r"[A-Z]+", d).group(0) for d in DIST}):
    for f in json.load(open(f"{work}/poly/{area}.geojson"))["features"]:
        if f["properties"]["name"] in DIST: shapes[f["properties"]["name"]] = make_valid(shape(f["geometry"]))
missing = sorted(set(DIST) - set(shapes))
if missing: sys.exit("no outline for: " + ", ".join(missing))

def median_tt(recs):
    out = {}
    for k in recs[0]["tt"] if recs else []:
        v = sorted(r["tt"][k] for r in recs if r["tt"].get(k) is not None)
        if v: out[k] = v[(len(v) - 1) // 2] if len(v) % 2 else (v[len(v) // 2 - 1] + v[len(v) // 2]) // 2
    return out

districts, towns, sales = [], [], {}
for oc in sorted(DIST, key=lambda d: (re.match(r"[A-Z]+", d).group(0), int(re.search(r"\d+", d).group(0)))):
    now, h = area_stats(rows[oc]); c = centres[oc]; j = tt.get(oc, {"tt": {}})
    d = {"id": oc, "b": DIST[oc], "cb": 1, "la": c["la"], "geom": geom_of(shapes[oc]), "now": now, "h": h,
         "tt": {k: v for k, v in j["tt"].items() if v is not None}, "c": c["c"], "km2": km2(shapes[oc], c["c"][0])}
    if j.get("station"): d["stn"] = j["station"]
    if j.get("from_station"): d["fs"] = 1
    districts.append(d)
    sales[oc] = [r for _, r in sorted(recent[oc], key=lambda x: x[0], reverse=True)[:60]]
for town, ds in TOWNS.items():
    ds = ds.split(); now, h = area_stats([r for d in ds for r in rows[d]]); now.pop("sec", None)
    g = unary_union([shapes[d].buffer(0.0004) for d in ds]).buffer(-0.0004)
    n = [len(rows[d]) for d in ds]; lat = sum(centres[d]["c"][0] * w for d, w in zip(ds, n)) / sum(n); lon = sum(centres[d]["c"][1] * w for d, w in zip(ds, n)) / sum(n)
    la = collections.Counter({centres[d]["la"]: 0 for d in ds})
    for d, w in zip(ds, n): la[centres[d]["la"]] += w
    recs = [tt[d] for d in ds if d in tt]
    towns.append({"name": town, "cb": 1, "la": la.most_common(1)[0][0], "geom": geom_of(g), "now": now, "h": h, "tt": median_tt(recs),
                  "fs": 1 if any(r.get("from_station") for r in recs) else 0, "c": [round(lat, 4), round(lon, 4)], "km2": km2(g, lat)})

belt = {"towns": towns, "districts": districts, "sales": sales}
json.dump(belt, open(f"{work}/work/belt.json", "w"), separators=(",", ":"))
js = "<script>window.LHM_BELT=" + json.dumps(belt, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/") + ";</script>\n"
s = open(index, encoding="utf-8").read()
a = s.find("<script>window.LHM_BELT=")
if a >= 0: s = s[:a] + js + s[s.index("</script>\n", a) + 10:]
else:
    a = s.index("<script>window.LHM_AREAS="); s = s[:a] + js + s[a:]
open(index, "w", encoding="utf-8").write(s)
print(len(districts), "districts,", len(towns), "towns,", round(len(js) / 1e6, 2), "MB;", sum(1 for d in districts if d["now"]["A"][0] is None), "districts without a price;",
      sum(1 for d in districts if not d["tt"]), "without journeys;", sum(1 for d in districts if d.get("fs")), "planned from the station")
