"""Restaurants, cafes, pubs and bars from the Food Standards Agency's Food Hygiene Rating Scheme register, for the London
boroughs and the main council of every commuter district. Usage: python3 get_food.py <index.html> <centres.json> <out.json>
Each place: [name, "R" restaurant/cafe/canteen or "P" pub/bar/nightclub, lat, lon, postcode]. Places with no map position
(a few home-based or mobile businesses) are left out.
"""
import json, subprocess, sys, time
ALIAS = {"Cambridge": "Cambridge City", "Oxford": "Oxford City", "Southend-on-Sea": "Southend-On-Sea", "St Albans": "St Albans City", "Winchester": "Winchester City",
         "City of London": "City of London Corporation", "Kingston upon Thames": "Kingston-Upon-Thames", "Richmond upon Thames": "Richmond-Upon-Thames"}
def get(path, need=None):
    for attempt in range(6):
        r = subprocess.run(["curl", "-sS", "-m", "120", "-H", "x-api-version: 2", "-H", "accept: application/json", "https://api.ratings.food.gov.uk/" + path], capture_output=True, text=True)
        try:
            d = json.loads(r.stdout)
            if need is None or need in d: return d
        except Exception: pass
        time.sleep(10)
    raise SystemExit("failed: " + path)
index, centres_f, out_f = sys.argv[1:4]
TYPES = (("S", 7840),) if "--supermarkets" in sys.argv else (("R", 1), ("P", 7843))   # --supermarkets: "Retailers - supermarkets/hypermarkets" only
s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); A, _ = json.JSONDecoder().raw_decode(s[s.index("{", i):])
want = {b["name"] for b in A["boroughs"]} | {v["la"] for v in json.load(open(centres_f)).values()}
ids = {a["Name"]: a["LocalAuthorityId"] for a in get("Authorities/basic")["authorities"]}
missing = [w for w in want if ALIAS.get(w, w) not in ids]; assert not missing, missing
try: out = json.load(open(out_f))
except FileNotFoundError: out = {}
for n, w in enumerate(sorted(want), 1):
    if w in out: continue
    rows = []
    for code, bt in TYPES:
        page = 1
        while True:
            d = get(f"Establishments?localAuthorityId={ids[ALIAS.get(w, w)]}&businessTypeId={bt}&pageSize=5000&pageNumber={page}", "establishments")
            for e in d["establishments"]:
                g = e.get("geocode") or {}
                if g.get("latitude") and g.get("longitude"): rows.append([e["BusinessName"], code, round(float(g["latitude"]), 5), round(float(g["longitude"]), 5), e.get("PostCode") or ""])
            if page >= d["meta"]["totalPages"]: break
            page += 1
    out[w] = rows; json.dump(out, open(out_f, "w")); print(n, w, len(rows), flush=True)
