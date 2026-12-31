"""How recorded crime has changed, per area, for London and the commuter belt: writes data/crime_change.json.

Source: police.uk street-level crime archive, https://data.police.uk/data/archive/ (Open Government Licence v3.0). One
archive holds 36 months for every force. Archive 2026-10 holds November 2023 to October 2026, so the comparison is
  latest  = the last 12 months in the archive  (November 2025 to October 2026)
  earlier = the first 12 months in the archive (November 2023 to October 2024)
and the 12 months in between are read only to check the monthly series for gaps. The periods are taken from the member
files actually present, never assumed; the script stops if the archive does not hold 36 consecutive months.

Method (the same for London and the belt, and the same as tools/belt_crime.py):
  * every crime record except "Anti-social behaviour", counted in the neighbourhood (2021 LSOA) police.uk assigns it to;
  * a neighbourhood that straddles postcode districts is shared between them in proportion to its home postcodes
    (those with a sale since 2015, positioned by tools/postcode_lsoa.py); London boroughs are whole neighbourhoods taken
    by name from the ONS population file; a commuter town is the sum of its districts (tools/commuter_towns.py);
  * change = latest count / earlier count - 1, as a percentage to 1 decimal place. Counts, not rates: one population
    estimate (mid-2025) is all the page uses, so a per-resident change would be the same number.
  London uses the Metropolitan Police AND City of London Police files, so unlike the per-resident figures on the page
  (Met file, no City) the City and the EC districts are included here.

Left out or set to null:
  * British Transport Police is left out of BOTH years. Its files stop after January 2025 (15 of 36 months present), so
    keeping it would show a false fall around stations. Crime on the railway is therefore not in either count.
  * percentage is null when the earlier-year count for the area is under MIN_EARLIER (too few for a stable change);
  * percentage is null when a force that supplies at least 1% of the area's crimes has no file, or an empty file, for
    any of the 24 months compared.
  Counts are still given in those cases.

Caveats: recorded crime follows what is reported and how forces record it, so a change here is not a change in risk.
Forces revise back months, and each archive is a new snapshot of all 36 months, so numbers move a little between
archives. police.uk moves every crime to a nearby anonymised map point, and about 1 to 3% of records have no location
and so no neighbourhood; they are counted in neither year. Figures for small areas swing more than those for large ones.

Usage: python3 -I crime_change.py <work dir> <archive.zip> <index.html> <out.json>
  needs <work dir>/crime/pc_geo.json (postcode_lsoa.py) and <work dir>/nursery/pop_all.csv (ONS mid-2025 LSOA
  population, columns GEOGRAPHY_CODE, GEOGRAPHY_NAME, C_AGE, OBS_VALUE). index.html is only read (area lists).
  The archive is ~1.7 GB: curl -L -o archive.zip https://data.police.uk/data/archive/2026-10.zip and check its MD5
  against the archive page. Monthly counts are cached in <work dir>/police/change_<first>_<last>.json.
"""
import csv, io, json, os, re, sys, zipfile, collections, statistics
work, archive, index, out_f = sys.argv[1:5]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from commuter_towns import TOWNS
MIN_EARLIER, FORCE_SHARE, SKIP = 200, 0.01, {"btp"}

z = zipfile.ZipFile(archive); files = collections.defaultdict(dict)
for n in z.namelist():
    m = re.fullmatch(r"(\d{4}-\d\d)/\1-(.+)-street\.csv", n)
    if m: files[m.group(2)][m.group(1)] = n
months = sorted({m for f in files.values() for m in f})
def nxt(m): y, k = int(m[:4]), int(m[5:]); return f"{y + k // 12}-{k % 12 + 1:02d}"
assert len(months) == 36 and all(nxt(a) == b for a, b in zip(months, months[1:])), f"archive does not hold 36 consecutive months: {months}"
E, L = range(0, 12), range(24, 36)
print("archive months", months[0], "to", months[-1], "| earlier", months[0], "to", months[11], "| latest", months[24], "to", months[35])
print("forces with a month missing in the archive:", {f: [m for m in months if m not in ms] for f, ms in sorted(files.items()) if len(ms) < 36})

