"""Price per square metre, floor-area bands and bedroom estimates for the commuter belt, in the same form as London.
Source and rule are the same as tools/bedrooms.py: the UCL / London Datastore "House Price per Square Metre in England and
Wales" (2024 edition), sales in 2023 and 2024, same outlier limits and the same bedroom rule. The rule was tuned on London,
so this script first tests it against the 2021 Census (Nomis RM136 and RM003) for each commuter council area, the same
test tools/bedroom_check.py runs for London, and prints the result.
Also writes one nearby-sales file per district (as tools/nearby_sales.py does for London).
Usage: python3 belt_floor.py <raw dir of council csvs> <rm003.csv> <rm136.csv> <index.html> <sales out dir> [--write]"""
import csv, glob, json, os, sys, statistics as st, collections
raw, f003, f136, index, outdir = sys.argv[1:6]
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from commuter_towns import TOWNS
def beds(ptype, rooms, area):
    if ptype == "F": return min(max(rooms - 1, 1), 4)
    if rooms <= 2: return 1
    if rooms == 3: return 2
    if rooms == 4: return 3 if area >= 84 else 2
    return 3 if rooms == 5 else 4
BANDS = [("a", 0, 50), ("b", 50, 70), ("c", 70, 90), ("d", 90, 120), ("e", 120, 1e9)]
R = []   # district, council, type, price, area, rooms, postcode, tenure, date
for f in glob.glob(raw + "/*.csv"):
    for r in csv.DictReader(open(f, encoding="utf-8", errors="replace")):
        if r["year"] not in ("2023", "2024") or not r["postcode"]: continue
        try: p, a = float(r["price"]), float(r["tfarea"])
        except ValueError: continue
        if a < 15 or not 1000 <= p / a <= 40000: continue
        try: n = int(float(r["numberrooms"]))
        except ValueError: n = None
        try: ee = float(r["CURRENT_ENERGY_EFFICIENCY"])
        except ValueError: ee = None
        R.append((r["postcode"].split(" ")[0], os.path.basename(f)[:-4], r["propertytype"], p, a, n, r["postcode"], r["duration"], r["dateoftransfer"], ee))
# ---- census test of the bedroom rule, council by council (owner-occupied and privately rented households)
T3, B = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
for r in csv.DictReader(open(f003)): T3[r["GEOGRAPHY_NAME"]][{"1": "D", "2": "S", "3": "T", "4": "F"}[r["C2021_ACCTYPE_6"]]] += int(r["OBS_VALUE"])
for r in csv.DictReader(open(f136)): B[r["GEOGRAPHY_NAME"]][int(r["C2021_BEDROOMS_5"])] += int(r["OBS_VALUE"])
def gap(rule, la):
    rows = [r for r in R if r[1] == la and r[5]]; by = collections.defaultdict(collections.Counter)
    for r in rows: by[r[2]][rule(r)] += 1
    tot = sum(T3[la].values()); est = collections.Counter()
    for t, w in T3[la].items():
        n = sum(by[t].values())
        if n:
            for b, c in by[t].items(): est[b] += w / tot * c / n
    cs = sum(B[la].values()); return sum(abs(est[b] - B[la][b] / cs) for b in (1, 2, 3, 4)) / 2 * 100
las = sorted({r[1] for r in R}); miss = [l for l in las if l not in T3]; g_old, g_new = [], []
for l in las:
    if l in T3: g_old.append(gap(lambda r: min(max(r[5] - 1, 1), 4), l)); g_new.append((gap(lambda r: beds(r[2], r[5], r[4]), l), l))
print("council areas", len(las), "| not in the census files:", miss)
print("homes in the wrong bedroom group, per 100: rooms-minus-one rule median", round(st.median(g_old), 1), "worst", round(max(g_old), 1), "| rule used: median", round(st.median(x for x, _ in g_new), 1), "worst", tuple(round(v, 1) if isinstance(v, float) else v for v in max(g_new)))
# ---- build
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(len(v) * f))]
def stat(prices, least): return [round(st.median(prices)), len(prices), round(q(prices, .25)), round(q(prices, .75))] if len(prices) >= least else None
med = lambda v, least: round(st.median(v)) if len(v) >= least else None
def build(rows):
    if len(rows) < 15: return None, None
    pp = [r[3] / r[4] for r in rows]; fl = [r for r in rows if r[2] == "F"]; ho = [r for r in rows if r[2] != "F"]
    o = {"sqm": [med(pp, 15), med([r[3] / r[4] for r in fl], 10), med([r[3] / r[4] for r in ho], 10)], "area": [med([r[4] for r in fl], 10), med([r[4] for r in ho], 10)], "n": len(rows), "q": [round(q(pp, .25)), round(q(pp, .75))], "beds": {}, "size": {}}
    bt = {}; wr = [r for r in rows if r[5]]
    for b in (1, 2, 3, 4):
        s = stat([r[3] for r in wr if beds(r[2], r[5], r[4]) == b], 15)
        if s: o["beds"][str(b)] = s
        for t in "FTSD":
            s = stat([r[3] for r in wr if r[2] == t and beds(r[2], r[5], r[4]) == b], 10)
            if s: bt.setdefault(t, {})[str(b)] = s
    for k, lo, hi in BANDS:
        for t, name in (("F", "F"), ("TSD", "H")):
            s = stat([r[3] for r in rows if lo <= r[4] < hi and r[2] in t], 15)
            if s: o["size"].setdefault(name, {})[k] = s
    return o, bt
