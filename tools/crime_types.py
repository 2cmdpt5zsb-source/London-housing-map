"""Recorded crime split by type, for the area panel. Adds window.LHM_CRIMETYPES to the page; nothing else is changed.
London: Metropolitan Police neighbourhood file (same as tools/crime.py). "Violence" is the group VIOLENCE AGAINST THE PERSON
(the file has no sexual offences). Commuter belt: police.uk archive (same as tools/belt_crime.py); "violence" is the
police.uk category "Violence and sexual offences", so the two are not like for like and are each compared with London
measured from the same source.
"Shop and street theft" is shoplifting plus theft from the person: crimes that mostly fall on shops and visitors.
Per area: [violence per 1,000 residents, shop and street theft as % of all recorded crime, all other crime per 1,000 residents].
Usage: python3 crime_types.py <work dir> <index.html> [--write]"""
import csv, io, json, re, sys, zipfile, collections
work, index = sys.argv[1], sys.argv[2]
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from commuter_towns import TOWNS
MIN_POP = 5000
C = collections.Counter
def fig(pairs, tot, vio, shp, pop):
    p = sum(pop[l] * w for l, w in pairs if l in pop)
    if p < MIN_POP: return None
    t, v, s = (sum(x[l] * w for l, w in pairs) for x in (tot, vio, shp))
    return [round(v / p * 1000, 1), round(s / t * 100) if t else None, round((t - s) / p * 1000)]
# ---- London, Met file
rows = list(csv.reader(open(f"{work}/crime/lsoa_latest.csv", encoding="utf-8-sig"))); head = rows[0]
months = [c for c in head if c.isdigit()][-12:]; cols = [head.index(m) for m in months]; tot, vio, shp = C(), C(), C()
for r in rows[1:]:
    n = sum(int(r[i]) for i in cols); tot[r[0]] += n
    if r[3] == "VIOLENCE AGAINST THE PERSON": vio[r[0]] += n
    if r[4] in ("SHOPLIFTING", "THEFT FROM THE PERSON"): shp[r[0]] += n
poprows = list(csv.DictReader(open(f"{work}/crime/pop.csv"))); pop = {r["GEOGRAPHY_CODE"]: int(r["OBS_VALUE"]) for r in poprows}
boro = {r["GEOGRAPHY_CODE"]: re.sub(r" \d{3}[A-Z]$", "", r["GEOGRAPHY_NAME"]) for r in poprows}; policed = set(tot)
per = collections.defaultdict(C)
for pc, l in json.load(open(f"{work}/crime/pc_lsoa.json")).items():
    if l in policed: per[l][pc.split(" ")[0]] += 1
parts = collections.defaultdict(list)
for l, ds in per.items():
    for d, n in ds.items(): parts[d].append((l, n / sum(ds.values())))
bparts = collections.defaultdict(list)
for l in policed: bparts[boro[l]].append((l, 1))
s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); A, _ = json.JSONDecoder().raw_decode(s[s.index("{", i):])
out = {}
for d in A["districts"]:
    if (d.get("env") or {}).get("crime") and d["id"] in parts: out["d:" + d["id"]] = fig(parts[d["id"]], tot, vio, shp, pop)
for b in A["boroughs"]:
    if (b.get("env") or {}).get("crime") and b["name"] in bparts: out["b:" + b["name"]] = fig(bparts[b["name"]], tot, vio, shp, pop)
lon = fig([(l, 1) for l in policed], tot, vio, shp, pop); print("London (Met file):", lon, "| areas", len(out))
meta = {"months": [months[0], months[-1]], "london": lon}
# ---- commuter belt, police.uk archive
z = zipfile.ZipFile(f"{work}/police/archive.zip"); pm = sorted({n.split("/")[0] for n in z.namelist() if n.endswith("-street.csv")})[-12:]
cache = f"{work}/police/lsoa_types.json"
try: bt, bv, bs = (C(x) for x in json.load(open(cache)))
except FileNotFoundError:
    bt, bv, bs = C(), C(), C()
    for n in z.namelist():
        if n.endswith("-street.csv") and n.split("/")[0] in pm:
            rd = csv.reader(io.TextIOWrapper(z.open(n), encoding="utf-8")); h = next(rd); li, ti = h.index("LSOA code"), h.index("Crime type")
            for r in rd:
                if not r[li] or r[ti] == "Anti-social behaviour": continue
                bt[r[li]] += 1
                if r[ti] == "Violence and sexual offences": bv[r[li]] += 1
                if r[ti] in ("Shoplifting", "Theft from the person"): bs[r[li]] += 1
    json.dump([bt, bv, bs], open(cache, "w"))
assert sum(bv.values()) and sum(bs.values()), "police.uk category names not found"
bpop, bname = {}, {}
for r in csv.DictReader(open(f"{work}/nursery/pop_all.csv")):
    if r["C_AGE"] == "200": bpop[r["GEOGRAPHY_CODE"]] = int(r["OBS_VALUE"]); bname[r["GEOGRAPHY_CODE"]] = re.sub(r" \d{3}[A-Z]$", "", r["GEOGRAPHY_NAME"])
bper = collections.defaultdict(C)
for pc, v in json.load(open(f"{work}/crime/pc_geo.json")).items():
    if v and v[0] in bpop: bper[v[0]][pc.split(" ")[0]] += 1
bp = collections.defaultdict(list)
for l, ds in bper.items():
    for d, n in ds.items(): bp[d].append((l, n / sum(ds.values())))
names = {b["name"] for b in A["boroughs"]} - {"City of London"}
meta["belt_months"] = [pm[0], pm[-1]]; meta["london_same_source"] = fig([(l, 1) for l in bpop if bname[l] in names], bt, bv, bs, bpop)
print("London (police.uk):", meta["london_same_source"])
n0 = len(out)
for d in {d for ds in TOWNS.values() for d in ds.split()}:
    if d in bp: out["d:" + d] = fig(bp[d], bt, bv, bs, bpop)
for t, ds in TOWNS.items(): out["b:" + t] = fig([x for d in ds.split() for x in bp.get(d, [])], bt, bv, bs, bpop)
out = {k: v for k, v in out.items() if v}; print("belt areas", len(out) - n0, {k: out.get(k) for k in ("d:SE15", "d:WC2H", "d:W1D", "b:Westminster", "d:MK9", "d:GU32", "b:Guildford")})
if "--write" in sys.argv:
    tag = "<script>window.LHM_CRIMETYPES="; blob = tag + json.dumps({"meta": meta, "areas": out}, separators=(",", ":")) + ";</script>\n"
    if tag in s: a = s.index(tag); s = s[:a] + blob + s[s.index("</script>\n", a) + 10:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + blob + s[a:]
    open(index, "w", encoding="utf-8").write(s); print("written")
