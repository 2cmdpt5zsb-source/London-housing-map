"""Council tax level and rises, and government emergency financial support, for each council the map covers.
Band D:  MHCLG live table "Band D council tax figures 1993 onwards", sheet Area_CT: the average Band D bill for the whole
         area, including county, police, fire, Greater London Authority and parish shares.
Support: MHCLG "Exceptional Financial Support for local authorities" pages for 2025-26 and 2026-27: councils the government
         has agreed, in principle, may borrow or sell assets to fund day-to-day spending. A sign of financial strain.
Usage: python3 council.py <work dir> <index.html> [--write]
"""
import json, re, sys, html, collections
sys.path.insert(0, __file__.rsplit("/", 1)[0]); import ods
work, index = sys.argv[1], sys.argv[2]
rows = ods.read(f"{work}/council/bandd.ods", 60)["Area_CT"]; hi = next(i for i, r in enumerate(rows) if r[0] == "Code"); head = rows[hi]
col = {h: i for i, h in enumerate(head)}; NOW, PREV, FIVE = "2026 to 2027", "2025 to 2026", "2021 to 2022"
norm = lambda n: re.sub(r"[^a-z]", "", re.sub(r"\bUA\b|\(.*?\)|\[.*?\]|, City of|, County of", "", n).lower().replace("&", "and").replace("saint", "st"))
num = lambda v: float(v) if re.fullmatch(r"[\d.]+", v or "") else None
ct = {}
for r in rows[hi + 1:]:
    r = r + [""] * (len(head) - len(r)); n, p, f = num(r[col[NOW]]), num(r[col[PREV]]), num(r[col[FIVE]])
    if n: ct[norm(r[col["Authority"]])] = [round(n), round((n / p - 1) * 100, 1) if p else None, round((n / f - 1) * 100, 1) if f else None]
eng = ct["england"]
def cells_of(table):
    for tr in re.findall(r"<tr>(.*?)</tr>", table, re.S):
        c = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(c) >= 2: yield norm(c[0]), c[1]
def efs(year):
    """General-fund support from the first table on the year's page (the revised amount where the page gives one), and
    council-housing-account support from the table under "Housing Revenue Account". Returns ({council: amount}, {council: amount})."""
    body = json.load(open(f"{work}/council/efs_{year}.json"))["details"]["body"]; tables = re.findall(r"<table.*?</table>", body, re.S)
    hra_at = body.find("Housing Revenue Account"); gen, hra = {}, {}
    for t in tables[:2]:
        into = hra if hra_at >= 0 and body.find(t) > hra_at else gen
        for name, txt in cells_of(t):
            m = re.match(r"(£[\d.,]+m)(?! for 20)", txt); rev = re.search(r"subsequently revised to (£[\d.,]+m)", txt)       # an entry that opens "£x for 2024-25" is an earlier year only
            if m: into[name] = rev.group(1) if rev else m.group(1)
    return gen, hra
E, H = {}, {}
for y in ("2025-26", "2026-27"): E[y], H[y] = efs(y)
# the 2026-27 page also restates or revises 2025-26 amounts; those are the latest word
body = json.load(open(f"{work}/council/efs_2026-27.json"))["details"]["body"]
for name, txt in cells_of(re.findall(r"<table.*?</table>", body, re.S)[0]):
    m = re.search(r"(£[\d.,]+m) \(support agreed in-principle for 2025-26\)", txt) or re.search(r"for 2025-26, this has been revised to (£[\d.,]+m)", txt)
    if m:
        if E["2025-26"].get(name) != m.group(1): print("2025-26 amount taken from the 2026-27 page:", name, E["2025-26"].get(name), "->", m.group(1))
        E["2025-26"][name] = m.group(1)
s = open(index, encoding="utf-8").read(); i = s.index("window.LHM_AREAS="); A, _ = json.JSONDecoder().raw_decode(s[s.index("{", i):])
adm = json.load(open(f"{work}/council/pc_adm.json")); county = {}; share = collections.defaultdict(collections.Counter)
for pc, (la, co, _) in adm.items():
    if la: county[la] = co; share[pc.split(" ")[0]][la] += 1
want = {b["name"] for b in A["boroughs"]} | set(county)
out, missing = {}, []
for la in sorted(want):
    c = ct.get(norm(la))
    if not c: missing.append(la); continue
    sup = [[y, E[y][norm(la)]] for y in E if norm(la) in E[y]]; hs = [[y, H[y][norm(la)]] for y in H if norm(la) in H[y]]; co = county.get(la); csup = [[y, E[y][norm(co)]] for y in E if co and norm(co) in E[y]]
    out[la] = {"t": c, **({"s": sup} if sup else {}), **({"h": hs} if hs else {}), **({"c": co} if co else {}), **({"cs": csup} if csup else {})}
# which council most homes in each district pay to, and the share
main = {d: [c.most_common(1)[0][0], round(c.most_common(1)[0][1] / sum(c.values()) * 100)] for d, c in share.items()}
print("councils", len(out), "| no Band D figure:", missing[:12], "| England", eng)
print("with support:", {k: [v.get("s"), v.get("h"), v.get("cs")] for k, v in out.items() if v.get("s") or v.get("cs") or v.get("h")})
print({k: out.get(k) for k in ("Southwark", "Croydon", "East Hampshire", "Woking")}, main.get("GU32"), main.get("SE15"))
unm = sorted({n for y in E for n in E[y] if n not in ct}); print("support names not in the Band D table:", unm)
if "--write" in sys.argv:
    tag = "<script>window.LHM_COUNCIL="; blob = tag + json.dumps({"meta": {"england": eng, "year": "2026-27"}, "la": out, "main": main}, separators=(",", ":"), ensure_ascii=False) + ";</script>\n"
    if tag in s: a = s.index(tag); s = s[:a] + blob + s[s.index("</script>\n", a) + 10:]
    else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + blob + s[a:]
    open(index, "w", encoding="utf-8").write(s); print("written", len(blob))
