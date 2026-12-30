"""Council tax for every band, A to H, for each council on the map, from the Government's Table 9 ("Area council tax for a
dwelling": two adults, including parish and adult social care precepts). Adds "b": [A..H in whole pounds] to each council in
LHM_COUNCIL and checks London's existing figures against the same table.
Usage: python3 belt_council_tax.py <Tables_1-9_2026-27.ods> <index.html> [--write]"""
import json, sys
sys.path.insert(0, __file__.rsplit("/", 1)[0]); import ods
src, index = sys.argv[1:3]; s = open(index, encoding="utf-8").read()
tag = "<script>window.LHM_COUNCIL="; i = s.index(tag); C, n = json.JSONDecoder().raw_decode(s[i + len(tag):]); end = s.index("</script>", i)
rows = [r for r in ods.read(src)["Table_9"] if len(r) >= 14 and r[1].startswith("E0")]
norm = lambda x: x.lower().replace("&", "and").replace(",", "").replace(" upon ", " ").replace("-", " ").replace("city of ", "").replace(" city", "").strip()
T = {norm(r[2]): [round(float(v)) for v in r[6:14]] for r in rows}
miss = []
for la, v in C["la"].items():
    b = T.get(norm(la))
    if not b: miss.append(la); continue
    if v.get("t") and abs(v["t"][0] - b[3]) > 1: print("Band D differs", la, v["t"][0], b[3])
    v["b"] = b
print("councils", len(C["la"]), "with bands", sum("b" in v for v in C["la"].values()), "not matched:", miss)
i2 = s.index("window.LHM_AREAS="); A = json.JSONDecoder().raw_decode(s[s.index("{", i2):])[0]
bad = [(x["name"], x["tax"], C["la"][x["name"]].get("b")) for x in A["boroughs"] if x.get("tax") and C["la"].get(x["name"], {}).get("b") and any(abs(p - q) > 1 for p, q in zip(x["tax"], C["la"][x["name"]]["b"]))]
print("London boroughs whose existing bands differ from Table 9 by more than £1:", bad)
if "--write" in sys.argv:
    s = s[:i] + tag + json.dumps(C, separators=(",", ":"), ensure_ascii=False) + ";" + s[end:]; open(index, "w", encoding="utf-8").write(s); print("written")
