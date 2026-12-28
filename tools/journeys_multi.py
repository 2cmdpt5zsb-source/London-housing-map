"""Extra journey lookups that make the map's journey times sturdier, from the same TfL Journey Planner request as before.
1. Two more weekdays (Wednesday 13 and Thursday 14 January 2027) for every area's centre point, rush hour and off-peak,
   so the map can show the median of three weekdays rather than one Tuesday.
With --stepfree it instead looks up, into a separate file, the rush-hour Tuesday journey from each district's centre to
each destination station twice: ordinarily, and using only routes TfL marks step-free from street to platform.
2. For each postcode district, rush-hour times on the Tuesday from four more points where people live (the home postcodes
   at the 10th and 90th percentile north-south and east-west), so the map can show a range across the district.
Resumable. Usage: python3 journeys_multi.py <index.html> <work dir> <out.json>
"""
import json, subprocess, sys, time, concurrent.futures as cf, collections
sys.path.insert(0, __file__.rsplit("/", 1)[0]); import journeys as J
index, work, out_f = sys.argv[1:4]
s = open(index, encoding="utf-8").read()
def blob(tag):
    i = s.index(tag); return json.JSONDecoder().raw_decode(s[s.index("{", i):])[0]
A, B = blob("window.LHM_AREAS="), blob("window.LHM_BELT=")
stn = {x[0]: x for x in blob("window.LHM_POINTS=")["stations"]}
hubs = {k: f"{stn[name][1]},{stn[name][2]}" for k, name in J.HUBS.items()}; hubs.update(J.POINTS)
belt_tt = json.load(open(f"{work}/work/tt.json")); naptan = {}
import csv, math
rail = [(r["CommonName"].replace(" Rail Station", ""), r["ATCOCode"]) for r in csv.DictReader(open(f"{work}/work/naptan910.csv", encoding="utf-8-sig")) if r["StopType"] == "RLY"]
code = {n: "910G" + c[4:] for n, c in rail}
origins = {}                                   # key -> origin string for the centre point
for d in A["districts"]: origins["d:" + d["id"]] = f"{d['c'][0]},{d['c'][1]}"
# boroughs and towns are not looked up: their times are the median of their districts' times, as in the existing map
for d in B["districts"]:
    rec = belt_tt.get(d["id"], {})
    origins["d:" + d["id"]] = code.get(rec.get("station", [""])[0]) if rec.get("from_station") else f"{d['c'][0]},{d['c'][1]}"
homes = collections.defaultdict(list)
for pc, v in json.load(open(f"{work}/crime/pc_geo.json")).items():
    if v: homes[pc.split(" ")[0]].append((v[1], v[2]))
def spread(d):
    h = homes.get(d, []); 
    if len(h) < 40: return []
    la = sorted(h); lo = sorted(h, key=lambda p: p[1]); n = len(h)
    return [la[int(n * .1)], la[int(n * .9)], lo[int(n * .1)], lo[int(n * .9)]]
STEPFREE = "--stepfree" in sys.argv
# Step-free lookups end at the station itself (TfL station identifiers), because TfL returns "no journey" for some map points
# when asked for step-free routes. Journeys to a station identifier run 3 to 12 minutes shorter than to the street point the
# map uses, so each step-free lookup ("sf", TfL's StepFreeToPlatform) is paired with an ordinary one to the same identifier
# ("sfo"); the map adds the difference between the two to its usual time.
SF_IDS = {"bank": "940GZZLUBNK", "canary": "940GZZLUCYF", "oxford": "940GZZLUOXC", "kingsx": "940GZZLUKSX", "liverpool": "910GLIVST",
          "londonbridge": "910GLNDNBDC", "paddington": "910GPADTON", "stratford": "910GSTFD", "victoria": "910GVICTRIC", "waterloo": "910GWATRLMN"}
def ask(frm, to, when, day):
    sf = day.endswith("sf"); day = day[:8]
    u = f"https://api.tfl.gov.uk/Journey/JourneyResults/{frm}/to/{to}?date={day}&time={when}&timeIs=Arriving&mode={J.MODES}" + ("&accessibilityPreference=StepFreeToPlatform" if sf else "")
    for attempt in range(4):
        r = subprocess.run(["curl", "-sS", "-m", "90", "-w", "\n%{http_code}", u], capture_output=True, text=True); body, _, c = r.stdout.rpartition("\n")
        if c == "200":
            try: return min((j["duration"] for j in json.loads(body).get("journeys", [])), default=None), "ok"
            except Exception: pass
        if c in ("404", "300"): return None, "none"
        time.sleep(20 if c == "429" else 5)
    return None, "error"
try: out = json.load(open(out_f))
except FileNotFoundError: out = {}
jobs = []
for key, o in origins.items():
    if not o: continue
    for day in ("20270113", "20270114"):
        for hub, to in hubs.items():
            for suf, when in (("", "0845"), ("@off", "1300")): jobs.append((f"{key}|{day}|{hub}{suf}", o, to, when, day))
for key in origins:
    if key.startswith("d:") and "," in (origins[key] or ""):
        for n, (la, lo) in enumerate(spread(key[2:])):
            for hub, to in hubs.items(): jobs.append((f"{key}|p{n}|{hub}", f"{la},{lo}", to, "0845", "20270112"))
if STEPFREE: jobs = [(f"{key}|{tag}|{hub}", o, to, "0845", "20270112sf" if tag == "sf" else "20270112") for key, o in origins.items() if o for hub, to in SF_IDS.items() for tag in ("sfo", "sf")]
if "--test" in sys.argv and STEPFREE: jobs = [j for j in jobs if j[0].split("|")[0] in ("d:SE15", "d:E15") and j[0].split("|")[2] in ("bank", "oxford")]; out = {}
elif "--test" in sys.argv: jobs = [(f"{k}|20270112|{h}", origins[k], hubs[h], "0845", "20270112") for k in ("d:SE15", "d:GU32", "d:AL1") for h in ("bank", "waterloo", "canary")]; out = {}
todo = [j for j in jobs if j[0] not in out]; print(len(jobs), "lookups,", len(todo), "to do", flush=True)
def run(j):
    v, st = ask(j[1], j[2], j[3], j[4]); return j[0], v, st
with cf.ThreadPoolExecutor(2 if STEPFREE else 4) as ex:
    for n, (k, v, st) in enumerate(ex.map(run, todo), 1):
        if st != "error": out[k] = v
        if "--test" in sys.argv: print(k, v, st)
        elif n % 200 == 0 or n == len(todo): json.dump(out, open(out_f, "w")); print(n, "of", len(todo), flush=True)
