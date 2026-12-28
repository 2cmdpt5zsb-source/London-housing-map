"""Rebuild the bedroom price estimates, add price ranges and prices by floor-area band.
Source: UCL / London Datastore "House Price per Square Metre in England and Wales" (2024 edition), which links Land Registry
sales to energy certificates. Sales in 2023 and 2024. Read with tools/remote_zip.py into <raw dir>/<Borough>.csv.

Bedrooms are not recorded; the certificate gives habitable rooms (living rooms and bedrooms) and floor area. Rule:
  flats: rooms - 1 (one living room)
  houses: 2 rooms or fewer = 1 bed; 3 rooms = 2; 4 rooms = 3 if at least 84 m2 (the smallest two-storey three-bedroom home
          in the Nationally Described Space Standard), otherwise 2; 5 rooms = 3 (two living rooms); 6 or more = 4+.
tools/bedroom_check.py compares the rule with the 2021 Census after adjusting for the mix of property types.
Usage: python3 bedrooms.py <raw dir> <index.html> [--write]
"""
import csv, glob, json, os, sys, statistics as st, collections
raw, index = sys.argv[1:3]
def beds(ptype, rooms, area):
    if ptype == "F": return min(max(rooms - 1, 1), 4)
    if rooms <= 2: return 1
    if rooms == 3: return 2
    if rooms == 4: return 3 if area >= 84 else 2
    return 3 if rooms == 5 else 4
BANDS = [("a", 0, 50), ("b", 50, 70), ("c", 70, 90), ("d", 90, 120), ("e", 120, 1e9)]
R = []
for f in glob.glob(raw + "/*.csv"):
    for r in csv.DictReader(open(f, encoding="utf-8", errors="replace")):
        if r["year"] not in ("2023", "2024"): continue
        try: p, a = float(r["price"]), float(r["tfarea"])
        except ValueError: continue
        # Outlier limits. The map's first build dropped extreme records; these limits reproduce its sale counts to within
        # a handful per district (60 sales of 107,000 in total), which is as close as could be recovered.
        if a < 15 or not 1000 <= p / a <= 40000: continue
        try: n = int(float(r["numberrooms"]))
        except ValueError: n = None
        R.append((r["postcode"].split(" ")[0], os.path.basename(f)[:-4], r["propertytype"], p, a, n))
def q(v, f): v = sorted(v); return v[min(len(v) - 1, int(len(v) * f))]
def stat(prices, least): return [round(st.median(prices)), len(prices), round(q(prices, .25)), round(q(prices, .75))] if len(prices) >= least else None
def build(rows):
    out = {"beds": {}, "bt": {}, "size": {}}
    pp = [r[3] / r[4] for r in rows if r[4] > 0]
    if len(pp) >= 15: out["q"] = [round(q(pp, .25)), round(q(pp, .75))]
    wr = [r for r in rows if r[5]]
    for b in (1, 2, 3, 4):
        s = stat([r[3] for r in wr if beds(r[2], r[5], r[4]) == b], 15)
        if s: out["beds"][str(b)] = s
        for t in "FTSD":
            s = stat([r[3] for r in wr if r[2] == t and beds(r[2], r[5], r[4]) == b], 10)
            if s: out["bt"].setdefault(t, {})[str(b)] = s
    for k, lo, hi in BANDS:
        for t, name in (("F", "F"), ("TSD", "H")):
            s = stat([r[3] for r in rows if lo <= r[4] < hi and r[2] in t], 15)
            if s: out["size"].setdefault(name, {})[k] = s
    return out
s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); a0 = s.index("{", i); A, n = json.JSONDecoder().raw_decode(s[a0:])
byD, byB = collections.defaultdict(list), collections.defaultdict(list)
for r in R: byD[r[0]].append(r); byB[r[1]].append(r)
changed = []; done = 0; diffs = []
for areas, by, key in ((A["districts"], byD, "id"), (A["boroughs"], byB, "name")):
    for x in areas:
        if not x.get("sqm"): continue
        rows = by.get(x[key], [])
        diffs.append(abs(len(rows) - x["sqm"]["n"]))
        o = build(rows)
        for k in "1234":
            old, new = x["sqm"]["beds"].get(k), o["beds"].get(k)
            if old and new: changed.append((new[0] / old[0] - 1, k))
        x["sqm"]["beds"] = o["beds"]; x["bt"] = o["bt"]; x["sqm"]["size"] = o["size"]
        if "q" in o: x["sqm"]["q"] = o["q"]
        done += 1
print("sale counts against the first build: identical in", sum(1 for d in diffs if d == 0), "areas; largest difference", max(diffs), "; total", sum(diffs))
print("areas rebuilt", done, "| sales", len(R), "| with rooms", sum(1 for r in R if r[5]))
for k in "1234":
    v = [c for c, kk in changed if kk == k]; print(k, "bed: median change in the estimate", f"{st.median(v) * 100:+.1f}%", "over", len(v), "areas")
if "--write" in sys.argv:
    open(index, "w", encoding="utf-8").write(s[:a0] + json.dumps(A, separators=(",", ":"), ensure_ascii=False) + s[a0 + n:]); print("written")
