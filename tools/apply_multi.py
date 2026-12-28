"""Fold the extra lookups from journeys_multi.py into the page.
1. Each district's journey time becomes the median of three weekdays (the existing Tuesday 12 January 2027 figure plus
   Wednesday 13 and Thursday 14). Borough and town times are recomputed as the median of their districts, as before.
2. Each district gets a range across five points (its centre and four points where people live), rush hour, Tuesday.
A district is only changed when all its lookups are present, so a half-finished download changes nothing by halves.
3. With --stepfree <file>, each district gets a step-free rush-hour time per destination (key "<hub>@sf"): its usual
   time plus the extra minutes TfL's planner adds when asked for step-free routes to the same station, or none where
   TfL found no step-free route; boroughs and towns take the median of their districts that have one.
Usage: python3 apply_multi.py <multi.json> <index.html> [--stepfree stepfree.json] [--write]
"""
import json, sys, statistics, collections
multi = json.load(open(sys.argv[1])); index = sys.argv[2]; s = open(index, encoding="utf-8").read()
def blob(tag):
    i = s.index(tag); a = s.index("{", i); obj, n = json.JSONDecoder().raw_decode(s[a:]); return obj, a, a + n
A, a0, a1 = blob("window.LHM_AREAS=")
B, b0, b1 = blob("window.LHM_BELT=")
HUBS = ["bank", "canary", "oxford", "kingsx", "liverpool", "londonbridge", "paddington", "stratford", "victoria", "waterloo"]
med = lambda v: int(statistics.median(v) + 0.5)
done = collections.Counter(); moved = []; spreads = []; slower = []
SF = json.load(open(sys.argv[sys.argv.index("--stepfree") + 1])) if "--stepfree" in sys.argv else {}
def stepfree(d):
    key = "d:" + d["id"]; tt = d.get("tt") or {}; base = d.get("tt1", tt)
    v = {k: (SF.get(f"{key}|sf|{k}", "x"), SF.get(f"{key}|sfo|{k}", "x")) for k in HUBS if k in base}
    if not v or any("x" in p for p in v.values()): return
    if all(p[0] is None for p in v.values()): done["districts with no step-free answer to any destination (left as not available)"] += 1; return   # an artefact of the start point, not a finding
    for k, (sf, ordinary) in v.items():
        tt.pop(k + "@sf", None)
        if sf is None: done["no step-free route"] += 1
        elif ordinary is None: done["no ordinary journey to compare"] += 1
        else: extra = sf - ordinary; done["step-free quicker than ordinary (set to no extra)"] += extra < 0; tt[k + "@sf"] = base[k] + max(0, extra); slower.append(extra)
    d["sf"] = 1; done["sf"] += 1
def update(d):
    key = "d:" + d["id"]; tt = d.get("tt") or {}; base = d.setdefault("tt1", dict(tt))       # tt1 keeps the single-Tuesday figures
    days = {k: [multi.get(f"{key}|{day}|{k}", "x") for day in ("20270113", "20270114")] for k in list(base)}
    if base and all("x" not in v for v in days.values()):
        x = {}
        for k, v in days.items():
            vals = [base[k]] + [x for x in v if x is not None]; new = med(vals)
            if new != base[k]: moved.append((d["id"], k, base[k], v, new))
            tt[k] = new
            if max(vals) > min(vals): x.setdefault(k, [min(vals), max(vals)])
        d["tt"] = tt; d["ttd"] = 3; done["days"] += 1
        if x: d["ttx"] = x          # quickest and slowest of the three weekdays, kept only where they differ
    pts = {k: [multi.get(f"{key}|p{n}|{k}", "x") for n in range(4)] for k in HUBS if k in base}
    if pts and all("x" not in v for v in pts.values()):
        r = {}
        for k, v in pts.items():
            vals = [base[k]] + [x for x in v if x is not None]
            if len(vals) >= 3: r[k] = [min(vals), max(vals)]; spreads.append(max(vals) - min(vals))
        if r: d["ttr"] = r; done["range"] += 1
# Step-free is applied to London only. Outside London TfL's planner gave erratic answers (no route at all from the Medway
# towns, detours of four hours from Tunbridge Wells), so those results are not used.
for d in A["districts"] + B["districts"]: update(d)
for d in A["districts"]: stepfree(d)
def regroup_sf(areas, members):
    for x in areas:
        ds = members(x)
        ds = [d for d in ds if d.get("sf")]
        if not ds: continue
        for k in HUBS:
            v = [d["tt"][k + "@sf"] for d in ds if d["tt"].get(k + "@sf") is not None]; x["tt"].pop(k + "@sf", None)
            if len(v) * 2 >= len(ds): x["tt"][k + "@sf"] = med(v)       # only when at least half its districts have a step-free route
        x["sf"] = 1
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
regroup_sf(A["boroughs"], lambda b: [d for d in A["districts"] if d["b"] == b["name"] and d.get("tt")])
n = len(A["districts"]) + len(B["districts"])
print("districts", n, "| three-day median applied:", done["days"], "| range applied:", done["range"], "| boroughs and towns recomputed:", done["groups"])
print("times that changed from the single Tuesday:", len(moved), "| by more than 5 min:", sum(1 for m in moved if abs(m[4] - m[2]) > 5), moved[:6])
if SF: print("step-free applied to", done["sf"], "districts |", {k: v for k, v in done.items() if "step-free" in k or "ordinary" in k}, "| extra minutes: median", statistics.median(slower) if slower else None, "| 90th percentile", sorted(slower)[int(len(slower) * .9)] if slower else None)
if spreads: print("range across a district, rush hour: median", statistics.median(spreads), "min | 90th percentile", sorted(spreads)[int(len(spreads) * .9)], "| largest", max(spreads))
if "--write" in sys.argv:
    dump = lambda o: json.dumps(o, separators=(",", ":"), ensure_ascii=False)
    s = s[:a0] + dump(A) + s[a1:]; B2, b0, b1 = blob("window.LHM_BELT="); s = s[:b0] + dump(B) + s[b1:]
    open(index, "w", encoding="utf-8").write(s); print("written")
