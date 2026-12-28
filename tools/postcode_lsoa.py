"""Looks up the 2021 neighbourhood (LSOA) and position of every postcode, in London and the commuter districts, that had a
home sale since 2015, using Postcodes.io. Used to share each neighbourhood's crimes, residents and children between the
postcode districts it overlaps, and to measure distances from where homes are.
Usage: python3 postcode_lsoa.py <work dir> <index.html>
  writes <work dir>/crime/pc_geo.json {postcode: [lsoa, lat, lon]} and pc_lsoa.json {postcode: lsoa}; rerun to fill gaps
"""
import csv, json, subprocess, sys, concurrent.futures as cf
work, index = sys.argv[1], sys.argv[2]
s = open(index, encoding="utf-8").read(); i = s.find("window.LHM_AREAS"); A, _ = json.JSONDecoder().raw_decode(s[s.find("{", i):])
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from commuter_towns import TOWNS
london = {d["id"] for d in A["districts"]} | {d for ds in TOWNS.values() for d in ds.split()}
pcs = set()
for y in range(2015, 2027):
    for r in csv.reader(open(f"{work}/pp/pp-{y}.csv")):
        if r[2].split(" ")[0] in london: pcs.add(r[2])
out_f = f"{work}/crime/pc_geo.json"
try: out = json.load(open(out_f))
except FileNotFoundError: out = {}
todo = sorted(pcs - set(out)); print(len(pcs), "postcodes,", len(todo), "to look up", flush=True)
def ask(chunk):
    for attempt in range(4):
        r = subprocess.run(["curl", "-sS", "-m", "60", "-H", "Content-Type: application/json", "-d", json.dumps({"postcodes": chunk}),
                            "https://api.postcodes.io/postcodes?filter=postcode,codes,latitude,longitude"], capture_output=True, text=True)
        try: return {x["query"]: [x["result"]["codes"].get("lsoa"), x["result"]["latitude"], x["result"]["longitude"]] if x["result"] else None for x in json.loads(r.stdout)["result"]}
        except Exception: pass
    return {}
chunks = [todo[i:i + 100] for i in range(0, len(todo), 100)]
with cf.ThreadPoolExecutor(4) as ex:
    for n, res in enumerate(ex.map(ask, chunks), 1):
        out.update(res)
        if n % 100 == 0 or n == len(chunks): json.dump(out, open(out_f, "w")); print(n, "of", len(chunks), flush=True)
json.dump({k: v[0] if v else None for k, v in out.items()}, open(f"{work}/crime/pc_lsoa.json", "w"))
