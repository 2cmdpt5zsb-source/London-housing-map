"""Who lives in the homes of each area, from Census 2021 (ONS via Nomis bulk files, Open Government Licence v3):
tenure (TS054), home type (TS044), cars (TS045), household size (TS017), household composition (TS003).
Neighbourhood (LSOA) counts are shared between postcode districts by the split of each neighbourhood's home
postcodes; London boroughs use the council name at the start of each neighbourhood's name; towns add their districts.
Output values are whole percentages of households: [own, private rent, social rent, flats, no car, one person, with dependent children].
Usage: python3 -I census_homes.py <folder with the unzipped tsNNN folders> <pc_geo.json> <index.html> [--write]"""
import csv, json, sys, collections, os
d, pcf, index = sys.argv[1:4]; s = open(index, encoding="utf-8").read()
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from commuter_towns import TOWNS
def blob(tag): i = s.index(tag); return json.JSONDecoder().raw_decode(s[s.index("{", i):])[0]
def table(t, pick):
    out = {}; names = {}
    for r in csv.DictReader(open(f"{d}/{t}/census2021-{t}-lsoa.csv", encoding="utf-8-sig")):
        ks = list(r); tot = float(r[ks[3]]); out[r["geography code"]] = [tot] + [sum(float(r[k]) for k in ks[4:] if f(k)) for f in pick]; names[r["geography code"]] = r["geography"]
    return out, names
T54, NM = table("ts054", [lambda k: k in ("Tenure of household: Owned", "Tenure of household: Shared ownership"), lambda k: k == "Tenure of household: Private rented", lambda k: k == "Tenure of household: Social rented"])
T44, _ = table("ts044", [lambda k: "flats" in k or "converted" in k or "commercial" in k])
T45, _ = table("ts045", [lambda k: "No cars" in k])
T17, _ = table("ts017", [lambda k: " 1 person" in k])
T03, _ = table("ts003", [lambda k: k.split(";")[0].endswith("ependent children") and "non-dependent" not in k])
pc = json.load(open(pcf)); split = collections.defaultdict(collections.Counter)
for p, v in pc.items():
    if v and v[0]: split[v[0]][p.split(" ")[0]] += 1
acc = collections.defaultdict(lambda: [0.0] * 14)   # pairs of (count, total) for the seven measures
def add(key, l, w):
    a = acc[key]; rows = [(T54, 1), (T54, 2), (T54, 3), (T44, 1), (T45, 1), (T17, 1), (T03, 1)]
    for i, (T, j) in enumerate(rows):
        if l in T: a[2 * i] += w * T[l][j]; a[2 * i + 1] += w * T[l][0]
A = blob("window.LHM_AREAS="); B = blob("window.LHM_BELT=")
boroughs = {b["name"] for b in A["boroughs"]}; dset = {x["id"] for x in A["districts"]} | {x["id"] for x in B["districts"]}
for l, c in split.items():
    n = sum(c.values())
    for o, k in c.items():
        if o in dset: add("d:" + o, l, k / n)
for l, name in NM.items():
    b = name.rsplit(" ", 1)[0]
    if b in boroughs and l.startswith("E01"): add("b:" + b, l, 1)
for t, ds in TOWNS.items():
    for o in ds.split():
        a = acc.get("d:" + o)
        if a: acc["b:" + t] = [x + y for x, y in zip(acc["b:" + t], a)]
out = {k: [round(100 * a[2 * i] / a[2 * i + 1]) for i in range(7)] for k, a in acc.items() if a[1] >= 200}
print(len(out), "areas;", sum(k[0] == "d" for k in out), "districts of", len(dset))
for k in ("d:SE15", "b:Southwark", "d:AL1", "b:St Albans", "d:EC4R", "b:Bromley"): print(k, out.get(k))
if "--write" in sys.argv:
    tag = "window.LHM_CENSUS="; v = json.dumps({"areas": out}, separators=(",", ":"))
    if tag in s: i = s.index(tag); j = s.index("{", i); n = json.JSONDecoder().raw_decode(s[j:])[1]; s = s[:j] + v + s[j + n:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + "<script>" + tag + v + ";</script>\n" + s[a:]
    open(index, "w", encoding="utf-8").write(s); print("written")
