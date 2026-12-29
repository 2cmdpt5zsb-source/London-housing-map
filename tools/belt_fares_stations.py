"""Third pass: commuter lookups still without a fare, asked station-to-hub with the hub's TfL place id (which the fare engine prices)."""
import json, subprocess, sys, concurrent.futures as cf, threading
index, out = sys.argv[1:3]
s = open(index, encoding="utf-8").read(); dec = json.JSONDecoder()
def blob(n): i = s.index("window." + n + "="); return dec.raw_decode(s[s.index("{", i):])[0]
B = blob("LHM_BELT"); P = blob("LHM_POINTS"); BP = blob("LHM_BELTPLACES")
SC = {x[0]: f"{x[1]},{x[2]}" for x in P["stations"] + BP["pts"]["stations"]}
ICS = {"bank": "1000013", "liverpool": "1000138", "kingsx": "1000129", "oxford": "1000173", "canary": "1000038", "londonbridge": "1000139", "paddington": "1000174", "victoria": "1000248", "waterloo": "1000254", "stratford": "1000226"}
done = json.load(open(out)); lock = threading.Lock(); got = [0]
import urllib.parse
IDS = {}
def sid(name):
    if name not in IDS:
        r = subprocess.run(["curl", "-sS", "-m", "40", "https://api.tfl.gov.uk/StopPoint/Search/" + urllib.parse.quote(name) + "?modes=national-rail,elizabeth-line"], capture_output=True, text=True)
        try: m = json.loads(r.stdout).get("matches", [])
        except Exception: m = []
        want = name.lower().replace(" rail station", "").strip()
        m = [x for x in m if x.get("name", "").lower().replace(" rail station", "").strip() == want]
        IDS[name] = m[0]["id"] if m else None
    return IDS[name]
def one(job):
    d, k = job; o = sid(d["stn"][0])
    if not o: return
    u = f"https://api.tfl.gov.uk/Journey/JourneyResults/{o}/to/{ICS[k]}?date=20270112&time=0845&timeIs=Arriving&mode=tube,dlr,overground,elizabeth-line,national-rail,bus,tram,walking"
    for _ in range(3):
        r = subprocess.run(["curl", "-sS", "-m", "60", "-w", "\n%{http_code}", u], capture_output=True, text=True); body, _, code = r.stdout.rpartition("\n")
        if code == "200":
            js = [x for x in json.loads(body).get("journeys", []) if x.get("duration", 0) > 0 and (x.get("fare") or {}).get("fares")]
            if not js: return
            b = min(js, key=lambda x: x["duration"]); f = b["fare"]["fares"]; pk = sum(x.get("peak") or 0 for x in f)
            if not pk: return
            with lock:
                old = done.get(d["id"] + "|" + k) or {}
                done[d["id"] + "|" + k] = {"min": old.get("min", b["duration"]), "peak": pk, "off": sum(x.get("offPeak") or 0 for x in f) or None, "total": b["fare"].get("totalCost"), "n": len(f), "s": 1}; got[0] += 1
            return
        if code == "404": return
jobs = [(d, k) for d in B["districts"] for k in ICS if not (done.get(d["id"] + "|" + k) or {}).get("peak")]
print("to do", len(jobs), flush=True)
with cf.ThreadPoolExecutor(5) as ex: list(ex.map(one, jobs))
json.dump(done, open(out, "w")); print("new fares", got[0], "with a fare", sum(1 for v in done.values() if v and v["peak"]), "of", len(done))
