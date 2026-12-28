"""Fold the extra lookups from journeys_multi.py into the page.
1. Each district's journey time becomes the median of three weekdays (the existing Tuesday 12 January 2027 figure plus
   Wednesday 13 and Thursday 14). Borough and town times are recomputed as the median of their districts, as before.
2. Each district gets a range across five points (its centre and four points where people live), rush hour, Tuesday.
A district is only changed when all its lookups are present, so a half-finished download changes nothing by halves.
Usage: python3 apply_multi.py <multi.json> <index.html> [--write]
"""
import json, sys, statistics, collections
multi = json.load(open(sys.argv[1])); index = sys.argv[2]; s = open(index, encoding="utf-8").read()
def blob(tag):
    i = s.index(tag); a = s.index("{", i); obj, n = json.JSONDecoder().raw_decode(s[a:]); return obj, a, a + n
A, a0, a1 = blob("window.LHM_AREAS=")
B, b0, b1 = blob("window.LHM_BELT=")
HUBS = ["bank", "canary", "oxford", "kingsx", "liverpool", "londonbridge", "paddington", "stratford", "victoria", "waterloo"]
med = lambda v: int(statistics.median(v) + 0.5)
done = collections.Counter(); moved = []; spreads = []
def update(d):
    key = "d:" + d["id"]; tt = d.get("tt") or {}; base = d.setdefault("tt1", dict(tt))       # tt1 keeps the single-Tuesday figures
    days = {k: [multi.get(f"{key}|{day}|{k}", "x") for day in ("20270113", "20270114")] for k in list(base)}
    if base and all("x" not in v for v in days.values()):
        for k, v in days.items():
            vals = [base[k]] + [x for x in v if x is not None]; new = med(vals)
            if new != base[k]: moved.append((d["id"], k, base[k], v, new))
            tt[k] = new
        d["tt"] = tt; d["ttd"] = 3; done["days"] += 1
    pts = {k: [multi.get(f"{key}|p{n}|{k}", "x") for n in range(4)] for k in HUBS if k in base}
    if pts and all("x" not in v for v in pts.values()):
        r = {}
        for k, v in pts.items():
            vals = [base[k]] + [x for x in v if x is not None]
            if len(vals) >= 3: r[k] = [min(vals), max(vals)]; spreads.append(max(vals) - min(vals))
        if r: d["ttr"] = r; done["range"] += 1
for d in A["districts"]: update(d)
for d in B["districts"]: update(d)
def regroup(areas, members):
    for x in areas:
        ds = members(x)
        if not ds or not all(d.get("ttd") == 3 for d in ds): continue
        x.setdefault("tt1", dict(x["tt"]))
        for k in list(x["tt"]):
            v = [d["tt"][k] for d in ds if d["tt"].get(k) is not None]
            if v: x["tt"][k] = med(v)
        x["ttd"] = 3; done["groups"] += 1
regroup(A["boroughs"], lambda b: [d for d in A["districts"] if d["b"] == b["name"] and d.get("tt")])
regroup(B["towns"], lambda t: [d for d in B["districts"] if d["b"] == t["name"] and d.get("tt")])
n = len(A["districts"]) + len(B["districts"])
print("districts", n, "| three-day median applied:", done["days"], "| range applied:", done["range"], "| boroughs and towns recomputed:", done["groups"])
print("times that changed from the single Tuesday:", len(moved), "| by more than 5 min:", sum(1 for m in moved if abs(m[4] - m[2]) > 5), moved[:6])
if spreads: print("range across a district, rush hour: median", statistics.median(spreads), "min | 90th percentile", sorted(spreads)[int(len(spreads) * .9)], "| largest", max(spreads))
if "--write" in sys.argv:
    dump = lambda o: json.dumps(o, separators=(",", ":"), ensure_ascii=False)
    s = s[:a0] + dump(A) + s[a1:]; B2, b0, b1 = blob("window.LHM_BELT="); s = s[:b0] + dump(B) + s[b1:]
    open(index, "w", encoding="utf-8").write(s); print("written")
