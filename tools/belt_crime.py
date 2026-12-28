"""Recorded crime per resident for commuter-belt districts and towns, from the police.uk street-level archive.
Counts every crime record except anti-social behaviour in the latest 12 months of the archive, by the neighbourhood (LSOA)
police.uk assigns it to, divided by ONS mid-2025 residents. Same sharing between districts and same typical-neighbourhood
figure as tools/crime.py. police.uk moves each crime to a nearby anonymised point, so a crime close to a boundary can be
counted next door; London uses the Metropolitan Police's own neighbourhood counts instead, which do not have that problem.
To show how far the two sources differ, this script also recomputes London from police.uk and prints both.
Usage: python3 belt_crime.py <work dir> <index.html> [--write]
"""
import csv, io, json, re, sys, zipfile, collections
work, index = sys.argv[1], sys.argv[2]
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from commuter_towns import TOWNS
MIN_POP = 5000
z = zipfile.ZipFile(f"{work}/police/archive.zip")
months = sorted({n.split("/")[0] for n in z.namelist() if n.endswith("-street.csv")})[-12:]
cache = f"{work}/police/lsoa_counts.json"
try: crime = collections.Counter(json.load(open(cache)))
except FileNotFoundError:
    crime = collections.Counter()
    for n in z.namelist():
        if n.endswith("-street.csv") and n.split("/")[0] in months:
            rd = csv.reader(io.TextIOWrapper(z.open(n), encoding="utf-8")); h = next(rd); li, ti = h.index("LSOA code"), h.index("Crime type")
            for r in rd:
                if r[li] and r[ti] != "Anti-social behaviour": crime[r[li]] += 1
    json.dump(crime, open(cache, "w"))
pop, name = {}, {}
for r in csv.DictReader(open(f"{work}/nursery/pop_all.csv")):
    if r["C_AGE"] == "200": pop[r["GEOGRAPHY_CODE"]] = int(r["OBS_VALUE"]); name[r["GEOGRAPHY_CODE"]] = re.sub(r" \d{3}[A-Z]$", "", r["GEOGRAPHY_NAME"])
geo = json.load(open(f"{work}/crime/pc_geo.json")); per = collections.defaultdict(collections.Counter)
for pc, v in geo.items():
    if v and v[0] in pop: per[v[0]][pc.split(" ")[0]] += 1
def typical(pairs):
    pairs = sorted(pairs); half = sum(w for _, w in pairs) / 2; run = 0
    for r, w in pairs:
        run += w
        if run >= half: return r
parts = collections.defaultdict(list)
for l, ds in per.items():
    tot = sum(ds.values())
    for d, n in ds.items(): parts[d].append((l, n / tot))
def fig(pairs):
    p = sum(pop[l] * w for l, w in pairs)
    if p < MIN_POP: return None
    c = sum(crime[l] * w for l, w in pairs)
    return [round(c / p * 1000), round(typical([(crime[l] / pop[l] * 1000, pop[l] * w) for l, w in pairs if pop[l]]))]
s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); A, _ = json.JSONDecoder().raw_decode(s[s.index("{", i):])
boroughs = {b["name"] for b in A["boroughs"]} - {"City of London"}
lon = [l for l in pop if name[l] in boroughs]
lon_rate = sum(crime[l] for l in lon) / sum(pop[l] for l in lon) * 1000; lon_typ = typical([(crime[l] / pop[l] * 1000, pop[l]) for l in lon if pop[l]])
print("months", months[0], "to", months[-1], "| London from police.uk: rate", round(lon_rate, 1), "typical", round(lon_typ, 1), "| London in the app (Met file):", A["meta"]["crime"]["london_rate"], A["meta"]["crime"]["london_typical"])
# district-by-district comparison of the two sources inside London
both = [(d["id"], d["env"]["crime"][3], fig(parts[d["id"]])) for d in A["districts"] if (d.get("env") or {}).get("crime") and d["id"] in parts]
diffs = sorted(abs(f[1] / m - 1) for _, m, f in both if f and m); print("London districts, typical figure, police.uk against Met file: median difference", round(diffs[len(diffs) // 2] * 100, 1), "%; 90th percentile", round(diffs[int(len(diffs) * .9)] * 100, 1), "%")
belt = {d for ds in TOWNS.values() for d in ds.split()}
out = {"d:" + d: fig(parts[d]) for d in belt if d in parts}
for t, ds in TOWNS.items(): out["b:" + t] = fig([x for d in ds.split() for x in parts.get(d, [])])
print("belt areas with a figure", sum(1 for v in out.values() if v), "of", len(out), {k: out.get(k) for k in ("d:GU32", "d:RG1", "d:BN1", "d:MK9", "b:Petersfield", "b:Guildford")})
if "--write" in sys.argv:
    tag = "<script>window.LHM_BELTCRIME="; blob = tag + json.dumps({"meta": {"months": [months[0], months[-1]], "london_typical_same_source": round(lon_typ)}, "areas": {k: v for k, v in out.items() if v}}, separators=(",", ":")) + ";</script>\n"
    if tag in s: a = s.index(tag); s = s[:a] + blob + s[s.index("</script>\n", a) + 10:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + blob + s[a:]
    open(index, "w", encoding="utf-8").write(s); print("written")
