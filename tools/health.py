"""GP practices and pharmacies near homes, from the NHS Organisation Data Service (see get_health.py).
For each borough, town and postcode district: the typical (median) straight-line distance from a home postcode to the
nearest GP practice and nearest pharmacy, and how many of each have a postcode in the area. Says nothing about whether a
practice is taking new patients, or about waiting times.
Usage: python3 health.py <work dir> <index.html> [--write]
"""
import csv, json, math, re, sys, collections, statistics
work, index = sys.argv[1], sys.argv[2]
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from commuter_towns import TOWNS
H = json.load(open(f"{work}/nhs/health.json"))
geo = {k: v for k, v in json.load(open(f"{work}/crime/pc_geo.json")).items() if v and v[0]}
lname = {r["GEOGRAPHY_CODE"]: re.sub(r" \d{3}[A-Z]$", "", r["GEOGRAPHY_NAME"]) for r in csv.DictReader(open(f"{work}/nursery/pop_all.csv")) if r["C_AGE"] == "200"}
CELL = 0.01
pts = {t: sorted({(y, x, pc.split(" ")[0]) for _, y, x, pc in H[t]}) for t in ("G", "P")}      # one point per site
grid = {t: collections.defaultdict(list) for t in pts}
for t in pts:
    for y, x, _ in pts[t]: grid[t][(int(y / CELL), int(x / CELL))].append((y, x))
def nearest(g, y, x):
    gy, gx = int(y / CELL), int(x / CELL); best = None
    for ring in range(0, 80):      # far enough that no home is ever dropped for being remote
        for dy in range(-ring, ring + 1):
            for dx in range(-ring, ring + 1):
                if max(abs(dy), abs(dx)) != ring: continue
                for p in g.get((gy + dy, gx + dx), ()):
                    d = math.hypot((p[0] - y) * 111200, (p[1] - x) * 111200 * math.cos(math.radians(y)))
                    if best is None or d < best[0]: best = (d, p)
        if best is not None and best[0] <= ring * 690: break
    return best
dist = {t: (collections.defaultdict(list), collections.defaultdict(list)) for t in pts}
homes = collections.defaultdict(list)
for pc, (l, y, x) in geo.items():
    homes[(int(y / CELL), int(x / CELL))].append((y, x, lname.get(l)))
    for t in pts:
        r = nearest(grid[t], y, x)
        if r: dist[t][0][pc.split(" ")[0]].append(r[0]); dist[t][1][lname.get(l)].append(r[0])
cnt = {t: collections.Counter(o for _, _, o in pts[t]) for t in pts}; bcnt = {t: collections.Counter() for t in pts}
for t in pts:
    for y, x, _ in pts[t]:
        r = nearest(homes, y, x)
        if r and r[0] < 1500: bcnt[t][r[1][2]] += 1
med = lambda v: int(round(statistics.median(v), -1)) if len(v) >= 20 else None
s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); A, _ = json.JSONDecoder().raw_decode(s[s.index("{", i):])
out = {}
for d in set(dist["G"][0]) | set(dist["P"][0]): out["d:" + d] = [med(dist["G"][0][d]), cnt["G"][d], med(dist["P"][0][d]), cnt["P"][d]]
for b in A["boroughs"]: n = b["name"]; out["b:" + n] = [med(dist["G"][1][n]), bcnt["G"][n], med(dist["P"][1][n]), bcnt["P"][n]]
for town, ds in TOWNS.items():
    ds = ds.split(); out["b:" + town] = [med([v for d in ds for v in dist["G"][0][d]]), sum(cnt["G"][d] for d in ds), med([v for d in ds for v in dist["P"][0][d]]), sum(cnt["P"][d] for d in ds)]
pack = lambda t: [v for y, x, _ in pts[t] for v in (round(y * 1e4), round(x * 1e4))]
print("sites", {t: len(pts[t]) for t in pts}, "| London borough totals", sum(bcnt["G"][b["name"]] for b in A["boroughs"]), sum(bcnt["P"][b["name"]] for b in A["boroughs"]), "| areas", len(out), {k: out.get(k) for k in ("d:SE15", "d:GU32", "b:Southwark", "b:Petersfield", "d:EC2A")})
if "--write" in sys.argv:
    tag = "<script>window.LHM_HEALTH="; blob = tag + json.dumps({"meta": {"as_at": "28 December 2026"}, "areas": out, "G": pack("G"), "P": pack("P")}, separators=(",", ":")) + ";</script>\n"
    if tag in s: a = s.index(tag); s = s[:a] + blob + s[s.index("</script>\n", a) + 10:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + blob + s[a:]
    open(index, "w", encoding="utf-8").write(s); print("written", len(blob))