cache = f"{work}/police/change_{months[0]}_{months[-1]}.json"
try: K = json.load(open(cache))
except FileNotFoundError:
    K = {"counts": {}, "nolsoa": {}, "rows": {}}
    for f in sorted(files):
        c = collections.defaultdict(lambda: [0] * 36); nol, rows = [0] * 36, [0] * 36
        for i, m in enumerate(months):
            if m not in files[f]: continue
            rd = csv.reader(io.TextIOWrapper(z.open(files[f][m]), encoding="utf-8")); h = next(rd)
            mi, li, ti = h.index("Month"), h.index("LSOA code"), h.index("Crime type")
            for r in rd:
                if r[ti] == "Anti-social behaviour": continue
                assert r[mi] == m, f"{files[f][m]}: row dated {r[mi]}"
                rows[i] += 1
                if r[li]: c[r[li]][i] += 1
                else: nol[i] += 1
        K["counts"][f], K["nolsoa"][f], K["rows"][f] = c, nol, rows; print("read", f, sum(rows), flush=True)
    json.dump(K, open(cache, "w"))

# monthly series per force: gaps and odd months (non-ASB records, with or without a location)
gaps = {f: [m for i, m in enumerate(months) if not K["rows"][f][i]] for f in K["rows"]}
odd = {}
for f, r in K["rows"].items():
    med = statistics.median(x for x in r if x) if any(r) else 0
    o = [(months[i], x, round(x / med, 2)) for i, x in enumerate(r) if x and not 0.7 <= x / med <= 1.3]
    if o: odd[f] = o
print("force months more than 30% from that force's median month:", odd)

crime = collections.defaultdict(lambda: [0.0, 0.0]); byforce = collections.defaultdict(lambda: collections.defaultdict(float))
for f, c in K["counts"].items():
    if f in SKIP: continue
    for l, v in c.items():
        e, n = sum(v[i] for i in E), sum(v[i] for i in L); crime[l][0] += e; crime[l][1] += n; byforce[l][f] += e + n

pop, name = {}, {}
for r in csv.DictReader(open(f"{work}/nursery/pop_all.csv")):
    if r["C_AGE"] == "200": pop[r["GEOGRAPHY_CODE"]] = int(r["OBS_VALUE"]); name[r["GEOGRAPHY_CODE"]] = re.sub(r" \d{3}[A-Z]$", "", r["GEOGRAPHY_NAME"])
eng = [l for l in crime if l[0] == "E"]; unknown = [l for l in eng if l not in pop]   # the population file covers England
print("English neighbourhood codes in the crime files that are not 2021 codes in the population file:", len(unknown), "of", len(eng), "| crimes on them", round(sum(sum(crime[l]) for l in unknown)))
per = collections.defaultdict(collections.Counter)
for pc, v in json.load(open(f"{work}/crime/pc_geo.json")).items():
    if v and v[0] in pop: per[v[0]][pc.split(" ")[0]] += 1
parts = collections.defaultdict(list)
for l, ds in per.items():
    tot = sum(ds.values())
    for d, n in ds.items(): parts[d].append((l, n / tot))

def fig(pairs):
    e = sum(crime[l][0] * w for l, w in pairs if l in crime); n = sum(crime[l][1] * w for l, w in pairs if l in crime)
    fs = collections.defaultdict(float)
    for l, w in pairs:
        for f, x in byforce.get(l, {}).items(): fs[f] += x * w
    bad = sorted(f for f, x in fs.items() if x >= FORCE_SHARE * (e + n) and any(m in gaps[f] for m in months[:12] + months[24:]))
    pct = None if e < MIN_EARLIER or bad else round((n / e - 1) * 100, 1)
    return [pct, round(e), round(n)], bad

