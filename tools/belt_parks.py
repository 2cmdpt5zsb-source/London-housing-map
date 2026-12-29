"""Distance to the nearest park for the commuter belt, in the form the map already holds for London (am.park).

Source:  Office for National Statistics, "Access to gardens and public green space in Great Britain", file "Access to
         public parks and playing fields, Great Britain, April 2020" (ospublicgreenspacereferencetables.xlsx), from
         https://www.ons.gov.uk/economy/environmentalaccounts/datasets/accesstogardensandpublicgreenspaceingreatbritain
         Open Government Licence v3.0. Built by ONS from Ordnance Survey data (OS Open Greenspace and AddressBase), April 2020.
Figure:  sheet "LSOA Parks and Playing Fields", column "Average distance to nearest Park, Public Garden, or Playing
         Field (m)": for each neighbourhood (2011 LSOA), the average over its built-up-area postcodes.
London:  the map's am.park is the median of that column over the neighbourhoods whose centre point lies inside the
         district outline, rounded to 10 m; a district holding no centre point takes the neighbourhood nearest its
         centre. (Found by trial: it reproduces 214 of the 245 London districts that hold a centre point exactly.)
Belt:    the same, except that the map's London neighbourhood centre points are not available for the belt, so a
         neighbourhood is placed at the middle of its home postcodes (pc_geo.json, which carries each postcode's
         neighbourhood code). Those codes are 2021 LSOAs and the ONS file uses 2011 LSOAs: a neighbourhood whose code
         changed in 2021 has no figure and is left out (counted in the output). A town is the median over the
         neighbourhoods inside any of its districts.
am_homes.park: the median over the district's home postcodes of their own neighbourhood's figure (for information).
Check:   London districts are recomputed both ways (with the map's centre points, and with the belt's stand-in
         centres) and compared with the figures in the map; stored under meta.london_check.
pts:     [lat, lon, average distance m, average number of parks within 1 km] per belt neighbourhood, the shape the
         map uses for London.

Usage: python3 -I tools/belt_parks.py <index.html> <ospublicgreenspacereferencetables.xlsx> <pc_geo.json> <out.json>
Needs openpyxl to read the workbook. Nothing is written to index.html.
"""
import json, os, sys, collections, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from belt_bus import load, Areas, check, towns_of, dist, r10

def ons_table(xlsx):
    import openpyxl
    ws = openpyxl.load_workbook(xlsx, read_only=True)["LSOA Parks and Playing Fields"]; it = ws.iter_rows(values_only=True); h = [str(c).strip() if c else "" for c in next(it)]
    ic, iv, inn = h.index("LSOA code"), h.index("Average distance to nearest Park, Public Garden, or Playing Field (m)"), [i for i, c in enumerate(h) if c.startswith("Average number of") and "within 1,000 m" in c][0]
    out = {}
    for r in it:
        try: out[r[ic]] = (float(r[iv]), float(r[inn]))
        except (TypeError, ValueError): pass       # blank: no built-up-area postcodes
    return out

def area_fig(by, i, pts, c):
    """Median over the points inside district i; if none, the point nearest the district centre."""
    v = [p[2] for p in by.get(i, ())]
    if v: return r10(statistics.median(v)), len(v)
    if not pts: return None, 0
    return r10(min(pts, key=lambda p: dist(c[0], c[1], p[0], p[1]))[2]), 0

