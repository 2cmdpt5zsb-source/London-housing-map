"""Lower-end market rents by Broad Rental Market Area (BRMA), from the Valuation Office Agency's Local Housing Allowance tables.
Table 2 lists the 30th percentile weekly rent (three in ten lettings cost this or less) for five sizes, from twelve months of
lettings to the end of September 2025. Each area on the map (London and commuter belt) is assigned the BRMA its centre falls in,
using the VOA boundary file (GML, British National Grid). Weekly rents are turned into monthly (x 52 / 12) and rounded to £1.
Embeds window.LHM_LOWRENT. Usage: python3 lha_rent.py <LHA_TABLES.xlsx> <BRMA.gml> <index.html> [--write]"""
import json, re, sys, openpyxl
from shapely.geometry import Polygon, Point
from pyproj import Transformer
xlsx, gml, index = sys.argv[1:4]; s = open(index, encoding="utf-8").read(); dec = json.JSONDecoder()
rows = list(openpyxl.load_workbook(xlsx, read_only=True)["Table 2"].iter_rows(values_only=True))
assert "30th Percentile" in str(rows[0][1]) and rows[1][:6] == ("BRMA", "CAT A", "CAT B", "CAT C", "CAT D", "CAT E"), rows[:2]
RENT = {r[0]: [round(float(v) * 52 / 12) for v in r[1:6]] for r in rows[2:] if r[0] and r[1] is not None}
g = open(gml, encoding="utf-8", errors="replace").read(); polys = []
for m in re.finditer(r"<gml:featureMember>(.*?)</gml:featureMember>", g, re.S):
    name = re.search(r"<fme:Name>(.*?)</fme:Name>", m.group(1)).group(1).replace("&amp;", "&")
    for ring in re.findall(r"<gml:exterior>.*?<gml:posList>(.*?)</gml:posList>", m.group(1), re.S):
        v = list(map(float, ring.split())); polys.append((name, Polygon(list(zip(v[0::2], v[1::2])))))
print("BRMAs with rents", len(RENT), "boundary names", len({n for n, _ in polys}), "names without a rent:", sorted({n for n, _ in polys} - set(RENT))[:10])
tr = Transformer.from_crs(4326, 27700, always_xy=True)
def brma(lat, lon):
    p = Point(*tr.transform(lon, lat)); hit = [n for n, poly in polys if poly.contains(p)]
    return hit[0] if hit else None
def centre(a):
    if a.get("c"): return a["c"][0], a["c"][1]
    pts = [p for poly in a["geom"] for ring in poly for p in ring]; return sum(p[1] for p in pts) / len(pts), sum(p[0] for p in pts) / len(pts)
areas = {}; miss = []
for blob, lists in (("LHM_AREAS", (("districts", "d:"), ("boroughs", "b:"))), ("LHM_BELT", (("districts", "d:"), ("towns", "b:")))):
    D = dec.raw_decode(s[s.index("{", s.index("window." + blob + "=")):])[0]
    for key, pre in lists:
        for a in D[key]:
            n = brma(*centre(a)); k = pre + (a.get("id") or a.get("name"))
            if n and n in RENT: areas[k] = n
            else: miss.append(k)
print("areas placed", len(areas), "not placed", miss[:12])
for k in ("d:AL1", "d:RG1", "d:GU21", "d:SW4", "b:Reading", "b:Lambeth", "d:CM1"): print(k, areas.get(k), RENT.get(areas.get(k)))
used = sorted(set(areas.values())); out = {"asat": "12 months to September 2025", "brma": {n: RENT[n] for n in used}, "areas": areas}
if "--write" in sys.argv:
    tag = "<script>window.LHM_LOWRENT="; blob = tag + json.dumps(out, separators=(",", ":"), ensure_ascii=False) + ";</script>\n"
    if tag in s: i = s.index(tag); s = s[:i] + blob + s[s.index("</script>\n", i) + 10:]
    else: i = s.index("<script>window.LHM_COUNCIL="); s = s[:i] + blob + s[i:]
    open(index, "w", encoding="utf-8").write(s); print("written", len(blob), "bytes")
