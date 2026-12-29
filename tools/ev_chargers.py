"""Public electric vehicle chargers by council, from the Department for Transport table EVCI0102
(source: Zapmap; Open Government Licence v3). Stores, for each council the page knows, [chargers, of which 50 kW or more,
chargers per 100,000 people] at the latest date in the file, plus England's rate.
Usage: python3 -I ev_chargers.py <evci0102.ods> <index.html> <evci0101.ods> [--write]"""
import json, re, sys, zipfile
x = zipfile.ZipFile(sys.argv[1]).read("content.xml").decode(); s = open(sys.argv[2], encoding="utf-8").read()
def sheet(name):
    i = x.index('table:name="%s"' % name); j = x.find("<table:table ", i); seg = x[i:j if j > 0 else len(x)]; out = {}; head = None
    for r in re.findall(r"<table:table-row.*?</table:table-row>", seg, flags=re.S):
        c = [re.sub("<[^>]+>", "", t).strip() for t in re.findall(r"<table:table-cell[^>]*?(?:/>|>.*?</table:table-cell>)", r, flags=re.S)]
        if c and c[0] == "Local authority code": head = [h for h in c if h]; continue
        if head and len(c) >= len(head) and c[1]: out[c[1]] = c[len(head) - 1]
    return out, head[-1]
A, date = sheet("EVCI0102a"); R, _ = sheet("EVCI0102b"); P, _ = sheet("EVCI0102c")
i = s.index("window.LHM_COUNCIL="); C = json.JSONDecoder().raw_decode(s[s.index("{", i):])[0]
num = lambda v: float(v.replace(",", "")) if re.fullmatch(r"[\d,.]+", v or "") else None
out = {}; miss = []
for la in C["la"]:
    k = la if la in A else {"Bristol": "Bristol, City of"}.get(la)
    if k and num(A[k]) is not None and num(P.get(k)) is not None: out[la] = [int(num(A[k])), int(num(R[k]) or 0), round(num(P[k]))]
    else: miss.append(la)
eng = None
if len(sys.argv) > 3 and sys.argv[3].endswith(".ods"):   # England's rate comes from the regional table EVCI0101c, same date
    y = zipfile.ZipFile(sys.argv[3]).read("content.xml").decode(); i = y.index('table:name="EVCI0101c"'); seg = y[i:y.find("<table:table ", i)]; col = None
    for r in re.findall(r"<table:table-row.*?</table:table-row>", seg, flags=re.S):
        c = [re.sub("<[^>]+>", "", t).strip() for t in re.findall(r"<table:table-cell[^>]*?(?:/>|>.*?</table:table-cell>)", r, flags=re.S)]
        if "England" in c: col = c.index("England")
        elif col and c and c[0] == date.split("[")[0].strip(): eng = round(num(c[col]))
print(date, "| councils", len(out), "of", len(C["la"]), "| missing", miss[:12], "| England per 100,000:", eng, "|", {k: out.get(k) for k in ("Southwark", "Westminster", "St Albans", "Bromley")})
if "--write" in sys.argv:
    tag = "window.LHM_EV="; v = json.dumps({"asat": date.split("[")[0].strip(), "england": eng, "la": out}, separators=(",", ":"))
    if tag in s: i = s.index(tag); j = s.index("{", i); n = json.JSONDecoder().raw_decode(s[j:])[1]; s = s[:j] + v + s[j + n:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + "<script>" + tag + v + ";</script>\n" + s[a:]
    open(sys.argv[2], "w", encoding="utf-8").write(s); print("written")
