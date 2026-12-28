"""Nursery places per 100 under-fives, allowing for the other children competing for the same places
(a two-step floating catchment calculation, the approach Ofsted uses for childcare accessibility, in a simple form).

Supply: Ofsted register, active "childcare on non-domestic premises" on the Early Years Register, registered places
        (including Ofsted's estimates). Childminders are left out: Ofsted withholds their addresses. School nursery
        classes are not on this register and are left out too.
Demand: ONS mid-year estimate of children aged 0 to 4 in each neighbourhood (LSOA).
Reach:  REACH km in a straight line, about a 15-minute walk. A neighbourhood is placed at the middle of its sold-home postcodes.
Step 1: each nursery's places are divided by the under-fives within reach of it.
Step 2: each neighbourhood adds up those shares for the nurseries within reach of it.
Registered places are the most a nursery may take, not free places. A high figure does not mean vacancies.
Known limits, found by an independent recalculation: only children in neighbourhoods that have home postcodes in the map's
districts count as demand, so figures along the outer edge of London and of each commuter town are biased upward; the
1 km cut-off is hard, so a nursery at 1.01 km counts for nothing; and 24 London neighbourhoods (Biggin Hill, Coulsdon and
a few others, in postcode districts the map does not cover) are left out.

Usage: python3 nursery.py <work dir> <index.html> [--write] [--reach KM]
"""
import csv, json, math, sys, collections, subprocess, statistics
work, index = sys.argv[1], sys.argv[2]
REACH = float(sys.argv[sys.argv.index("--reach") + 1]) if "--reach" in sys.argv else 1.0
MIN_KIDS = 150

geo = {k: v for k, v in json.load(open(f"{work}/crime/pc_geo.json")).items() if v and v[0]}
# neighbourhood position and its split between postcode districts
pts, per = collections.defaultdict(list), collections.defaultdict(collections.Counter)
for pc, (l, la, lo) in geo.items(): pts[l].append((la, lo)); per[l][pc.split(" ")[0]] += 1
cen = {l: (statistics.fmean(p[0] for p in v), statistics.fmean(p[1] for p in v)) for l, v in pts.items()}
kids, name = {}, {}
for r in csv.DictReader(open(f"{work}/nursery/pop_all.csv")):
    if r["C_AGE"] == "1": kids[r["GEOGRAPHY_CODE"]] = int(r["OBS_VALUE"]); name[r["GEOGRAPHY_CODE"]] = r["GEOGRAPHY_NAME"]
lsoas = [l for l in cen if l in kids]

# nurseries
rd = csv.reader(open(f"{work}/nursery/providers.csv", encoding="utf-8-sig", errors="replace")); next(rd); next(rd); h = next(rd); ix = {n: i for i, n in enumerate(h)}
prov = []
for x in rd:
    if x[ix["Provider status"]] == "Active" and x[ix["Provider type"]] == "Childcare on non-domestic premises" and x[ix["Provider Early Years Register flag"]] == "Y" \
       and x[ix["Region"]] in ("London", "South East", "East of England") and x[ix["Provider postcode"]] not in ("", "REDACTED"):
        try: p = float(x[ix["Places including estimates"]])
        except ValueError: continue
        if p > 0: prov.append([x[ix["Provider URN"]], x[ix["Provider postcode"]].strip().upper(), p, x[ix["Region"]]])
cache_f = f"{work}/nursery/prov_geo.json"
try: pg = json.load(open(cache_f))
except FileNotFoundError: pg = {}
todo = sorted({p[1] for p in prov} - set(pg))
for i in range(0, len(todo), 100):
    r = subprocess.run(["curl", "-sS", "-m", "60", "-H", "Content-Type: application/json", "-d", json.dumps({"postcodes": todo[i:i + 100]}), "https://api.postcodes.io/postcodes?filter=postcode,latitude,longitude"], capture_output=True, text=True)
    for x in json.loads(r.stdout)["result"]: pg[x["query"]] = [x["result"]["latitude"], x["result"]["longitude"]] if x["result"] and x["result"]["latitude"] else None
    json.dump(pg, open(cache_f, "w"))
placed = [(u, pg[pc][0], pg[pc][1], p, reg) for u, pc, p, reg in prov if pg.get(pc)]

