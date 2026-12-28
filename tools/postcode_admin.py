"""Council, county and Westminster constituency of every home postcode already positioned by postcode_lsoa.py, from Postcodes.io.
Usage: python3 postcode_admin.py <work dir>    writes <work dir>/council/pc_adm.json {postcode: [council, county, constituency]}
"""
import json, subprocess, sys, concurrent.futures as cf
work = sys.argv[1]; out_f = f"{work}/council/pc_adm.json"
pcs = [k for k, v in json.load(open(f"{work}/crime/pc_geo.json")).items() if v]
try: out = json.load(open(out_f))
except FileNotFoundError: out = {}
todo = sorted(set(pcs) - set(out)); print(len(pcs), "postcodes,", len(todo), "to look up", flush=True)
def ask(chunk):
    for attempt in range(4):
        r = subprocess.run(["curl", "-sS", "-m", "60", "-H", "Content-Type: application/json", "-d", json.dumps({"postcodes": chunk}),
                            "https://api.postcodes.io/postcodes?filter=postcode,admin_district,admin_county,parliamentary_constituency_2024,parliamentary_constituency"], capture_output=True, text=True)
        try: return {x["query"]: [x["result"]["admin_district"], x["result"]["admin_county"], x["result"].get("parliamentary_constituency_2024") or x["result"].get("parliamentary_constituency")] for x in json.loads(r.stdout)["result"] if x["result"]}
        except Exception: pass
    return {}
chunks = [todo[i:i + 100] for i in range(0, len(todo), 100)]
with cf.ThreadPoolExecutor(4) as ex:
    for n, res in enumerate(ex.map(ask, chunks), 1):
        out.update(res)
        if n % 200 == 0 or n == len(chunks): json.dump(out, open(out_f, "w")); print(n, "of", len(chunks), flush=True)
