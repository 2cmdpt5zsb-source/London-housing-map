"""Bus stops for the commuter belt, in the form the map already holds for London (am.bus, ct.bus).

Source:  Department for Transport, NaPTAN (National Public Transport Access Nodes), whole-country CSV from
         https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=csv  (Open Government Licence v3.0).
Position: NaPTAN's latitude/longitude; where an area publishes only a grid reference (Cambridgeshire does), the
         easting/northing is converted with Ordnance Survey's formulas and the conversion's error is measured and printed.
Stops:   StopType "BCT" (on-street bus or coach stop) with Status "active". This is the rule that reproduces London's
         list in the map: every stop in the map is such a row of NaPTAN area 490 (London), at the same position.
         Bus-station bays (BCS), entrances, tram, rail and taxi entries are left out, as they are for London.
         The belt uses BCT stops of every NaPTAN area, London's included, so a stop just over a boundary counts.
am.bus:  London's figures turn out to be the median distance to the nearest stop taken over points spread evenly across
         the district's area (not over its home postcodes: that sum comes out about 40 m lower for London). This script
         lays a square lattice (STEP metres) over each district outline from the map, takes the straight-line distance
         from each lattice point to the nearest stop, and stores the median rounded to 10 m. A town is all its districts.
am_homes.bus: the same median taken over the district's home postcodes instead (the method belt_places.py used for
         stations, supermarkets and schools). In large rural districts the two differ a lot; both are written.
ct.bus:  stops inside the district outline (a town is the sum of its districts).
Check:   the same sums are run for London districts and compared with the figures already in the map; printed and
         stored under meta.london_check. Nothing is written to index.html.

Usage: python3 -I tools/belt_bus.py <index.html> <naptan csv> <pc_geo.json> <out.json>
This file also holds the helpers belt_nursery.py and belt_parks.py import.
"""
import csv, json, math, sys, collections, statistics

STEP = 100            # metres between lattice points
KX = 111.32 * math.cos(math.radians(51.5)); KY = 110.57          # km per degree, the constants belt_places.py uses
def dist(a, b, c, d): return math.hypot((b - d) * KX, (a - c) * KY) * 1000
r10 = lambda v: round(v / 10) * 10
def quant(v, p): v = sorted(v); return v[min(len(v) - 1, int(p * len(v)))]

def osgb_to_wgs84(E, N):
    """British National Grid easting/northing to WGS84 latitude/longitude (Ordnance Survey's published formulas: inverse
    Transverse Mercator on the Airy 1830 ellipsoid, then the standard seven-parameter shift; good to about 5 m).
    Used only for NaPTAN rows that carry no latitude/longitude; the script measures its error on the rows that carry both."""
    a, b, F0, lat0, lon0, N0, E0 = 6377563.396, 6356256.909, 0.9996012717, math.radians(49), math.radians(-2), -100000, 400000
    e2 = 1 - b * b / (a * a); n = (a - b) / (a + b); lat = lat0; M = 0
    while True:
        lat = (N - N0 - M) / (a * F0) + lat
        M = b * F0 * ((1 + n + 1.25 * n**2 + 1.25 * n**3) * (lat - lat0) - (3 * n + 3 * n**2 + 21 / 8 * n**3) * math.sin(lat - lat0) * math.cos(lat + lat0)
                      + (15 / 8 * n**2 + 15 / 8 * n**3) * math.sin(2 * (lat - lat0)) * math.cos(2 * (lat + lat0)) - 35 / 24 * n**3 * math.sin(3 * (lat - lat0)) * math.cos(3 * (lat + lat0)))
        if abs(N - N0 - M) < 1e-5: break
    sl, cl, tl = math.sin(lat), math.cos(lat), math.tan(lat)
    nu = a * F0 / math.sqrt(1 - e2 * sl * sl); rho = a * F0 * (1 - e2) / (1 - e2 * sl * sl) ** 1.5; eta2 = nu / rho - 1; dE = E - E0
    VII = tl / (2 * rho * nu); VIII = tl / (24 * rho * nu**3) * (5 + 3 * tl**2 + eta2 - 9 * tl**2 * eta2); IX = tl / (720 * rho * nu**5) * (61 + 90 * tl**2 + 45 * tl**4)
    X = 1 / (cl * nu); XI = 1 / (cl * 6 * nu**3) * (nu / rho + 2 * tl**2); XII = 1 / (cl * 120 * nu**5) * (5 + 28 * tl**2 + 24 * tl**4); XIIA = 1 / (cl * 5040 * nu**7) * (61 + 662 * tl**2 + 1320 * tl**4 + 720 * tl**6)
    lat = lat - VII * dE**2 + VIII * dE**4 - IX * dE**6; lon = lon0 + X * dE - XI * dE**3 + XII * dE**5 - XIIA * dE**7
    nu = a / math.sqrt(1 - e2 * math.sin(lat) ** 2)                                      # to cartesian on Airy 1830
    x, y, z = nu * math.cos(lat) * math.cos(lon), nu * math.cos(lat) * math.sin(lon), nu * (1 - e2) * math.sin(lat)
    tx, ty, tz, s = 446.448, -125.157, 542.060, -20.4894e-6; rx, ry, rz = (math.radians(v / 3600) for v in (0.1502, 0.2470, 0.8421))
    x, y, z = tx + (1 + s) * x - rz * y + ry * z, ty + rz * x + (1 + s) * y - rx * z, tz - ry * x + rx * y + (1 + s) * z
    a, b = 6378137.0, 6356752.3141; e2 = 1 - b * b / (a * a); p = math.hypot(x, y); lat = math.atan2(z, p * (1 - e2))      # back to latitude/longitude on WGS84
    for _ in range(10): nu = a / math.sqrt(1 - e2 * math.sin(lat) ** 2); lat = math.atan2(z + e2 * nu * math.sin(lat), p)
    return math.degrees(lat), math.degrees(math.atan2(y, x))