# Yearly energy cost [pounds, typical energy rating], as London's `en`. London's figures were built before these scripts and
# their constants were not kept, so the relationship is recovered from London itself: across 451 London flat and house
# figures, cost = 3.1529 x (SAP running cost implied by the median rating and median floor area) + 306.7, which reproduces
# the London figures with a median error of 4 pounds (correlation 0.9996). SAP 2012: rating = 100 - 13.95 x ECF below
# ECF 3.5, else 117 - 121 x log10(ECF); ECF = 0.42 x cost / (floor area + 45).
import math
def energy(rows):
    v = [r for r in rows if r[9] and 1 <= r[9] <= 100]
    if len(v) < 10: return None
    rt = st.median(r[9] for r in v); ar = st.median(r[4] for r in v); ecf = (100 - rt) / 13.95 if rt >= 51.2 else 10 ** ((117 - rt) / 121)
    return [int(round((3.1529 * ecf * (ar + 45) / 0.42 + 306.7) / 10) * 10), round(rt)]
def en(rows):
    o = {k: e for k, e in (("all", energy(rows)), ("flat", energy([r for r in rows if r[2] == "F"])), ("house", energy([r for r in rows if r[2] != "F"]))) if e}
    return o or None
s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_BELT="); a0 = s.index("{", i); Bz, n = json.JSONDecoder().raw_decode(s[a0:])
byD = collections.defaultdict(list)
for r in R: byD[r[0]].append(r)
done = collections.Counter()
for x in Bz["districts"]:
    o, bt = build(byD.get(x["id"], [])); x.pop("sqm", None); x.pop("bt", None); x.pop("en", None)
    if o: x["sqm"] = o; x["bt"] = bt; done["districts"] += 1
    e = en(byD.get(x["id"], []))
    if e: x["en"] = e
for x in Bz["towns"]:
    tr = [r for d in TOWNS[x["name"]].split() for r in byD.get(d, [])]; o, bt = build(tr); x.pop("sqm", None); x.pop("bt", None); x.pop("en", None)
    if o: x["sqm"] = o; x["bt"] = bt; done["towns"] += 1
    e = en(tr)
    if e: x["en"] = e
belt = {x["id"] for x in Bz["districts"]}
print("built", dict(done), "of", len(Bz["districts"]), len(Bz["towns"]), "| sales used", sum(len(byD[d]) for d in belt), "| districts with 3-bed estimate", sum(1 for x in Bz["districts"] if "3" in (x.get("sqm") or {}).get("beds", {})))
print("energy", sum(1 for x in Bz["districts"] if x.get("en")), {x["id"]: x["en"] for x in Bz["districts"] if x["id"] in ("AL1", "RG1")})
print({k: (x["sqm"]["sqm"], x["sqm"]["n"], x["sqm"]["beds"].get("3")) for x in Bz["districts"] for k in [x["id"]] if k in ("AL1", "RG1", "GU1", "MK9")})
if "--write" in sys.argv:
    os.makedirs(outdir, exist_ok=True); nf = 0
    for d in belt:
        v = sorted([[r[6], "F" if r[2] == "F" else "H", r[7], int(r[3]), round(r[4]), r[8][:7]] for r in byD.get(d, [])], key=lambda r: (r[0], r[5]))
        if v: json.dump(v, open(f"{outdir}/{d}.json", "w"), separators=(",", ":")); nf += 1
    open(index, "w", encoding="utf-8").write(s[:a0] + json.dumps(Bz, separators=(",", ":"), ensure_ascii=False) + s[a0 + n:]); print("written;", nf, "sales files")
