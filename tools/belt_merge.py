"""Fold the commuter-belt layers built by belt_bus.py, belt_nursery.py, belt_parks.py, belt_flood.py, belt_air.py,
belt_noise.py and belt_fares.py into the page. Distances use the home-postcode figures (am_homes), the same basis as
the belt's stations, supermarkets and schools; London's own distances are measured across the whole district outline.
Each layer is optional: a missing file is skipped. Usage: python3 belt_merge.py <belt2 dir> <index.html> [--write]"""
import json, os, sys, statistics
d, index = sys.argv[1:3]; s = open(index, encoding="utf-8").read()
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from commuter_towns import TOWNS
def load(n): return json.load(open(f"{d}/{n}.json")) if os.path.exists(f"{d}/{n}.json") else None
def get(tag):
    i = s.index(tag); j = s.index("{", i); v, n = json.JSONDecoder().raw_decode(s[j:]); return v, j, n
def put(tag, v):
    global s
    if tag in s: _, j, n = get(tag); s = s[:j] + json.dumps(v, separators=(",", ":"), ensure_ascii=False) + s[j + n:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + "<script>" + tag + json.dumps(v, separators=(",", ":"), ensure_ascii=False) + ";</script>\n" + s[a:]
P, _, _ = get("window.LHM_BELTPLACES=")
for name in ("bus", "nursery", "parks"):
    L = load(name)
    if not L: continue
    n = 0
    for k, v in L["areas"].items():
        if k not in P["areas"]: continue
        P["areas"][k]["am"].update({a: b for a, b in v["am_homes"].items() if b is not None}); P["areas"][k]["ct"].update(v.get("ct") or {}); n += 1
    if name == "nursery": P["pts"]["nurseries"] = L["pts"]
    print(name, "merged into", n, "areas")
put("window.LHM_BELTPLACES=", P)
env = {}
for name in ("flood", "air", "noise"):
    L = load(name)
    if not L: continue
    for k, v in L["areas"].items(): env.setdefault(k, {}).update({a: b for a, b in v.items() if b is not None and a in ("flood", "surf", "pm25", "road", "rail")})
    pass; print(name, len(L["areas"]), "areas", list(L["areas"].items())[0])
if env: put("window.LHM_BELTENV=", env)
F = load("fares")
if F:
    B, _, _ = get("window.LHM_BELT="); out = {}
    for x in B["districts"]:
        # fare = the journey's total (rail plus any bus leg); off-peak = off-peak rail fare plus the same bus leg
        r = {k.split("|")[1]: [v["total"], v["off"] + v["total"] - v["peak"]] for k, v in F.items() if k.split("|")[0] == x["id"] and v and v.get("peak") and v.get("off") and v.get("total") and v["total"] >= v["peak"]}
        if r: out["d:" + x["id"]] = r
    for t, ds in TOWNS.items():   # a town's fare to a destination: the middle value of its districts that have one
        r = {}
        for h in {h for dd in ds.split() for h in out.get("d:" + dd, {})}:
            v = [out["d:" + dd][h] for dd in ds.split() if h in out.get("d:" + dd, {})]
            r[h] = [int(statistics.median_low(x[0] for x in v)), int(statistics.median_low(x[1] for x in v))]
        if r: out["b:" + t] = r
    put("window.LHM_BELTFARE=", {"asat": "29 December 2026", "areas": out}); print("fares: districts", sum(k[0] == "d" for k in out), "towns", sum(k[0] == "b" for k in out), "of", len(F), "lookups")
LF = load("london_fares")   # same lookup for London districts; a borough takes the middle value of its districts
if LF:
    A, _, _ = get("window.LHM_AREAS="); out = {}; byb = {}
    for x in A["districts"]:
        r = {k.split("|")[1]: [v["total"], v["off"] + v["total"] - v["peak"]] for k, v in LF.items() if k.split("|")[0] == x["id"] and v and v.get("peak") and v.get("off") and v.get("total") and v["total"] >= v["peak"]}
        if r: out["d:" + x["id"]] = r; byb.setdefault(x["b"], []).append(r)
    for b, rs in byb.items():
        out["b:" + b] = {h: [int(statistics.median_low(r[h][0] for r in rs if h in r)), int(statistics.median_low(r[h][1] for r in rs if h in r))] for h in {h for r in rs for h in r}}
    put("window.LHM_LONFARE=", {"asat": "30 December 2026", "areas": out}); print("london fares: districts", sum(k[0] == "d" for k in out), "boroughs", sum(k[0] == "b" for k in out))
if "--write" in sys.argv: open(index, "w", encoding="utf-8").write(s); print("written")
