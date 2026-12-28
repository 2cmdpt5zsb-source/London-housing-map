"""Recorded crime per resident for London boroughs and postcode districts.

Counts: Metropolitan Police recorded crime by neighbourhood (LSOA), London Datastore, latest 12 months in the file.
People: ONS mid-year population estimates for the same neighbourhoods (Nomis NM_2014_1, the 2021-based series), newest year.
A neighbourhood that straddles postcode districts has its crimes and residents shared between them in proportion to the
home postcodes (those with a sale since 2015) it has in each. Each figure is [rate against London, home burglary against
London, crimes per 1,000 residents, crimes per 1,000 in the typical resident's neighbourhood]. Areas with fewer than MIN_POP residents get no figure.

Usage: python3 crime.py <work dir> <index.html> [--write]
  needs <work dir>/crime/lsoa_latest.csv, pop.csv (columns GEOGRAPHY_CODE, GEOGRAPHY_NAME, OBS_VALUE, DATE_NAME), pc_lsoa.json
"""
import csv, json, re, sys, collections
work, index = sys.argv[1], sys.argv[2]
MIN_POP = 5000
BURGLARY = "RES BURGLARY OF A HOME"

rows = list(csv.reader(open(f"{work}/crime/lsoa_latest.csv", encoding="utf-8-sig"))); head = rows[0]
months = [c for c in head if c.isdigit()][-12:]; cols = [head.index(m) for m in months]
crime, burg = collections.Counter(), collections.Counter()
for r in rows[1:]:
    n = sum(int(r[i]) for i in cols); crime[r[0]] += n
    if r[4] == BURGLARY: burg[r[0]] += n
poprows = list(csv.DictReader(open(f"{work}/crime/pop.csv"))); pop_year = poprows[0]["DATE_NAME"]
pop = {r["GEOGRAPHY_CODE"]: int(r["OBS_VALUE"]) for r in poprows}
boro = {r["GEOGRAPHY_CODE"]: re.sub(r" \d{3}[A-Z]$", "", r["GEOGRAPHY_NAME"]) for r in poprows}
policed = set(crime)                                   # the City of London has its own force and is not in the file
assert policed <= set(pop), "a crime neighbourhood has no population figure"
lon_rate = sum(crime.values()) / sum(pop[l] for l in policed) * 1000
lon_burg = sum(burg.values()) / sum(pop[l] for l in policed) * 1000

# share of each neighbourhood's home postcodes lying in each district
pcs = json.load(open(f"{work}/crime/pc_lsoa.json")); per = collections.defaultdict(collections.Counter)
for pc, l in pcs.items():
    if l: per[l][pc.split(" ")[0]] += 1
HOT_SHARE, HOT_TIMES = 0.2, 3      # a hotspot: one neighbourhood with a fifth or more of the area's crime, at 3x London's typical rate or more
parts = collections.defaultdict(list)   # district -> (crimes allocated, neighbourhood)
agg = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, []])   # crimes, burglaries, residents, residents with no police figure, (neighbourhood rate, residents)
for l, ds in per.items():
    tot = sum(ds.values())
    for d, n in ds.items():
        w = n / tot; a = agg[d]
        if l in policed: a[0] += w * crime[l]; a[1] += w * burg[l]; a[2] += w * pop[l]; a[4].append((crime[l] / pop[l] * 1000, w * pop[l])); parts[d].append((w * crime[l], l))
        elif l in pop: a[3] += w * pop[l]
bagg = collections.defaultdict(lambda: [0.0, 0.0, 0.0, 0.0, []])
for l in policed: b = bagg[boro[l]]; b[0] += crime[l]; b[1] += burg[l]; b[2] += pop[l]; b[4].append((crime[l] / pop[l] * 1000, pop[l]))
def typical(pairs):   # the rate in the neighbourhood of the middle resident: half of residents live somewhere with less recorded crime, half with more
    pairs = sorted(pairs); half = sum(w for _, w in pairs) / 2; run = 0
    for r, w in pairs:
        run += w
        if run >= half: return r
lon_typ = typical([(crime[l] / pop[l] * 1000, pop[l]) for l in policed])
for l in pop:
    if l not in policed: bagg[boro[l]][3] += pop[l]

