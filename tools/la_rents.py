"""Council-area average private rents for the commuter belt, from the ONS Price Index of Private Rents (latest month).
Outside London the ONS publishes rents only for whole council areas, so these are shown as "council-area average" and
are never ranked against London's postcode-district rents.
Usage: python3 la_rents.py <work dir> <index.html> [--write]    needs <work dir>/rent/pipr.xlsx and council/pc_adm.json
"""
import json, sys, collections, openpyxl
work, index = sys.argv[1], sys.argv[2]
ws = openpyxl.load_workbook(f"{work}/rent/pipr.xlsx", read_only=True)["Table 1"]
it = ws.iter_rows(values_only=True); head = None; latest = {}
for r in it:
    if head is None:
        if r and r[0] == "Time period": head = {h: i for i, h in enumerate(r) if h}
        continue
    if r[0] is None: continue
    latest[r[head["Area name"]]] = r          # rows are in date order, so the last one kept is the newest month
num = lambda v: round(float(v)) if isinstance(v, (int, float)) or (isinstance(v, str) and v.replace(".", "").isdigit()) else None
cols = [("all", "Rental price"), ("b1", "Rental price one bed"), ("b2", "Rental price two bed"), ("b3", "Rental price three bed"), ("b4", "Rental price four or more bed")]
missing_cols = [c for _, c in cols if c not in head]; assert not missing_cols, (missing_cols, list(head))
adm = json.load(open(f"{work}/council/pc_adm.json")); las = {v[0] for v in adm.values() if v[0]}
out = {}
for la in sorted(las):
    r = latest.get(la)
    if r: out[la] = [num(r[head[c]]) for _, c in cols]
month = str(max(r[0] for r in latest.values()))[:7]
print("month", month, "| councils with rents", len(out), "of", len(las), "| missing", sorted(las - set(out))[:10])
print({k: out.get(k) for k in ("East Hampshire", "Reading", "Guildford", "Southwark")}, "England", [num(latest["England"][head[c]]) for _, c in cols])
if "--write" in sys.argv:
    s = open(index, encoding="utf-8").read()
    tag = "<script>window.LHM_LARENT="; blob = tag + json.dumps({"month": month, "la": out}, separators=(",", ":"), ensure_ascii=False) + ";</script>\n"
    if tag in s: a = s.index(tag); s = s[:a] + blob + s[s.index("</script>\n", a) + 10:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + blob + s[a:]
    open(index, "w", encoding="utf-8").write(s); print("written")
