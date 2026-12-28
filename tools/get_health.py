"""GP practices and community pharmacies for every postcode district on the map, from the NHS Organisation Data Service
(ORD API), placed at their postcode with Postcodes.io. GP practice = active prescribing cost centre (RO177) with the GP
practice role (RO76); pharmacy = active RO182. Usage: python3 get_health.py <index.html> <out.json>
Output: {"G": [[name, lat, lon, postcode], ...], "P": [...]}
"""
import json, subprocess, sys, time
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from commuter_towns import TOWNS
index, out_f = sys.argv[1:3]
s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); A, _ = json.JSONDecoder().raw_decode(s[s.index("{", i):])
districts = sorted({d["id"] for d in A["districts"]} | {d for ds in TOWNS.values() for d in ds.split()})
def get(url):
    for attempt in range(5):
        r = subprocess.run(["curl", "-sS", "-m", "90", url], capture_output=True, text=True)
        try: return json.loads(r.stdout)["Organisations"]
        except Exception: time.sleep(8)
    raise SystemExit("failed: " + url)
try: raw = json.load(open(out_f + ".raw"))
except FileNotFoundError: raw = {}
for n, d in enumerate(districts, 1):
    if d in raw: continue
    rec = {}
    for code, q in (("G", "PrimaryRoleId=RO177&NonPrimaryRoleId=RO76"), ("P", "PrimaryRoleId=RO182")):
        rows = get(f"https://directory.spineservices.nhs.uk/ORD/2-0-0/organisations?{q}&Status=Active&PostCode={d}&Limit=1000")
        rec[code] = [[o["Name"], o["PostCode"]] for o in rows if o.get("PostCode", "").split(" ")[0] == d]
    raw[d] = rec
    if n % 20 == 0 or n == len(districts): json.dump(raw, open(out_f + ".raw", "w")); print(n, "of", len(districts), d, len(rec["G"]), len(rec["P"]), flush=True)
json.dump(raw, open(out_f + ".raw", "w"))
pcs = sorted({o[1] for rec in raw.values() for rows in rec.values() for o in rows}); pos = {}
for i in range(0, len(pcs), 100):
    r = subprocess.run(["curl", "-sS", "-m", "60", "-H", "Content-Type: application/json", "-d", json.dumps({"postcodes": pcs[i:i + 100]}), "https://api.postcodes.io/postcodes?filter=postcode,latitude,longitude"], capture_output=True, text=True)
    for x in json.loads(r.stdout)["result"]:
        if x["result"] and x["result"]["latitude"]: pos[x["query"]] = [round(x["result"]["latitude"], 5), round(x["result"]["longitude"], 5)]
import re
# The GP list carries some services that are not a surgery a resident can register with, and the pharmacy list some
# internet-only pharmacies. Names that say so are left out.
NOT_GP = re.compile(r"COVID|ALLOCATION SCHEME|GYNAECOLOGY|PAEDIATRIC|\bCAS\b|EXTENDED ACCESS|ENHANCED ACCESS|WALK[- ]?IN|CARE HOME|HOSPITAL|OUT OF HOURS|\bOOH\b|HUB\b|URGENT|DERMATOLOGY|\bMSK\b|HOMELESS|PRISON|\bHMP\b|VACCINATION|FEDERATION|ANTICOAG|DIABETES|MINOR SURGERY|UNIVERSITY HEALTH CENTRE WALK|SPECIAL", re.I)
NOT_PH = re.compile(r"WWW\.|\.COM\b|\.CO\.UK|ONLINE|INTERNET|DIRECT\b", re.I)
dropped = {c: sorted({o[0] for rec in raw.values() for o in rec[c] if (NOT_GP if c == "G" else NOT_PH).search(o[0])}) for c in ("G", "P")}
print("left out by name:", {c: len(v) for c, v in dropped.items()}, dropped["G"][:60], dropped["P"][:30])
out = {c: [[o[0], *pos[o[1]], o[1]] for rec in raw.values() for o in rec[c] if o[1] in pos and not (NOT_GP if c == "G" else NOT_PH).search(o[0])] for c in ("G", "P")}
json.dump(out, open(out_f, "w")); print("GP practices", len(out["G"]), "pharmacies", len(out["P"]), "| unplaced", sum(len(rec[c]) for rec in raw.values() for c in rec) - len(out["G"]) - len(out["P"]))
