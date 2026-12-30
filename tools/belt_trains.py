"""How often trains run from each commuter-belt station to its London terminus, with the first train in and the last train
home, from TfL Journey Planner timetables (the same service as tools/journeys.py; Tuesday 12 January 2027).
For each station the terminus is the one of six London termini with the shortest journey from the station's district.
 - trains in the morning peak: distinct departure times of the first train leg, leaving 07:00 to 08:59, on journeys no more
   than half as long again as the quickest, with no bus or coach leg. The planner returns about three journeys a call, so calls
   are chained from the minute after the last departure seen.
 - first train: earliest such departure from 03:00.
 - last train home: of the all-rail journeys from the terminus arriving by 03:00 the next morning, the one that sets off latest;
   the time given is when its first train or Tube leaves the terminus, so it holds even where the journey involves a change.
Resumable. Usage: python3 belt_trains.py <index.html> <out.json>"""
import json, subprocess, sys, urllib.parse, concurrent.futures as cf, threading
index, out = sys.argv[1:3]; s = open(index, encoding="utf-8").read(); dec = json.JSONDecoder()
B = dec.raw_decode(s[s.index("{", s.index("window.LHM_BELT=")):])[0]
TERM = {"kingsx": "1000129", "liverpool": "1000138", "paddington": "1000174", "victoria": "1000248", "waterloo": "1000254", "londonbridge": "1000139"}
want = {}
for d in B["districts"]:
    st = (d.get("stn") or [None])[0]; tt = {k: v for k, v in (d.get("tt") or {}).items() if k in TERM and v is not None}
    if not st or not tt: continue
    k = min(tt, key=tt.get)
    if st not in want or tt[k] < want[st][1]: want[st] = (k, tt[k])
try: done = json.load(open(out))
except FileNotFoundError: done = {}
lock = threading.Lock(); BASE = "https://api.tfl.gov.uk/"
def get(u):
    for _ in range(3):
        r = subprocess.run(["curl", "-sS", "-m", "60", "-w", "\n%{http_code}", u], capture_output=True, text=True); body, _, code = r.stdout.rpartition("\n")
        if code == "200": return json.loads(body)
        if code == "404": return {}
    return None
def sid(name):
    j = get(BASE + "StopPoint/Search/" + urllib.parse.quote(name) + "?modes=national-rail,elizabeth-line,overground,tube") or {}
    cl = lambda t: t.lower().replace(" rail station", "").replace(" underground station", "").strip(); w = cl(name)
    m = [x for x in j.get("matches", []) if cl(x.get("name", "")) == w]
    if not m: return None
    i = m[0]["id"]
    if i.startswith("HUB"):   # an interchange: the planner needs the rail station inside it (or, failing that, the Underground one)
        kids = [c["id"] for c in (get(BASE + "StopPoint/" + i) or {}).get("children", [])]
        i = next((k for k in kids if k.startswith("910G")), next((k for k in kids if k.startswith("940G")), None))
    return i
RAILM = ("national-rail", "elizabeth-line", "overground", "tube")
def trains(js):
    o = []
    for x in js:
        legs = [l for l in x.get("legs", []) if l["mode"]["id"] != "walking"]
        if not legs or any(l["mode"]["id"] not in RAILM for l in legs): continue
        nm = lambda pt: pt.get("commonName", "").replace(" Rail Station", "").replace(" Underground Station", "")
        o.append((legs[0]["departureTime"][11:16], x["duration"], nm(legs[0]["arrivalPoint"]), legs[0]["duration"], legs[-1]["departureTime"][11:16], nm(legs[-1]["departurePoint"]), legs[0]["departureTime"]))
    return o
def q(a, b, date, time, arr=False):
    j = get(f"{BASE}Journey/JourneyResults/{a}/to/{b}?date={date}&time={time}&timeIs={'Arriving' if arr else 'Departing'}&mode=national-rail,elizabeth-line,overground,tube,walking")
    return None if j is None else trains(j.get("journeys", []))
def one(st):
    hub, _ = want[st]; o = sid(st)
    if not o: res = {"hub": hub, "err": "station not found by name"}
    else:
        seen = {}; t = "0700"; fail = False
        for _ in range(14):
            r = q(o, TERM[hub], "20270112", t)
            if r is None: fail = True; break
            new = [x for x in r if x[0] not in seen and "07:00" <= x[0] < "09:00"]
            for x in r:
                if x[0] not in seen or x[1] < seen[x[0]][1]: seen[x[0]] = x
            later = [x[0] for x in r]
            if not later or max(later) >= "09:00" or not new and max(later) <= t[:2] + ":" + t[2:]: break
            m = max(later); mm = int(m[:2]) * 60 + int(m[3:]) + 1; t = f"{mm // 60:02d}{mm % 60:02d}"
        pk = {k: v for k, v in seen.items() if "07:00" <= k < "09:00"}
        if fail or not pk: res = {"hub": hub, "err": "no peak trains returned"}
        else:
            best = min(v[1] for v in pk.values()); good = sorted(k for k, v in pk.items() if v[1] <= best * 1.5)
            ends = [pk[k][2] for k in good]; to = max(set(ends), key=ends.count); leg = min(pk[k][3] for k in good if pk[k][2] == to)
            f = q(o, TERM[hub], "20270112", "0300"); l = q(TERM[hub], o, "20270113", "0300", True)
            first = min((x[0] for x in (f or []) if x[1] <= best * 1.5 + 10), default=None)
            lg = [x for x in (l or []) if x[1] <= best * 1.5 + 10]; last = max(lg, key=lambda x: x[6]) if lg else None
            res = {"hub": hub, "id": o, "n": len(good), "to": to, "share": round(ends.count(to) / len(ends), 2), "leg": leg, "quick": best, "deps": good, "first": first, "last": last[0] if last else None}
    with lock:
        done[st] = res
        if len(done) % 10 == 0: json.dump(done, open(out, "w")); print(len(done), flush=True)
todo = [st for st in want if st not in done]; print("stations", len(want), "to do", len(todo), flush=True)
with cf.ThreadPoolExecutor(4) as ex: list(ex.map(one, todo))
json.dump(done, open(out, "w")); print("done", len(done), "with trains", sum(1 for v in done.values() if v.get("n")))