s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); A, _ = json.JSONDecoder().raw_decode(s[s.index("{", i):])
i = s.index("window.LHM_CRIMETYPES="); onpage = set(json.JSONDecoder().raw_decode(s[s.index("{", i):])[0]["areas"])
boroughs = [b["name"] for b in A["boroughs"]]; bl = collections.defaultdict(list)
for l in pop: bl[name[l]].append((l, 1))
assert all(b in bl for b in boroughs), "a borough name is not in the population file"
kinds = {"London districts": {}, "London boroughs": {}, "belt districts": {}, "belt towns": {}}; excluded = {}
def add(kind, key, pairs):
    v, bad = fig(pairs); kinds[kind][key] = v
    if bad: excluded[key] = bad
for d in A["districts"]: add("London districts", "d:" + d["id"], parts.get(d["id"], []))
for b in boroughs: add("London boroughs", "b:" + b, bl[b])
belt = sorted({d for ds in TOWNS.values() for d in ds.split()})
for d in belt: add("belt districts", "d:" + d, parts.get(d, []))
for t, ds in TOWNS.items(): add("belt towns", "b:" + t, [x for d in ds.split() for x in parts.get(d, [])])
areas = {}
for k in kinds.values():
    assert not set(k) & set(areas), "an area key is used twice"; areas.update(k)
london, _ = fig([x for b in boroughs for x in bl[b]]); beltall, _ = fig([x for d in belt for x in parts.get(d, [])])
out = {"latest": [months[24], months[35]], "earlier": [months[0], months[11]], "areas": areas, "london": london, "belt": beltall}
json.dump(out, open(out_f, "w"), separators=(",", ":")); print("written", out_f)

# ---- report
for kind, k in kinds.items():
    g = [key for key, v in k.items() if v[0] is not None]; small = [key for key, v in k.items() if v[0] is None and key not in excluded]
    print(f"{kind}: {len(g)} of {len(k)} with a change | of those shown with crime on the page: {len([x for x in k if x in onpage and k[x][0] is not None])} of {len([x for x in k if x in onpage])} | under {MIN_EARLIER} earlier crimes: {small}")
print("excluded for a missing force month:", excluded)
print("London (33 boroughs, Met + City files)", london, "| belt (all belt districts)", beltall)
met = [(l, 1) for b in boroughs if b != "City of London" for l, _ in bl[b]]; (p, e, n), _ = fig(met); P = sum(pop[l] for l, _ in met)
print(f"check, London without the City: latest {n}, residents {P}, rate {n / P * 1000:.1f} per 1,000 | earlier {e}, change {p}%")
lon_l = {l for b in boroughs for l, _ in bl[b]}
print("for scale, British Transport Police records on London neighbourhoods in the earlier year (left out):", sum(sum(v[i] for i in E) for l, v in K["counts"].get("btp", {}).items() if l in lon_l))
used = collections.defaultdict(float)
for l in lon_l | {l for d in belt for l, _ in parts.get(d, [])}:
    for f, x in byforce.get(l, {}).items(): used[f] += x
main = sorted(f for f, x in used.items() if x >= FORCE_SHARE * sum(used.values()))
print("forces supplying at least 1% of the crimes counted, with % of all counted:", {f: round(used[f] / sum(used.values()) * 100, 1) for f in main}, "| all others together %", round(sum(x for f, x in used.items() if f not in main) / sum(used.values()) * 100, 2))
print("months with no records for those forces:", {f: gaps[f] for f in main})
print("records with no neighbourhood, % of non-ASB records, earlier / latest:", {f: [round(sum(K["nolsoa"][f][i] for i in r) / max(1, sum(K["rows"][f][i] for i in r)) * 100, 1) for r in (E, L)] for f in main})
vals = sorted((v[0], key, v[1], v[2]) for key, v in areas.items() if v[0] is not None); q = statistics.quantiles([v[0] for v in vals], n=4)
print("distribution of changes, %: min", vals[0][0], "lower quartile", round(q[0], 1), "median", round(q[1], 1), "upper quartile", round(q[2], 1), "max", vals[-1][0], "| areas", len(vals))
print("ten largest moves [%, area, earlier, latest]:", sorted(vals, key=lambda v: -abs(v[0]))[:10])
