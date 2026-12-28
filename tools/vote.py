"""2024 general election result for the Westminster constituency most homes in each area fall in, from the UK Parliament
Members API. Information only: never used in a score, filter or ranking.
Usage: python3 vote.py <work dir> <index.html> [--write]
"""
import json, subprocess, sys, collections, urllib.parse, time
work, index = sys.argv[1], sys.argv[2]
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from commuter_towns import TOWNS
adm = json.load(open(f"{work}/council/pc_adm.json")); geo = json.load(open(f"{work}/crime/pc_geo.json"))
import csv, re
lname = {r["GEOGRAPHY_CODE"]: re.sub(r" \d{3}[A-Z]$", "", r["GEOGRAPHY_NAME"]) for r in csv.DictReader(open(f"{work}/nursery/pop_all.csv")) if r["C_AGE"] == "200"}
by_d, by_b = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
for pc, (la, co, con) in adm.items():
    if not con: continue
    by_d[pc.split(" ")[0]][con] += 1
    g = geo.get(pc)
    if g: by_b[lname.get(g[0])][con] += 1
s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); A, _ = json.JSONDecoder().raw_decode(s[s.index("{", i):])
top = lambda c: [[n, round(v / sum(c.values()) * 100)] for n, v in c.most_common(3) if v / sum(c.values()) >= .1]
areas = {"d:" + d: top(c) for d, c in by_d.items()}
for b in A["boroughs"]: areas["b:" + b["name"]] = top(by_b[b["name"]])
for t, ds in TOWNS.items():
    c = collections.Counter()
    for d in ds.split(): c.update(by_d[d])
    areas["b:" + t] = top(c)
names = sorted({n for v in areas.values() for n, _ in v})
def get(path):
    for attempt in range(5):
        r = subprocess.run(["curl", "-sS", "-m", "60", "https://members-api.parliament.uk/api/" + path], capture_output=True, text=True)
        try: return json.loads(r.stdout)
        except Exception: time.sleep(5)
    raise SystemExit("failed " + path)
cache_f = f"{work}/council/ge.json"
try: res = json.load(open(cache_f))
except FileNotFoundError: res = {}
for n in names:
    if n in res: continue
    hits = [x["value"] for x in get("Location/Constituency/Search?take=20&searchText=" + urllib.parse.quote(n))["items"] if x["value"]["name"] == n and x["value"]["endDate"] is None]
    if len(hits) != 1: res[n] = None; print("no single match:", n, len(hits)); continue
    ge = [e for e in get(f"Location/Constituency/{hits[0]['id']}/ElectionResults")["value"] if e["isGeneralElection"] and e["electionDate"].startswith("2024-07-04")]
    if not ge: res[n] = None; print("no 2024 result:", n); continue
    r = get(f"Location/Constituency/{hits[0]['id']}/ElectionResult/{ge[0]['electionId']}")["value"]
    c = sorted(r["candidates"], key=lambda x: -x["votes"]); tot = sum(x["votes"] for x in c)
    res[n] = {"w": r["winningParty"]["name"], "r": r["result"], "t": round(r["turnout"] / r["electorate"] * 100, 1) if r["electorate"] else None, "m": round(r["majority"] / tot * 100, 1),
              "p": [[x["party"]["name"], round(x["votes"] / tot * 100, 1)] for x in c[:5]], "sum": tot, "turn": r["turnout"]}
    json.dump(res, open(cache_f, "w"))
json.dump(res, open(cache_f, "w"))
bad = [n for n in names if res[n] and abs(res[n]["sum"] - res[n]["turn"]) > res[n]["turn"] * .02]
print("constituencies", len(names), "| with a result", sum(1 for n in names if res[n]), "| candidate votes more than 2% away from turnout:", bad[:8])
print(areas["d:GU32"], res["East Hampshire"], areas["d:SE15"], areas["b:Southwark"])
if "--write" in sys.argv:
    tag = "<script>window.LHM_VOTE="; blob = tag + json.dumps({"areas": areas, "con": {n: {k: v[k] for k in ("w", "r", "t", "m", "p")} for n, v in res.items() if v}}, separators=(",", ":"), ensure_ascii=False) + ";</script>\n"
    if tag in s: a = s.index(tag); s = s[:a] + blob + s[s.index("</script>\n", a) + 10:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + blob + s[a:]
    open(index, "w", encoding="utf-8").write(s); print("written", len(blob))
