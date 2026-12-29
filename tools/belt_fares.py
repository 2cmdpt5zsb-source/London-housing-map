"""Contactless pay-as-you-go fares from commuter-belt districts to the ten London destinations, from TfL Journey Planner.
The planner returns a fare (peak and off-peak single, in pence) when the whole journey is inside the contactless
pay-as-you-go area; outside it there is no fare and none is recorded. Same request as tools/journeys.py (arriving 08:45
on Tuesday 12 January 2027, from the middle of the district); the fare kept is the one on the quickest journey.
TfL's fare engine sometimes returns no fare for a door-to-door route it can price station to station, so with --stations
every lookup still without a fare is asked again from the district's nearest rail station, and the fare on the quickest
journey that carries one is kept (marked "s": 1). The fare is the journey's total (rail plus any bus leg); off-peak is the
off-peak rail fare plus the same bus leg.
Season tickets are not in this data. Resumable. Usage: python3 belt_fares.py <index.html> <out.json> [--stations | --london]"""
import json, subprocess, sys, concurrent.futures as cf, threading
sys.path.insert(0, __file__.rsplit("/", 1)[0]); import journeys as J
index, out = sys.argv[1:3]
s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_BELT="); B = json.JSONDecoder().raw_decode(s[s.index("{", i):])[0]
i = s.index("window.LHM_POINTS="); P = json.JSONDecoder().raw_decode(s[s.index("{", i):])[0]; st = {x[0]: x for x in P["stations"]}
HUB = {k: (J.POINTS[k] if k in J.POINTS else f"{st[n][1]},{st[n][2]}") for k, n in J.HUBS.items()}
i = s.index("window.LHM_BELTPLACES="); BP = json.JSONDecoder().raw_decode(s[s.index("{", i):])[0]
SC = {x[0]: f"{x[1]},{x[2]}" for x in P["stations"] + BP["pts"]["stations"]}
try: done = json.load(open(out))
except FileNotFoundError: done = {}
lock = threading.Lock()
def one(job):
    d, k = job; key = d["id"] + "|" + k; o = SC.get(d['stn'][0]) if STN else f"{d['c'][0]},{d['c'][1]}"
    if not o: return
    u = f"https://api.tfl.gov.uk/Journey/JourneyResults/{o}/to/{HUB[k]}?date=20270112&time=0845&timeIs=Arriving&mode=tube,dlr,overground,elizabeth-line,national-rail,bus,tram,walking"
    for _ in range(4):
        r = subprocess.run(["curl", "-sS", "-m", "60", "-w", "\n%{http_code}", u], capture_output=True, text=True); body, _, code = r.stdout.rpartition("\n")
        if code == "404": v = None; break
        if code == "200":
            js = [x for x in json.loads(body).get("journeys", []) if x.get("duration", 0) > 0]
            if STN: js = [x for x in js if (x.get("fare") or {}).get("fares")]
            if not js: v = None; break
            b = min(js, key=lambda x: x["duration"]); f = (b.get("fare") or {}).get("fares") or []
            v = {"min": b["duration"], "peak": sum(x.get("peak") or 0 for x in f) or None, "off": sum(x.get("offPeak") or 0 for x in f) or None, "total": (b.get("fare") or {}).get("totalCost"), "n": len(f)}
            if STN: v["s"] = 1
            break
    else: return
    if STN and not (v and v["peak"]): return
    with lock:
        done[key] = v
        if len(done) % 100 == 0: json.dump(done, open(out, "w")); print(len(done), flush=True)
STN = "--stations" in sys.argv
if "--london" in sys.argv:   # same lookup for London's districts, door to door only
    i = s.index("window.LHM_AREAS="); B = json.JSONDecoder().raw_decode(s[s.index("{", i):])[0]
jobs = [(d, k) for d in B["districts"] for k in HUB if (not (done.get(d["id"] + "|" + k) or {}).get("peak") if STN else d["id"] + "|" + k not in done)]
print("to do", len(jobs), flush=True)
with cf.ThreadPoolExecutor(5) as ex: list(ex.map(one, jobs))
json.dump(done, open(out, "w")); print("done", len(done), "with a fare", sum(1 for v in done.values() if v and v["peak"]))
