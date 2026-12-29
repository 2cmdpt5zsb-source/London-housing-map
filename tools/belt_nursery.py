"""Nurseries for the commuter belt, in the form the map already holds for London (am.nur, am.nurG, am.nurO, ct.nur).

Sources (both Ofsted, Open Government Licence v3.0):
  1. "Childcare providers and inspections as at 31 August 2026", provider-level data (ODS), sheet D1_Childcare_providers,
     from https://www.gov.uk/government/statistics/childcare-providers-and-inspections-as-at-31-august-2026
     Registered providers as at 31 August 2026 with inspections published by 30 September 2026.
  2. "State-funded schools - latest inspections as at 30 Sep 2026" (CSV), for local-authority nursery schools, from
     https://www.gov.uk/government/statistical-data-sets/monthly-management-information-ofsteds-school-inspections-outcomes
Which providers: provider type "Childcare on non-domestic premises", status "Active", on the Early Years Register,
     subtype "Full day care" or "Sessional day care" (out-of-school clubs and childminders are left out), plus schools
     whose Ofsted phase is "Nursery". This is the rule that reproduces the map's London list: the check prints how many
     of the map's nurseries the rule returns and how many it returns that the map does not have.
Rating (the map's 0 to 4 scale): the later of a report-card inspection (renewed framework, from November 2025) and the
     last full inspection under the old framework decides.
       report card: 1 if any area is "Urgent improvement" or safeguarding is "Not met"; else 2 if any area "Needs
                    attention"; else 4 if curriculum and achievement are both "Strong standard" or "Exceptional"; else 3
       old framework overall effectiveness 1/2/3/4 -> 4/3/2/1
       neither -> 0, "Not yet inspected"
     Nursery schools are rated by school_rating.py. "Good or better" is 3 or 4; "outstanding" is 4.
Position: the centre of the provider's postcode from https://api.postcodes.io (contains OS, Royal Mail and ONS data).
am.*: median over a lattice across the district outline of the straight-line distance to the nearest nursery (any /
     rated 3+ / rated 4), rounded to 10 m: London's construction (see belt_bus.py). am_homes.*: the same over home
     postcodes. ct.nur: nurseries inside the outline. Towns: all districts of the town.
Check: London districts are recomputed and compared with the figures in the map; stored under meta.london_check.

Usage: python3 -I tools/belt_nursery.py <index.html> <provider ods> <schools csv> <pc_geo.json> <cache dir> <out.json>
The cache dir gets d1.csv (the ODS sheet as CSV) and pc.json (postcode positions). Nothing is written to index.html.
"""
import csv, datetime, json, os, subprocess, sys, zipfile, collections, xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import school_rating
from belt_bus import load, homes_by_district, lattice, Areas, Grid, median_to, check, build, bbox

REGIONS = ("London", "South East", "East of England", "East Midlands")      # every region a commuter-belt home could have its nearest nursery in
TOP = ("Strong standard", "Exceptional"); SCALE = TOP + ("Expected standard", "Needs attention", "Urgent improvement")
R = "EYR REIF: Most recent: "
AREAS = [R + "Inclusion", R + "Curriculum and teaching", R + "Achievement", R + "Behaviour, attitudes and establishing routines", R + "Children's welfare and wellbeing", R + "Leadership and governance"]