# Hotspots are named by the council ward they sit in, looked up once from Postcodes.io with one of the neighbourhood's own postcodes.
import subprocess
onepc = {}
for pc, l in pcs.items(): onepc.setdefault(l, pc)
try: wards = json.load(open(f"{work}/crime/wards.json"))
except FileNotFoundError: wards = {}
def ward(l):
    if l not in wards:
        r = subprocess.run(["curl", "-sS", "-m", "30", "https://api.postcodes.io/postcodes/" + onepc[l].replace(" ", "")], capture_output=True, text=True)
        x = json.loads(r.stdout)["result"]; wards[l] = [x["admin_ward"], round(x["latitude"], 4), round(x["longitude"], 4)]
        json.dump(wards, open(f"{work}/crime/wards.json", "w"))
    return wards[l]
def hotspots(d):
    tot = sum(c for c, _ in parts[d]); out = []
    for c, l in sorted(parts[d], reverse=True)[:2]:
        if tot and c / tot >= HOT_SHARE and crime[l] / pop[l] * 1000 >= HOT_TIMES * lon_typ: out.append([ward(l)[0], round(c / tot * 100), ward(l)[1], ward(l)[2]])
    return out
def figure(a):
    c, b, p, unp, pairs = a
    if p < MIN_POP or unp > 0.25 * (p + unp): return None   # too few residents, or mostly outside the Met's area
    return [round(c / p * 1000 / round(lon_rate), 2), round(b / p * 1000 / lon_burg, 2), round(c / p * 1000), round(typical(pairs))]

s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); j = s.index("{", i)
A, end = json.JSONDecoder().raw_decode(s[j:])
assert json.dumps(A, separators=(",", ":"), ensure_ascii=False) == s[j:j + end], "embedded data would not round-trip unchanged"
old = {x.get("id") or x["name"]: (x.get("env") or {}).get("crime") for x in A["districts"] + A["boroughs"]}
for x in A["boroughs"]:
    f = figure(bagg[x["name"]]) if x["name"] in bagg else None
    if x.get("env") is not None: x["env"].pop("crime", None)
    if f: x["env"]["crime"] = f
for x in A["districts"]:
    f = figure(agg[x["id"]]) if x["id"] in agg else None
    if x.get("env") is not None: x["env"].pop("crime", None)
    if f: x["env"]["crime"] = f + ([hotspots(x["id"])] if hotspots(x["id"]) else [])
A["meta"]["crime"] = {"crime_months": [months[0], months[-1]], "london_rate": round(lon_rate), "burg_total": sum(burg.values()), "pop_year": int(pop_year), "london_typical": round(lon_typ)}
A["meta"]["london_crime"] = round(lon_rate)
new = {x.get("id") or x["name"]: (x.get("env") or {}).get("crime") for x in A["districts"] + A["boroughs"]}
print("months", months[0], "to", months[-1], "| population year", pop_year, "| crimes", sum(crime.values()), "| residents", sum(pop[l] for l in policed), "| London rate", round(lon_rate, 1), "| burglary per 1,000", round(lon_burg, 2), "| typical neighbourhood", round(lon_typ, 1))
print("districts with a named hotspot:", {x["id"]: x["env"]["crime"][4] for x in A["districts"] if (x.get("env") or {}).get("crime") and len(x["env"]["crime"]) > 4})
print("had a figure:", sum(1 for v in old.values() if v), "| have one now:", sum(1 for v in new.values() if v), "| gained:", sorted(k for k in new if new[k] and not old[k]), "| lost:", sorted(k for k in new if old[k] and not new[k]))
both = [(k, old[k], new[k]) for k in new if old[k] and new[k]]
flip = [(k, o[0], n[0]) for k, o, n in both if (o[0] <= 1) != (n[0] <= 1)]
print("moved across the London average:", flip)
big = sorted(both, key=lambda t: -abs(t[2][0] - t[1][0]))[:12]; print("largest changes:", [(k, o[0], n[0]) for k, o, n in big])
import statistics; print("median absolute change in the ratio:", round(statistics.median(abs(n[0] - o[0]) for _, o, n in both), 3))
if "--write" in sys.argv:
    open(index, "w", encoding="utf-8").write(s[:j] + json.dumps(A, separators=(",", ":"), ensure_ascii=False) + s[j + end:]); print("written")
