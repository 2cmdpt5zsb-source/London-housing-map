"""Rush-hour and off-peak journey times from each commuter district to the ten London hubs, from the TfL Journey Planner.

Same request the London map makes for a chosen station: door to door from a point, arriving 08:45 or 13:00 on a
Tuesday, fastest option taken. The point is the centre of where homes sold in the district. Where TfL cannot plan
from that point (it is outside the planner's street coverage), the journey is planned from the nearest rail
station instead and the district is flagged so the map can say so. Results are cached; rerun to fill gaps.
Usage: python3 journeys.py <centres.json> <naptan rail csv> <stations json from the map> <out.json>
"""
import csv, json, subprocess, sys, time, math, concurrent.futures as cf

DAY = "20270112"   # Tuesday 12 January 2027, the day used for the London figures
HUBS = {"bank": "Bank", "canary": "Canary Wharf", "oxford": "Oxford Circus", "kingsx": "King's Cross St. Pancras", "liverpool": "Liverpool Street",
        "londonbridge": "London Bridge", "paddington": "Paddington", "stratford": "Stratford", "victoria": "Victoria", "waterloo": "Waterloo"}
# Four hubs use a fixed arrival point that reproduces the London figures (checked on five districts: exact, Canary Wharf within a minute);
# the rest use the station position from the map's own station list.
POINTS = {"canary": "51.5035,-0.0187", "victoria": "51.4965,-0.1447", "paddington": "51.5154,-0.1755", "stratford": "51.5416,-0.0034"}
MODES = "tube,dlr,overground,elizabeth-line,national-rail,bus,tram,walking"

def ask(frm, to, when):
    u = f"https://api.tfl.gov.uk/Journey/JourneyResults/{frm}/to/{to}?date={DAY}&time={when}&timeIs=Arriving&mode={MODES}"
    for attempt in range(4):
        r = subprocess.run(["curl", "-sS", "-m", "90", "-w", "\n%{http_code}", u], capture_output=True, text=True)
        body, _, code = r.stdout.rpartition("\n")
        if code == "200":
            js = json.loads(body).get("journeys", [])
            return min((j["duration"] for j in js), default=None), "ok"
        if code in ("404", "300"): return None, "none"   # TfL found no route, cannot place the point, or does not know the station
        time.sleep(20 if code == "429" else 5)
    return None, "error"

def main(centres_f, naptan_f, stations_f, out_f):
    centres = json.load(open(centres_f))
    stn = {s[0]: s for s in json.load(open(stations_f))}
    hubs = {k: f"{stn[name][1]},{stn[name][2]}" for k, name in HUBS.items()}
    hubs.update(POINTS)
    rail = [(r["CommonName"], float(r["Latitude"]), float(r["Longitude"]), r["ATCOCode"]) for r in csv.DictReader(open(naptan_f, encoding="utf-8-sig"))
            if r["StopType"] == "RLY" and r["Status"] == "active" and r["Latitude"]]
    try: out = json.load(open(out_f))
    except FileNotFoundError: out = {}
    def one(oc):
        c = centres[oc]["c"]; rec = out.get(oc) or {"tt": {}}
        km = lambda s: math.hypot((s[1] - c[0]) * 111.2, (s[2] - c[1]) * 69.2)
        near = min(rail, key=km)
        if rec.get("from_station") or ask(f"{c[0]},{c[1]}", hubs["waterloo"], "0845")[1] == "none":
            # planning from the station: use the nearest one TfL's planner recognises
            near = next((s for s in sorted(rail, key=km)[:5] if ask("910G" + s[3][4:], hubs["waterloo"], "0845")[1] == "ok"), near)
        rec["station"] = [near[0].replace(" Rail Station", ""), round(math.hypot((near[1] - c[0]) * 111.2, (near[2] - c[1]) * 69.2), 1)]
        for k, to in hubs.items():
            for suffix, when in (("", "0845"), ("@off", "1300")):
                if k + suffix in rec["tt"]: continue
                if not rec.get("from_station"):
                    v, st = ask(f"{c[0]},{c[1]}", to, when)
                    if st == "none" and not rec["tt"]: rec["from_station"] = True     # first request failed: plan from the station for this district
                    elif st == "ok" and v is not None: rec["tt"][k + suffix] = v; continue
                    elif st != "none": continue
                    else: rec["tt"][k + suffix] = None; continue
                v, st = ask("910G" + near[3][4:], to, when)
                if st != "error": rec["tt"][k + suffix] = v
        return oc, rec
    with cf.ThreadPoolExecutor(3) as ex:
        for n, (oc, rec) in enumerate(ex.map(one, centres), 1):
            out[oc] = rec; json.dump(out, open(out_f, "w"))
            print(n, oc, rec.get("from_station", False), rec["station"], rec["tt"].get("waterloo"), flush=True)

if __name__ == "__main__": main(*sys.argv[1:5])
