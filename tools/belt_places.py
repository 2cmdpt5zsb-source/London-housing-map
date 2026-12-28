"""Stations, supermarkets and state schools for the commuter belt, in the same form the map already holds for London.
Stations:     NaPTAN rail station entries (stop type RLY).
Supermarkets: Food Standards Agency register, "Retailers - supermarkets/hypermarkets", kept only for the large chains the
              London list uses. Downloaded for each commuter district's main council, so a shop just over a council
              boundary can be missing and the distance near that edge overstated.
Schools:      Ofsted monthly management information, state-funded schools, latest inspections as at 31 August 2026 (the
              month London's schools are from), primary and secondary phases, rated by school_rating.py.
For each district and town: the median, over its home postcodes, of the straight-line distance to the nearest of each kind,
rounded to 10 m, and a count of each kind in the district. As a check the same sum is run for London districts with the
points already in the map and compared with the figures already in the map.
Usage: python3 belt_places.py <work dir> <index.html> [--write]
"""
import csv, json, math, re, subprocess, sys, collections, statistics
sys.path.insert(0, __file__.rsplit("/", 1)[0]); import school_rating; from commuter_towns import TOWNS
work, index = sys.argv[1], sys.argv[2]
s = open(index, encoding="utf-8").read()
def blob(tag):
    i = s.index(tag); return json.JSONDecoder().raw_decode(s[s.index("{", i):])[0]
