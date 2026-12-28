"""Places to eat and drink near homes, from the Food Standards Agency hygiene-rating register (see get_food.py).
For each borough, town and postcode district: the typical (median) straight-line distance from a home postcode to the
nearest restaurant or cafe, and to the nearest pub or bar, and how many of each have a postcode in the area.
Also embeds the positions (no names) so the app can count places around a pin.
Usage: python3 food.py <work dir> <index.html> [--write]
"""
import csv, json, math, re, sys, collections, statistics
work, index = sys.argv[1], sys.argv[2]
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from commuter_towns import TOWNS
food = json.load(open(f"{work}/fsa/food.json"))
geo = {k: v for k, v in json.load(open(f"{work}/crime/pc_geo.json")).items() if v and v[0]}
lname = {r["GEOGRAPHY_CODE"]: re.sub(r" \d{3}[A-Z]$", "", r["GEOGRAPHY_NAME"]) for r in csv.DictReader(open(f"{work}/nursery/pop_all.csv")) if r["C_AGE"] == "200"}
CELL = 0.01
pts = {"R": [], "P": []}; seen = set()
for la, rows in food.items():
    for n, t, y, x, pc in rows:
        if 50.5 < y < 52.7 and -2 < x < 1.5 and (n, t, y, x) not in seen: seen.add((n, t, y, x)); pts[t].append((y, x, pc.split(" ")[0] if " " in pc else ""))
grid = {t: collections.defaultdict(list) for t in pts}
for t in pts:
    for y, x, _ in pts[t]: grid[t][(int(y / CELL), int(x / CELL))].append((y, x))
def nearest(t, y, x):   # metres, searching outwards ring by ring up to about 8 km
    gy, gx = int(y / CELL), int(x / CELL); best = None
    for ring in range(0, 80):      # far enough that no home is ever dropped for being remote
        for dy in range(-ring, ring + 1):
            for dx in range(-ring, ring + 1):
                if max(abs(dy), abs(dx)) != ring: continue
                for py, px in grid[t].get((gy + dy, gx + dx), ()):
                    d = math.hypot((py - y) * 111200, (px - x) * 111200 * math.cos(math.radians(y)))
                    if best is None or d < best: best = d
        if best is not None and best <= ring * 690: break      # nothing in a further ring can be closer
    return best
dR, dP = collections.defaultdict(list), collections.defaultdict(list); bR, bP = collections.defaultdict(list), collections.defaultdict(list)
for pc, (l, y, x) in geo.items():
    r, p = nearest("R", y, x), nearest("P", y, x); d = pc.split(" ")[0]
    if r is not None: dR[d].append(r); bR[lname.get(l)].append(r)
    if p is not None: dP[d].append(p); bP[lname.get(l)].append(p)
cnt = {t: collections.Counter(o for _, _, o in pts[t]) for t in pts}
med = lambda v: int(round(statistics.median(v), -1)) if len(v) >= 20 else None
s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); A, _ = json.JSONDecoder().raw_decode(s[s.index("{", i):])
out = {}
for d in set(dR) | set(dP): out["d:" + d] = [med(dR[d]), cnt["R"][d], med(dP[d]), cnt["P"][d]]
for b in A["boroughs"]:
    n = b["name"]; rows = food.get(n, [])
    out["b:" + n] = [med(bR[n]), sum(1 for r in rows if r[1] == "R"), med(bP[n]), sum(1 for r in rows if r[1] == "P")]
for town, ds in TOWNS.items():
    ds = ds.split(); out["b:" + town] = [med([v for d in ds for v in dR[d]]), sum(cnt["R"][d] for d in ds), med([v for d in ds for v in dP[d]]), sum(cnt["P"][d] for d in ds)]
pack = lambda t: [v for y, x, _ in sorted(pts[t]) for v in (round(y * 1e4), round(x * 1e4))]
print("places", {t: len(pts[t]) for t in pts}, "| areas", len(out), {k: out.get(k) for k in ("d:SE15", "d:GU32", "d:W1D", "b:Southwark", "b:Petersfield", "d:BR6")})
if "--write" in sys.argv:
    tag = "<script>window.LHM_FOOD="; blob = tag + json.dumps({"meta": {"as_at": "28 December 2026"}, "areas": out, "R": pack("R"), "P": pack("P")}, separators=(",", ":")) + ";</script>\n"
    if tag in s: a = s.index(tag); s = s[:a] + blob + s[s.index("</script>\n", a) + 10:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + blob + s[a:]
    open(index, "w", encoding="utf-8").write(s); print("written", len(blob))
