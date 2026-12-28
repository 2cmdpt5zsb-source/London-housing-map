"""Cycling time and route distance from the centre of every London borough and postcode district to each of the map's ten
destinations, from the TfL Journey Planner (mode=cycle, cycling all the way). Saves after every area; rerun to fill gaps.
Usage: python3 cycle.py <index.html> <stations json> <out.json>
"""
import json, subprocess, sys, time, concurrent.futures as cf
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from journeys import HUBS, POINTS, DAY

def ask(frm, to):
    u = f"https://api.tfl.gov.uk/Journey/JourneyResults/{frm}/to/{to}?date={DAY}&time=0845&timeIs=Arriving&mode=cycle&cyclePreference=AllTheWay"
    for attempt in range(4):
        r = subprocess.run(["curl", "-sS", "-m", "90", "-w", "\n%{http_code}", u], capture_output=True, text=True)
        body, _, code = r.stdout.rpartition("\n")
        if code == "200":
            js = [j for j in json.loads(body).get("journeys", []) if all(l["mode"]["id"] in ("cycle", "walking") for l in j["legs"])]
            if not js: return None, "ok"
            j = min(js, key=lambda j: j["duration"])
            return [j["duration"], round(sum(l.get("distance", 0) for l in j["legs"]) / 1000, 1)], "ok"
        if code in ("404", "300"): return None, "ok"
        time.sleep(20 if code == "429" else 5)
    return None, "error"

def main(index, stations_f, out_f):
    s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); A, _ = json.JSONDecoder().raw_decode(s[s.index("{", i):])
    stn = {x[0]: x for x in json.load(open(stations_f))}
    hubs = {k: f"{stn[name][1]},{stn[name][2]}" for k, name in HUBS.items()}; hubs.update(POINTS)
    areas = {"d:" + d["id"]: d["c"] for d in A["districts"]}; areas.update({"b:" + b["name"]: b["c"] for b in A["boroughs"]})
    try: out = json.load(open(out_f))
    except FileNotFoundError: out = {}
    def one(key):
        rec = out.get(key) or {}
        for k, to in hubs.items():
            if k in rec: continue
            v, st = ask(f"{areas[key][0]},{areas[key][1]}", to)
            if st == "ok": rec[k] = v
        return key, rec
    todo = [k for k in areas if len(out.get(k) or {}) < len(hubs)]
    with cf.ThreadPoolExecutor(4) as ex:
        for n, (key, rec) in enumerate(ex.map(one, todo), 1):
            out[key] = rec; json.dump(out, open(out_f, "w"))
            if n % 20 == 0 or n == len(todo): print(n, "of", len(todo), key, rec.get("bank"), flush=True)

if __name__ == "__main__": main(*sys.argv[1:4])