A, P = blob("window.LHM_AREAS="), blob("window.LHM_POINTS=")
geo = {k: v for k, v in json.load(open(f"{work}/crime/pc_geo.json")).items() if v}
belt = {d for ds in TOWNS.values() for d in ds.split()}
homes = collections.defaultdict(list)
for pc, (_, la, lo) in geo.items(): homes[pc.split(" ")[0]].append((la, lo))
KX = 111.32 * math.cos(math.radians(51.5)); KY = 110.57
def dist(a, b, c, d): return math.hypot((b - d) * KX, (a - c) * KY) * 1000
class Grid:
    def __init__(self, pts, cell=0.03):
        self.c = cell; self.g = collections.defaultdict(list)
        for p in pts: self.g[(int(p[0] // cell), int(p[1] // cell))].append(p)
    def nearest(self, la, lo):
        i, j = int(la // self.c), int(lo // self.c); best = None
        for ring in range(0, 40):     # far enough that no home is ever dropped for being remote
            for a in range(i - ring, i + ring + 1):
                for b in range(j - ring, j + ring + 1):
                    if max(abs(a - i), abs(b - j)) != ring: continue
                    for p in self.g.get((a, b), ()):
                        d = dist(la, lo, p[0], p[1])
                        if best is None or d < best: best = d
            if best is not None and best <= ring * self.c * 69000 * 0.999: break     # nothing in a wider ring can be closer
        return best
def median_to(grid, pcs):
    v = [grid.nearest(la, lo) for la, lo in pcs]; v = [x for x in v if x is not None]
    return round(statistics.median(v) / 10) * 10 if v else None
# ---- check the method against London's existing figures
chk = {"st": Grid([(x[1], x[2]) for x in P["stations"]]), "sup": Grid([(x[1], x[2]) for x in P["supermarkets"]]), "pri": Grid([(x[4], x[5]) for x in P["schools"] if x[1] == "P"]),
       "secG": Grid([(x[4], x[5]) for x in P["schools"] if x[1] == "S" and x[2] >= 3])}
for k, g in chk.items():
    diffs = [abs(median_to(g, homes[d["id"]]) - d["am"][k]) for d in A["districts"][::4] if d["id"] in homes and d["am"].get(k) is not None]
    print("London check", k, "| districts", len(diffs), "| median difference", statistics.median(diffs), "m | within 30 m:", sum(1 for x in diffs if x <= 30))
# ---- commuter-belt points
lat0, lat1 = min(v[1] for k, v in geo.items() if k.split(" ")[0] in belt) - .08, max(v[1] for k, v in geo.items() if k.split(" ")[0] in belt) + .08
lon0, lon1 = min(v[2] for k, v in geo.items() if k.split(" ")[0] in belt) - .12, max(v[2] for k, v in geo.items() if k.split(" ")[0] in belt) + .12
inbox = lambda la, lo: lat0 <= la <= lat1 and lon0 <= lo <= lon1
old_st = {(round(x[1], 3), round(x[2], 3)) for x in P["stations"]}
stations = []
for r in csv.DictReader(open(f"{work}/work/naptan910.csv", encoding="utf-8-sig")):
    if r["StopType"] == "RLY" and r["Status"] == "active" and r["Latitude"]:
        la, lo = round(float(r["Latitude"]), 5), round(float(r["Longitude"]), 5)
        if inbox(la, lo): stations.append([re.sub(r" Rail Station$", "", r["CommonName"]), la, lo, ["national-rail"]])
BRAND = [("Tesco", r"\btesco"), ("Sainsbury's", r"sainsbury"), ("Co-op", r"\bco[- ]?op\b|co-operative|cooperative"), ("M&S", r"\bm ?& ?s\b|marks (&|and) spencer"), ("Lidl", r"\blidl"), ("Iceland", r"\biceland"),
         ("Waitrose", r"waitrose"), ("Asda", r"\basda"), ("Aldi", r"\baldi\b"), ("Morrisons", r"morrison"), ("Budgens", r"budgens"), ("Farmfoods", r"farmfoods"), ("Whole Foods", r"whole foods"), ("Costco", r"costco"), ("Amazon Fresh", r"amazon fresh")]
def brand(n):
    for b, rx in BRAND:
        if re.search(rx, n, re.I): return b
fsa = json.load(open(f"{work}/fsa/super.json")); lon_b = {b["name"] for b in A["boroughs"]}; supers = []; seen = set()
got = sum(1 for la in lon_b for r in fsa.get(la, []) if brand(r[0])); print("supermarket brand rule: London places kept", got, "| already in the map", len(P["supermarkets"]))
for la, rows in fsa.items():
    if la in lon_b: continue
    for r in rows:
        b = brand(r[0])
        if b and (r[2], r[3]) not in seen: seen.add((r[2], r[3])); supers.append([r[0], r[2], r[3], b, r[4]])
rows = list(csv.DictReader(open(f"{work}/schools/aug.csv", encoding="cp1252")))
lon_urn = {x[6]: x for x in P["schools"]}; same = sum(1 for r in rows if r["URN"] in lon_urn and school_rating.rate(r)[0] == lon_urn[r["URN"]][2])
print("school rating rule: agrees with the map's London rating for", same, "of", sum(1 for r in rows if r["URN"] in lon_urn), "schools")
cand = [r for r in rows if r["Ofsted phase"] in ("Primary", "Secondary") and r["URN"] not in lon_urn and r["Region"] != "London" and r["Postcode"] not in ("NULL", "")]
cache_f = f"{work}/schools/pc.json"
try: pos = json.load(open(cache_f))
except FileNotFoundError: pos = {}
todo = sorted({r["Postcode"] for r in cand} - set(pos))
for i in range(0, len(todo), 100):
    out = subprocess.run(["curl", "-sS", "-m", "60", "-H", "Content-Type: application/json", "-d", json.dumps({"postcodes": todo[i:i + 100]}), "https://api.postcodes.io/postcodes?filter=postcode,latitude,longitude"], capture_output=True, text=True).stdout
    for x in json.loads(out)["result"]: pos[x["query"]] = [round(x["result"]["latitude"], 5), round(x["result"]["longitude"], 5)] if x["result"] and x["result"]["latitude"] else None
if todo: json.dump(pos, open(cache_f, "w"))
schools = []
for r in cand:
    g = pos.get(r["Postcode"])
    if g and inbox(*g):
        n, t = school_rating.rate(r); schools.append([r["School name"], r["Ofsted phase"][0], n, t, g[0], g[1], r["URN"], r["Postcode"]])
print("in the commuter-belt box: stations", len(stations), "supermarkets", len(supers), "schools", len(schools))
G = {"st": Grid([(x[1], x[2]) for x in stations + P["stations"]]), "sup": Grid([(x[1], x[2]) for x in supers + P["supermarkets"]])}
allsch = [(x[4], x[5], x[1], x[2]) for x in schools + P["schools"]]
for ph, k in (("P", "pri"), ("S", "sec")):
    G[k] = Grid([x for x in allsch if x[2] == ph]); G[k + "G"] = Grid([x for x in allsch if x[2] == ph and x[3] >= 3]); G[k + "O"] = Grid([x for x in allsch if x[2] == ph and x[3] >= 4])
# counts: a shop or school belongs to the district of its own postcode; a station to the district of the nearest home postcode
ct = collections.defaultdict(collections.Counter)
for x in supers: ct[x[4].split(" ")[0]]["sup"] += 1
for x in schools: ct[x[7].split(" ")[0]]["pri" if x[1] == "P" else "sec"] += 1
home_grid = collections.defaultdict(list)
for d in belt:
    for la, lo in homes.get(d, ()): home_grid[(int(la // .02), int(lo // .02))].append((la, lo, d))
for x in stations:
    i, j = int(x[1] // .02), int(x[2] // .02); best = None
    for a in (i - 1, i, i + 1):
        for b in (j - 1, j, j + 1):
            for la, lo, d in home_grid.get((a, b), ()):
                dd = dist(x[1], x[2], la, lo)
                if best is None or dd < best[0]: best = (dd, d)
    if best and best[0] < 1500: ct[best[1]]["st"] += 1
areas = {}
for d in sorted(belt):
    if homes.get(d): areas["d:" + d] = {"am": {k: median_to(g, homes[d]) for k, g in G.items()}, "ct": {k: ct[d][k] for k in ("st", "sup", "pri", "sec")}}
for t, ds in TOWNS.items():
    pcs = [h for d in ds.split() for h in homes.get(d, ())]
    if pcs: areas["b:" + t] = {"am": {k: median_to(g, pcs) for k, g in G.items()}, "ct": {k: sum(ct[d][k] for d in ds.split()) for k in ("st", "sup", "pri", "sec")}}
print(len(areas), {k: areas[k] for k in ("d:GU32", "b:Petersfield", "d:RG1")})
used = lambda la, lo: any(d in belt for d in ()) or True
if "--write" in sys.argv:
    near = Grid([h for d in belt for h in homes.get(d, ())]); keep = lambda la, lo: (near.nearest(la, lo) or 1e9) < 4000      # pins only within 4 km of a commuter-belt home
    pts = {"stations": [x for x in stations if keep(x[1], x[2]) and (round(x[1], 3), round(x[2], 3)) not in old_st], "supermarkets": [x[:4] for x in supers if keep(x[1], x[2])], "schools": [x[:7] for x in schools if keep(x[4], x[5])]}
    tag = "<script>window.LHM_BELTPLACES="; out = tag + json.dumps({"asat": "31 August 2026", "areas": areas, "pts": pts}, separators=(",", ":"), ensure_ascii=False) + ";</script>\n"
    if tag in s: a = s.index(tag); s = s[:a] + out + s[s.index("</script>\n", a) + 10:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + out + s[a:]
    open(index, "w", encoding="utf-8").write(s); print("written", len(out), {k: len(v) for k, v in pts.items()})