def load(index):
    s = open(index, encoding="utf-8").read()
    def blob(tag):
        i = s.index(tag); return json.JSONDecoder().raw_decode(s[s.index("{", i):])[0]
    return blob("window.LHM_AREAS="), blob("window.LHM_POINTS="), blob("window.LHM_BELT=")

def homes_by_district(pc_geo):
    homes = collections.defaultdict(list)
    for pc, v in json.load(open(pc_geo)).items():
        if v: homes[pc.split(" ")[0]].append((v[1], v[2]))
    return homes

def polys(g):                       # a district outline is one polygon [rings] or several [[rings], ...]; points are [lon, lat]
    return [g] if isinstance(g[0][0][0], (int, float)) else g
def rings(g): return [r for p in polys(g) for r in p]
def bbox(g):
    xs = [p[0] for r in rings(g) for p in r]; ys = [p[1] for r in rings(g) for p in r]
    return min(xs), max(xs), min(ys), max(ys)
def inside(lo, la, g):              # even-odd over all rings, so holes are left out
    c = False
    for ring in rings(g):
        j = len(ring) - 1
        for i in range(len(ring)):
            xi, yi = ring[i]; xj, yj = ring[j]
            if (yi > la) != (yj > la) and lo < (xj - xi) * (la - yi) / (yj - yi) + xi: c = not c
            j = i
    return c
def lattice(g, centre, step=STEP):
    """Lattice points inside an outline, row by row (each row: where it crosses the outline, then fill between pairs)."""
    x0, x1, y0, y1 = bbox(g); dy = step / 1000 / KY; dx = step / 1000 / KX; out = []; la = y0 + dy / 2; R = rings(g)
    while la < y1:
        xs = []
        for ring in R:
            j = len(ring) - 1
            for i in range(len(ring)):
                xi, yi = ring[i]; xj, yj = ring[j]
                if (yi > la) != (yj > la): xs.append((xj - xi) * (la - yi) / (yj - yi) + xi)
                j = i
        xs.sort()
        for a, b in zip(xs[::2], xs[1::2]):
            k = math.ceil((a - (x0 + dx / 2)) / dx)
            lo = x0 + dx / 2 + k * dx
            while lo < b: out.append((la, lo)); lo += dx
        la += dy
    return out or [tuple(centre)]

class Areas:
    """Assign points to district outlines."""
    def __init__(self, districts): self.d = [(x["id"], x["geom"], bbox(x["geom"])) for x in districts]
    def of(self, la, lo):
        for i, g, b in self.d:
            if b[0] <= lo <= b[1] and b[2] <= la <= b[3] and inside(lo, la, g): return i
    def group(self, pts):
        out = collections.defaultdict(list)
        for p in pts:
            i = self.of(p[0], p[1])
            if i: out[i].append(p)
        return out

