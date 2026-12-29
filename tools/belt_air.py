"""Fine-particle air pollution (PM2.5) for commuter-belt districts and towns, and the same measure for London districts.
Source: Defra Pollution Climate Mapping (PCM) modelled background annual mean PM2.5, 1 km grid, from
https://uk-air.defra.gov.uk/data/pcm-data (file mappm25<year>g.csv: total PM2.5, gravimetric units, ug/m3; cell centres on the
British National Grid). Each home postcode takes the value of the 1 km cell it falls in; a district or town figure is the
mean over its home postcodes, plus the share of home postcodes above 10 ug/m3 (England's legal annual mean target for 2040)
and above 5 ug/m3 (WHO 2021 guideline). Postcodes in cells with no modelled value (coastal 'MISSING') are left out and counted.
Nothing is written to index.html: this script only writes air.json and prints the London comparison.
Usage: python3 -I belt_air.py <pcm csv> <pc_geo.json> <index.html> <out air.json> [year]
"""
import csv, json, sys, collections, statistics
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from commuter_towns import TOWNS
from pyproj import Transformer
pcm, geo_path, index, out = sys.argv[1:5]
MIN_PC = 30                                   # fewer home postcodes with a value than this: figure is null
rows = list(csv.reader(open(pcm, encoding="utf-8-sig")))
head = [r[0] for r in rows[:4]]; col = rows[5]; assert col[:3] == ["gridcode", "x", "y"], col
year = int(head[1]); assert head[0].lower().replace(".", "") == "pm25" and head[2] == "annual mean" and head[3] == "ug m-3", head
grid, missing_cells = {}, 0
for r in rows[6:]:
    if len(r) < 4 or not r[1]: continue
    try: grid[(int(r[1]) // 1000, int(r[2]) // 1000)] = float(r[3])
    except ValueError: missing_cells += 1    # 'MISSING'
geo = json.load(open(geo_path)); pcs = [(k, v) for k, v in geo.items() if v and v[1] is not None]
tr = Transformer.from_crs(4326, 27700, always_xy=True)
E_, N_ = tr.transform([v[2] for _, v in pcs], [v[1] for _, v in pcs])
vals = collections.defaultdict(list); nov = collections.Counter()
for (pc, _), e, n in zip(pcs, E_, N_):
    d = pc.split(" ")[0]; v = grid.get((int(e) // 1000, int(n) // 1000))
    if v is None: nov[d] += 1
    else: vals[d].append(v)
def fig(ds):
    v = [x for d in ds for x in vals.get(d, [])]; miss = sum(nov[d] for d in ds)
    if len(v) < MIN_PC: return {"pm25": None, "over10": None, "over5": None, "n": len(v), "no_value": miss}
    return {"pm25": round(sum(v) / len(v), 1), "over10": round(100 * sum(x > 10 for x in v) / len(v), 1),
            "over5": round(100 * sum(x > 5 for x in v) / len(v), 1), "min": round(min(v), 1), "max": round(max(v), 1), "n": len(v), "no_value": miss}
areas = {}
for t, ds in TOWNS.items():
    for d in ds.split(): areas["d:" + d] = fig([d])
    areas["b:" + t] = fig(ds.split())
txt = open(index, encoding="utf-8").read(); i = txt.index("window.LHM_AREAS=") + 17
london = json.JSONDecoder().raw_decode(txt, i)[0]["districts"]
lon = {}
for a in london:
    f = fig([a["id"]]); f["gla_pm"] = (a.get("env") or {}).get("pm"); lon[a["id"]] = f
meta = {"source": "Defra / UK-AIR, Pollution Climate Mapping (PCM) modelled background pollution data, PM2.5 annual mean, 1 km grid",
        "url": f"https://uk-air.defra.gov.uk/datastore/pcm/mappm25{year}g.csv", "listing": "https://uk-air.defra.gov.uk/data/pcm-data",
        "licence": "Open Government Licence v3.0 (as stated on uk-air.defra.gov.uk/data/gis-licences); attribution: (c) Crown copyright Defra via uk-air.defra.gov.uk",
        "year": year, "file_header": head, "component": "total PM2.5 (not the anthropogenic-only component), gravimetric units",
        "downloaded": "2026-12-29",
        "definitions": {"pm25": "mean over home postcodes of the modelled annual mean PM2.5 (ug/m3) of the 1 km cell each postcode falls in",
                        "over10": "% of home postcodes in cells above 10 ug/m3 (England 2040 annual mean target)",
                        "over5": "% of home postcodes in cells above 5 ug/m3 (WHO 2021 annual guideline)",
                        "n": "home postcodes with a value", "no_value": "home postcodes in cells with no modelled value (left out)",
                        "null": f"fewer than {MIN_PC} home postcodes with a value"}}
json.dump({"meta": meta, "areas": areas, "london": lon}, open(out, "w"), separators=(",", ":"))
# ---- report
dk = [k for k in areas if k[0] == "d"]; bk = [k for k in areas if k[0] == "b"]
print("PCM year", year, "cells with value", len(grid), "MISSING cells", missing_cells)
print("belt districts", len(dk), "with figure", sum(areas[k]["pm25"] is not None for k in dk), "| towns", len(bk), "with figure", sum(areas[k]["pm25"] is not None for k in bk))
print("belt postcodes with no value:", sum(areas[k]["no_value"] for k in dk), {k: areas[k]["no_value"] for k in dk if areas[k]["no_value"]})
bv = sorted((areas[k]["pm25"], k) for k in dk if areas[k]["pm25"] is not None)
print("belt district pm25 min/median/max", bv[0], statistics.median(v for v, _ in bv), bv[-1])
print("belt districts with any postcode over 10:", [(k, areas[k]["over10"]) for k in dk if areas[k]["over10"]], "| all over 5:", sum(areas[k]["over5"] == 100 for k in dk if areas[k]["over5"] is not None))
L = [(k, v) for k, v in lon.items() if v["pm25"] is not None]
lv = sorted((v["pm25"], k) for k, v in L); print("London districts with figure", len(L), "of", len(lon), "pm25 min/median/max", lv[0], statistics.median(v for v, _ in lv), lv[-1])
print("London districts with any postcode over 10:", sum(v["over10"] > 0 for _, v in L), "| all over 5:", sum(v["over5"] == 100 for _, v in L))
P = [(v["pm25"], v["gla_pm"][1], k) for k, v in L if v["gla_pm"]]
print("London with GLA pm:", len(P), "GLA pm[1]>0:", sum(g > 0 for _, g, _ in P), "GLA pm[1]==100:", sum(g == 100 for _, g, _ in P))
def spearman(a, b):
    def rk(x):
        o = sorted(range(len(x)), key=lambda i: x[i]); r = [0.0] * len(x); i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and x[o[j + 1]] == x[o[i]]: j += 1
            for k in range(i, j + 1): r[o[k]] = (i + j) / 2
            i = j + 1
        return r
    return statistics.correlation(rk(a), rk(b))
print("Pearson r (PCM mean vs GLA pm[1])", round(statistics.correlation([p for p, _, _ in P], [float(g) for _, g, _ in P]), 3), "Spearman", round(spearman([p for p, _, _ in P], [float(g) for _, g, _ in P]), 3))
for lo, hi in [(0, 0), (1, 24), (25, 74), (75, 99), (100, 100)]:
    s = [p for p, g, _ in P if lo <= g <= hi]
    if s: print(f"  GLA pm[1] {lo}-{hi}%: n={len(s)} PCM mean range {min(s)}-{max(s)} median {statistics.median(s)}")
# which single PCM cut-off on postcode values best reproduces GLA's 'share above the threshold'
allv = {k: vals[k] for k, v in L if v["gla_pm"]}
best = []
for c in [x / 10 for x in range(60, 121)]:
    diff = [abs(100 * sum(x > c for x in allv[k]) / len(allv[k]) - g) for _, g, k in P]
    best.append((round(statistics.mean(diff), 2), c))
print("PCM cut-off (ug/m3) whose share-above best matches GLA pm[1] (mean abs diff, cut-off), best 5:", sorted(best)[:5])