if __name__ == "__main__":
    index, xlsx, pc_geo, out_f = sys.argv[1:5]
    A, P, B = load(index); T = ons_table(xlsx)
    cen = collections.defaultdict(list); pc_val = collections.defaultdict(list); codes = set()
    for pc, v in json.load(open(pc_geo)).items():
        if v and v[0]:
            codes.add(v[0]); cen[v[0]].append((v[1], v[2]))
            if v[0] in T: pc_val[pc.split(" ")[0]].append(T[v[0]][0])
    pts = [(round(statistics.fmean(a for a, b in v), 4), round(statistics.fmean(b for a, b in v), 4), T[l][0], T[l][1], l) for l, v in cen.items() if l in T]
    print("neighbourhoods in the ONS sheet", len(T), "| with home postcodes in the map's districts", len(codes), "| of those with an ONS figure", len(pts))
    # ---- London check
    LA = Areas(A["districts"]); D = A["districts"]
    by_map = LA.group(P["parks"]); by_mine = LA.group(pts); have = [d for d in D if by_map.get(d["id"])]; none = [d for d in D if not by_map.get(d["id"])]
    chk = {"map_centre_points_all_districts": check("am.park, the map's own neighbourhood points", [(area_fig(by_map, d["id"], P["parks"], d["c"])[0], d["am"].get("park")) for d in D]),
           "map_centre_points_districts_holding_one": check("  of which districts holding a centre point", [(area_fig(by_map, d["id"], P["parks"], d["c"])[0], d["am"].get("park")) for d in have]),
           "map_centre_points_nearest_fallback": check("  of which districts holding none (nearest neighbourhood)", [(area_fig(by_map, d["id"], P["parks"], d["c"])[0], d["am"].get("park")) for d in none]),
           "belt_method": check("am.park, the belt's method (centres from home postcodes, 2021 codes)", [(area_fig(by_mine, d["id"], pts, d["c"])[0], d["am"].get("park")) for d in D]),
           "home_postcodes": check("am.park, median over home postcodes (am_homes)", [(r10(statistics.median(pc_val[d["id"]])) if pc_val.get(d["id"]) else None, d["am"].get("park")) for d in D])}
    # ---- commuter belt
    BA = Areas(B["districts"]); by = BA.group(pts); areas = {}; belt_codes = set(); n_in = {}
    belt_ids = {d["id"] for d in B["districts"]}
    all_codes = collections.defaultdict(set)
    for pc, v in json.load(open(pc_geo)).items():
        if v and v[0] and pc.split(" ")[0] in belt_ids: all_codes[pc.split(" ")[0]].add(v[0])
    for d in B["districts"]:
        i = d["id"]; f, n = area_fig(by, i, pts, d["c"]); n_in[i] = n
        areas["d:" + i] = {"am": {"park": f}, "am_homes": {"park": r10(statistics.median(pc_val[i])) if pc_val.get(i) else None}, "n": n}
    for t, ds in towns_of(B).items():
        v = [p[2] for i in ds for p in by.get(i, ())]; hv = [x for i in ds for x in pc_val.get(i, ())]
        areas["b:" + t] = {"am": {"park": r10(statistics.median(v)) if v else areas["d:" + ds[0]]["am"]["park"] if len(ds) == 1 else None}, "am_homes": {"park": r10(statistics.median(hv)) if hv else None}, "n": len(v)}
    bl = set().union(*all_codes.values()); lost = sorted(l for l in bl if l not in T)
    belt_pts = [list(p[:2]) + [round(p[2]), round(p[3], 1)] for i in belt_ids for p in by.get(i, ())]
    nd = sum(1 for k, v in areas.items() if k[0] == "d" and v["am"]["park"] is not None); nt = sum(1 for k, v in areas.items() if k[0] == "b" and v["am"]["park"] is not None)
    meta = {"source": "Office for National Statistics, Access to gardens and public green space in Great Britain: Access to public parks and playing fields, April 2020 (ospublicgreenspacereferencetables.xlsx), "
                      "https://www.ons.gov.uk/economy/environmentalaccounts/datasets/accesstogardensandpublicgreenspaceingreatbritain",
            "licence": "Open Government Licence v3.0 (contains OS data, Crown copyright)", "period": "April 2020", "downloaded": "2026-12-29",
            "method": "am.park: median, over the neighbourhoods (LSOAs) whose centre lies inside the district outline, of the ONS average distance from built-up-area postcodes to the nearest park, public garden or playing field, rounded to 10 m; "
                      "a district holding no centre takes the nearest neighbourhood. A neighbourhood's centre is the middle of its home postcodes. Towns: neighbourhoods inside any of the town's districts.",
            "fields": "areas[key] = {am:{park}, am_homes:{park}, n: neighbourhoods used (0 = nearest-neighbourhood fallback)}; pts = [lat, lon, average distance m, average parks within 1 km]",
            "coverage": {"districts": nd, "of": len(B["districts"]), "towns": nt, "of_towns": len(B["towns"]), "districts_on_nearest_fallback": sorted(i for i, n in n_in.items() if n == 0)},
            "belt_neighbourhoods": {"with_home_postcodes": len(bl), "without_an_ons_figure_code_changed_2021_or_blank": len(lost)}, "london_check": chk}
    json.dump({"meta": meta, "areas": areas, "pts": belt_pts}, open(out_f, "w"), separators=(",", ":"))
    print("coverage", meta["coverage"], meta["belt_neighbourhoods"], "| belt points", len(belt_pts), {k: areas[k] for k in ("d:GU32", "b:Petersfield", "d:RG1", "d:AL1")})
    few = sorted((n, i) for i, n in n_in.items())[:8]; print("fewest neighbourhoods:", few)