class Grid:
    def __init__(self, pts, cell=0.03):
        self.c = cell; self.g = collections.defaultdict(list); self.n = 0
        for p in pts: self.g[(int(p[0] // cell), int(p[1] // cell))].append(p); self.n += 1
    def nearest(self, la, lo):
        if not self.n: return None
        i, j = int(la // self.c), int(lo // self.c); best = None
        for ring in range(0, 400):
            for a in range(i - ring, i + ring + 1):
                for b in (range(j - ring, j + ring + 1) if abs(a - i) == ring else (j - ring, j + ring)):
                    for p in self.g.get((a, b), ()):
                        d = dist(la, lo, p[0], p[1])
                        if best is None or d < best: best = d
                    if ring == 0: break
            if best is not None and best <= ring * self.c * 69000 * 0.999: break     # nothing in a wider ring can be closer
        return best
def median_to(grid, pts):
    v = [grid.nearest(la, lo) for la, lo in pts]; v = [x for x in v if x is not None]
    return r10(statistics.median(v)) if v else None

def check(name, pairs):
    """pairs: (recomputed, figure in the map) for London districts. Returns and prints the agreement."""
    d = [abs(a - b) for a, b in pairs if a is not None and b is not None]
    out = {"districts": len(d), "median_abs_diff": statistics.median(d), "p90_abs_diff": quant(d, .9), "max_abs_diff": max(d), "exact": sum(1 for x in d if x == 0),
           "mean_signed_diff": round(statistics.fmean(a - b for a, b in pairs if a is not None and b is not None), 1)}
    print("London check |", name, "|", out); return out

def towns_of(B):
    t = collections.defaultdict(list)
    for d in B["districts"]: t[d["b"]].append(d["id"])
    assert set(t) == {x["name"] for x in B["towns"]}, "towns and districts disagree"
    return t

def build(B, homes, grids, counts, lat):
    """grids: {key: Grid}; counts: {key: {district: n}}; lat: {district: lattice points}. Returns the areas block."""
    areas = {}; T = towns_of(B)
    for d in B["districts"]:
        i = d["id"]
        areas["d:" + i] = {"am": {k: median_to(g, lat[i]) for k, g in grids.items()}, "am_homes": {k: median_to(g, homes[i]) if homes.get(i) else None for k, g in grids.items()},
                           "ct": {k: c.get(i, 0) for k, c in counts.items()}}
    for t, ds in T.items():
        pts = [p for i in ds for p in lat[i]]; hs = [p for i in ds for p in homes.get(i, ())]
        areas["b:" + t] = {"am": {k: median_to(g, pts) for k, g in grids.items()}, "am_homes": {k: median_to(g, hs) if hs else None for k, g in grids.items()},
                           "ct": {k: sum(c.get(i, 0) for i in ds) for k, c in counts.items()}}
    return areas

if __name__ == "__main__":
    index, naptan, pc_geo, out_f = sys.argv[1:5]
    A, P, B = load(index); homes = homes_by_district(pc_geo)
    page = [(P["bus"][i], P["bus"][i + 1]) for i in range(0, len(P["bus"]), 2)]
    stops, types, conv, err = [], collections.Counter(), collections.Counter(), []
    for n, r in enumerate(csv.DictReader(open(naptan, encoding="utf-8-sig"))):
        if r["StopType"] == "BCT" and r["Status"] == "active":
            if r["Latitude"] and r["Longitude"]:
                la, lo = round(float(r["Latitude"]), 5), round(float(r["Longitude"]), 5)
                if n % 25 == 0 and r["Easting"] and 50.5 < la < 52.6 and -1.7 < lo < 1.2: err.append(dist(la, lo, *osgb_to_wgs84(float(r["Easting"]), float(r["Northing"]))))
            elif r["Easting"] and r["Northing"]:        # some areas (Cambridgeshire among them) publish grid references only
                la, lo = (round(v, 5) for v in osgb_to_wgs84(float(r["Easting"]), float(r["Northing"])))
                if 50.5 < la < 52.6 and -1.7 < lo < 1.2: conv[r["ATCOCode"][:3]] += 1
            else: continue
            if 50.5 < la < 52.6 and -1.7 < lo < 1.2: stops.append((la, lo, r["ATCOCode"][:3])); types[r["BusStopType"]] += 1
    grid_ref = {"stops_placed_from_grid_reference_by_naptan_area": dict(conv), "conversion_checked_on_stops_with_both": len(err), "median_error_m": round(statistics.median(err), 1), "max_error_m": round(max(err), 1)}
    print("grid-reference conversion:", grid_ref)
    lon = [(a, b) for a, b, c in stops if c == "490"]
    same = {"stops_in_map": len(page), "naptan_490_BCT_active": len(lon), "positions_in_map_found_in_naptan": len(set(page) & set(lon)), "distinct_positions_in_map": len(set(page))}
    print("London list:", same, "| stops kept in the south-east box:", len(stops), dict(types))
    G = Grid([(a, b) for a, b, c in stops], 0.01)
    # ---- London check: the same sums against the map's figures
    LA = Areas(A["districts"]); lon_ct = {k: len(v) for k, v in LA.group(lon).items()}; all_ct = {k: len(v) for k, v in LA.group([s for s in stops if 51.2 < s[0] < 51.75 and -0.6 < s[1] < 0.4]).items()}
    lat = {d["id"]: lattice(d["geom"], d["c"]) for d in A["districts"]}; GL = Grid(lon, 0.01)
    chk = {"stop_list": same, "grid_reference_conversion": grid_ref,
           "am_bus_lattice_london_stops": check("am.bus, lattice, London (490) stops only", [(median_to(GL, lat[d["id"]]), d["am"].get("bus")) for d in A["districts"]]),
           "am_bus_lattice_all_stops": check("am.bus, lattice, stops of every area", [(median_to(G, lat[d["id"]]), d["am"].get("bus")) for d in A["districts"]]),
           "am_bus_home_postcodes": check("am.bus, home postcodes (am_homes)", [(median_to(GL, homes[d["id"]]) if homes.get(d["id"]) else None, d["am"].get("bus")) for d in A["districts"]]),
           "ct_bus_london_stops": check("ct.bus, London (490) stops only", [(lon_ct.get(d["id"], 0), d["ct"].get("bus")) for d in A["districts"]]),
           "ct_bus_all_stops": check("ct.bus, stops of every area", [(all_ct.get(d["id"], 0), d["ct"].get("bus")) for d in A["districts"]])}
    # ---- commuter belt
    BA = Areas(B["districts"]); x0 = min(bbox(d["geom"])[0] for d in B["districts"]); x1 = max(bbox(d["geom"])[1] for d in B["districts"])
    ct = {k: len(v) for k, v in BA.group([s for s in stops if x0 <= s[1] <= x1]).items()}
    blat = {d["id"]: lattice(d["geom"], d["c"]) for d in B["districts"]}
    print("belt lattice points:", sum(map(len, blat.values())))
    areas = build(B, homes, {"bus": G}, {"bus": ct}, blat)
    nd = sum(1 for k, v in areas.items() if k[0] == "d" and v["am"]["bus"] is not None); nt = sum(1 for k, v in areas.items() if k[0] == "b" and v["am"]["bus"] is not None)
    meta = {"source": "Department for Transport, NaPTAN, https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=csv", "licence": "Open Government Licence v3.0",
            "period": "NaPTAN as published on the download date", "downloaded": "2026-12-29", "filter": "StopType BCT, Status active",
            "method": f"am.bus: median over a {STEP} m lattice across the district outline of the straight-line distance to the nearest stop, rounded to 10 m (London's construction). "
                      "am_homes.bus: the same over home postcodes. ct.bus: stops inside the outline. Towns: all districts of the town.",
            "fields": "areas[key] = {am:{bus}, am_homes:{bus}, ct:{bus}}", "coverage": {"districts": nd, "of": len(B["districts"]), "towns": nt, "of_towns": len(B["towns"])}, "london_check": chk}
    json.dump({"meta": meta, "areas": areas}, open(out_f, "w"), separators=(",", ":"))
    print("coverage", meta["coverage"], {k: areas[k] for k in ("d:GU32", "b:Petersfield", "d:RG1", "d:AL1")})