def ods_sheet(path, sheet, out_csv):
    """Stream one sheet of an OpenDocument spreadsheet to CSV (cell text as displayed)."""
    T = "{urn:oasis:names:tc:opendocument:xmlns:table:1.0}"; X = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
    on = False; n = 0
    with open(out_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for ev, el in ET.iterparse(zipfile.ZipFile(path).open("content.xml"), events=("start", "end")):
            if ev == "start" and el.tag == T + "table": on = el.get(T + "name") == sheet
            elif ev == "end" and el.tag == T + "table-row":
                if on:
                    cells = []
                    for c in el:
                        if c.tag not in (T + "table-cell", T + "covered-table-cell"): continue
                        rep = int(c.get(T + "number-columns-repeated", "1")); v = " ".join("".join(p.itertext()) for p in c.iter(X + "p"))
                        if rep > 200 and not v: continue
                        cells.extend([v] * rep)
                    if any(cells): w.writerow(cells); n += 1
                el.clear()
            elif ev == "end" and el.tag == T + "table":
                el.clear()
                if on: break
    return n

def date(v):
    try: return datetime.datetime.strptime(v, "%d/%m/%Y")
    except Exception: return None

def rate(r):
    ev = []
    d = date(r[R + "Inspection date"]); ct, ach = r[R + "Curriculum and teaching"], r[R + "Achievement"]
    if d and ct in SCALE:
        g = [r[a] for a in AREAS]
        n = 1 if "Urgent improvement" in g or r[R + "Safeguarding standards met?"] == "Not met" else 2 if "Needs attention" in g else 4 if ct in TOP and ach in TOP else 3
        ev.append((d, n, f"Report card {d.year}: curriculum {ct.lower()}, achievement {ach.lower()}"))
    d = date(r["EYR OEIF/CIF: Most recent full: Inspection date"]); oe = r["EYR OEIF/CIF: Most recent full: Overall effectiveness"]
    if d and oe in ("1", "2", "3", "4"): ev.append((d, 5 - int(oe), ["Outstanding", "Good", "Requires improvement", "Inadequate"][int(oe) - 1] + f" ({d.year})"))
    if not ev: return 0, "Not yet inspected"
    _, n, t = max(ev); return n, t

def positions(pcs, cache_f):
    try: pos = json.load(open(cache_f))
    except FileNotFoundError: pos = {}
    todo = sorted(set(pcs) - set(pos))
    for i in range(0, len(todo), 100):
        out = subprocess.run(["curl", "-sS", "-m", "60", "--fail", "-H", "Content-Type: application/json", "-d", json.dumps({"postcodes": todo[i:i + 100]}),
                              "https://api.postcodes.io/postcodes?filter=postcode,latitude,longitude"], capture_output=True, text=True)
        if out.returncode: sys.exit("postcodes.io failed: " + out.stderr.strip())
        for x in json.loads(out.stdout)["result"]: pos[x["query"]] = [round(x["result"]["latitude"], 5), round(x["result"]["longitude"], 5)] if x["result"] and x["result"]["latitude"] else None
        json.dump(pos, open(cache_f, "w"))
    return pos

if __name__ == "__main__":
    index, ods, schools_f, pc_geo, cache, out_f = sys.argv[1:7]
    A, P, B = load(index); homes = homes_by_district(pc_geo)
    d1 = f"{cache}/d1.csv"
    if not os.path.exists(d1): print("sheet rows", ods_sheet(ods, "D1_Childcare_providers", d1))
    rd = csv.reader(open(d1, encoding="utf-8")); title = next(rd)[0]; asat = next(rd)[0]; next(rd); head = next(rd); rows = [dict(zip(head, x)) for x in rd]
    assert "31 August 2026" in asat, asat
    cand = [r for r in rows if r["Provider type"] == "Childcare on non-domestic premises" and r["Provider status"] == "Active" and r["Provider Early Years Register flag"] == "Y"
            and r["Provider subtype"] in ("Full day care", "Sessional day care") and r["Region"] in REGIONS and r["Postcode"] not in ("", "REDACTED")]
    sch = [r for r in csv.DictReader(open(schools_f, encoding="cp1252")) if r["Ofsted phase"] == "Nursery" and r["Region"] in REGIONS and r["Postcode"] not in ("", "NULL")]
    pos = positions([r["Postcode"].strip().upper() for r in cand + sch], f"{cache}/pc.json")
    pts = []      # [name, rating, text, lat, lon, URN, 1 if a school, region, postcode]
    for r in cand:
        g = pos.get(r["Postcode"].strip().upper())
        if g: pts.append([r["Provider name"], *rate(r), g[0], g[1], r["Provider URN"], 0, r["Region"]])
    for r in sch:
        g = pos.get(r["Postcode"].strip().upper())
        if g: pts.append([r["School name"], *school_rating.rate(r), g[0], g[1], r["URN"], 1, r["Region"]])
    print("providers kept", len(cand), "nursery schools", len(sch), "placed", len(pts), "| postcodes not found", sum(1 for r in cand + sch if not pos.get(r["Postcode"].strip().upper())))
    # ---- does the rule give the map's London list?
    key = lambda x: (x[5], x[6]); page = {key(x): x for x in P["nurseries"]}; mine = {key(x): x for x in pts}      # a school and a childcare provider can share a number
    both = [u for u in page if u in mine]; lon_mine = [x for x in pts if x[7] == "London"]
    lists = {"in_map": len(page), "of_which_returned_by_rule": len(both), "london_region_by_rule": len(lon_mine), "of_which_not_in_map": sum(1 for x in lon_mine if key(x) not in page),
             "same_rating_number": sum(1 for u in both if mine[u][1] == page[u][1]), "same_rating_text": sum(1 for u in both if mine[u][2] == page[u][2]),
             "same_position": sum(1 for u in both if mine[u][3:5] == page[u][3:5]), "same_name": sum(1 for u in both if mine[u][0].strip() == page[u][0].strip())}
    print("London list:", lists)
    def grids(p): return {"nur": Grid([(x[3], x[4]) for x in p]), "nurG": Grid([(x[3], x[4]) for x in p if x[1] >= 3]), "nurO": Grid([(x[3], x[4]) for x in p if x[1] >= 4])}
    G = grids(pts); GP = grids(P["nurseries"])
    LA = Areas(A["districts"]); lat = {d["id"]: lattice(d["geom"], d["c"]) for d in A["districts"]}
    lct = {k: len(v) for k, v in LA.group([(x[3], x[4]) for x in pts if x[7] != "East Midlands"]).items()}
    chk = {"list": lists}
    for k in ("nur", "nurG", "nurO"):
        chk["am_" + k + "_lattice"] = check(f"am.{k}, lattice, this script's nurseries", [(median_to(G[k], lat[d["id"]]), d["am"].get(k)) for d in A["districts"]])
        chk["am_" + k + "_lattice_map_points"] = check(f"am.{k}, lattice, the map's own nurseries", [(median_to(GP[k], lat[d["id"]]), d["am"].get(k)) for d in A["districts"]])
        chk["am_" + k + "_home_postcodes"] = check(f"am.{k}, home postcodes (am_homes)", [(median_to(G[k], homes[d["id"]]) if homes.get(d["id"]) else None, d["am"].get(k)) for d in A["districts"]])
    chk["ct_nur"] = check("ct.nur", [(lct.get(d["id"], 0), d["ct"].get("nur")) for d in A["districts"]])
    # ---- commuter belt
    BA = Areas(B["districts"]); x0 = min(bbox(d["geom"])[0] for d in B["districts"]); x1 = max(bbox(d["geom"])[1] for d in B["districts"])
    grp = BA.group([(x[3], x[4]) for x in pts if x0 <= x[4] <= x1]); ct = {k: len(v) for k, v in grp.items()}
    blat = {d["id"]: lattice(d["geom"], d["c"]) for d in B["districts"]}
    areas = build(B, homes, G, {"nur": ct}, blat)
    for v in areas.values(): v["ct"] = {"nur": v["ct"]["nur"]}
    cov = {k: [sum(1 for a, v in areas.items() if a[0] == t and v["am"][k] is not None) for t in "db"] for k in G}
    near = Grid([h for d in B["districts"] for h in homes.get(d["id"], ())])      # pins only within 4 km of a commuter-belt home, and not already in the map
    belt_pts = [x[:7] for x in pts if key(x) not in page and (near.nearest(x[3], x[4]) or 1e9) < 4000]
    meta = {"sources": ["Ofsted, Childcare providers and inspections as at 31 August 2026, provider-level data, https://www.gov.uk/government/statistics/childcare-providers-and-inspections-as-at-31-august-2026",
                        "Ofsted, State-funded schools - latest inspections as at 30 Sep 2026 (nursery schools), https://www.gov.uk/government/statistical-data-sets/monthly-management-information-ofsteds-school-inspections-outcomes",
                        "Postcodes.io (postcode positions; contains OS, Royal Mail and ONS data)"],
            "licence": "Open Government Licence v3.0", "period": "Providers registered as at 31 August 2026; inspections published by 30 September 2026", "downloaded": "2026-12-29", "file_title": title + " | " + asat,
            "filter": "Childcare on non-domestic premises, Active, Early Years Register, Full day care or Sessional day care; plus state nursery schools (Ofsted phase Nursery)",
            "method": "am.nur/nurG/nurO: median over a 100 m lattice across the district outline of the straight-line distance to the nearest nursery (any / rated 3 or 4 / rated 4), rounded to 10 m. "
                      "am_homes: the same over home postcodes. ct.nur: nurseries inside the outline. Towns: all districts of the town.",
            "fields": "areas[key] = {am:{nur,nurG,nurO}, am_homes:{nur,nurG,nurO}, ct:{nur}}; pts = [name, rating 0-4, rating text, lat, lon, URN, 1 if a school]",
            "coverage": {k: {"districts": v[0], "of": len(B["districts"]), "towns": v[1], "of_towns": len(B["towns"])} for k, v in cov.items()},
            "ratings_in_belt_points": dict(sorted(collections.Counter(x[1] for x in belt_pts).items())), "london_check": chk}
    json.dump({"meta": meta, "areas": areas, "pts": belt_pts}, open(out_f, "w"), separators=(",", ":"), ensure_ascii=False)
    print("coverage", meta["coverage"], "| belt points", len(belt_pts), meta["ratings_in_belt_points"], {k: areas[k] for k in ("d:GU32", "b:Petersfield", "d:RG1", "d:AL1")})