# a coarse grid so each nursery only looks at nearby neighbourhoods
CELL = 0.02
grid = collections.defaultdict(list)
for l in lsoas: grid[(int(cen[l][0] / CELL), int(cen[l][1] / CELL))].append(l)
def km(a, b, c, d): return math.hypot((a - c) * 111.2, (b - d) * 111.2 * math.cos(math.radians(a)))
def near(la, lo):
    gy, gx = int(la / CELL), int(lo / CELL)
    return [l for dy in (-1, 0, 1) for dx in (-1, 0, 1) for l in grid.get((gy + dy, gx + dx), ()) if km(la, lo, *cen[l]) <= REACH]
access = collections.Counter(); used = unreached = 0
for u, la, lo, p, reg in placed:
    ls = near(la, lo); demand = sum(kids[l] for l in ls)
    if not demand: unreached += p; continue
    used += p
    for l in ls: access[l] += p / demand
check = sum(access[l] * kids[l] for l in lsoas)      # two-step property: places handed out must equal places within reach of a child
assert abs(check - used) < 1e-6 * used, (check, used)

s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); j = s.index("{", i); A, end = json.JSONDecoder().raw_decode(s[j:])
assert json.dumps(A, separators=(",", ":"), ensure_ascii=False) == s[j:j + end]
boroughs = {b["name"] for b in A["boroughs"]}
import re
bname = lambda l: re.sub(r" \d{3}[A-Z]$", "", name[l])
lon = [l for l in lsoas if bname(l) in boroughs]
lon_rate = sum(access[l] * kids[l] for l in lon) / sum(kids[l] for l in lon) * 100
def fig(pairs):   # (neighbourhood, share)
    k = sum(kids[l] * w for l, w in pairs)
    if k < MIN_KIDS: return None
    v = sum(access[l] * kids[l] * w for l, w in pairs) / k * 100
    return [round(v), round(v / lon_rate, 2), round(k)]
dist = collections.defaultdict(list)
for l in lsoas:
    tot = sum(per[l].values())
    for d, n in per[l].items(): dist[d].append((l, n / tot))
out = {"d:" + d: fig(p) for d, p in dist.items()}
byb = collections.defaultdict(list)
for l in lon: byb[bname(l)].append((l, 1))
out.update({"b:" + b: fig(p) for b, p in byb.items()})
meta = {"london": round(lon_rate), "reach_km": REACH, "as_at": "30 June 2026", "pop_year": 2025}
print("reach", REACH, "km | nurseries placed", len(placed), "of", len(prov), "| places used", round(used), "| places with no child in reach", round(unreached),
      "| London per 100:", round(lon_rate, 1), "| London places", round(sum(p for u, la, lo, p, reg in placed if reg == "London")), "London under-fives", sum(kids[l] for l in lon))
vals = sorted(v[0] for k, v in out.items() if v and k[0] == "d"); print("districts with a figure", len(vals), "min/median/max", vals[0], vals[len(vals) // 2], vals[-1], "| none:", sum(1 for k, v in out.items() if not v and k[0] == "d"))
print({k: out.get(k) for k in ("d:SE15", "d:BR1", "d:E14", "d:SW11", "d:GU32", "d:RG1", "b:Southwark", "b:Bromley")})
json.dump({"meta": meta, "areas": out}, open(f"{work}/nursery/result_{REACH}.json", "w"))
# how far the answer moves if "within reach" is taken as 0.8 km or 1.5 km instead: stored as [lowest, highest] of the three runs
import os
alt = [json.load(open(f))["areas"] for f in (f"{work}/nursery/result_0.8.json", f"{work}/nursery/result_1.5.json") if os.path.exists(f)]
for k, v in out.items():
    if v and len(alt) == 2 and all(x.get(k) for x in alt): vs = [v[0]] + [x[k][0] for x in alt]; v += [min(vs), max(vs)]
if "--write" in sys.argv:
    tag = "<script>window.LHM_NURSERY="; blob = tag + json.dumps({"meta": meta, "areas": {k: v for k, v in out.items() if v}}, separators=(",", ":")) + ";</script>\n"
    if tag in s: a = s.index(tag); s = s[:a] + blob + s[s.index("</script>\n", a) + 10:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + blob + s[a:]
    open(index, "w", encoding="utf-8").write(s); print("written")
