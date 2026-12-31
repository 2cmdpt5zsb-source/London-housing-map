"""Aircraft noise for every area on the map, on the same measure as tools/rail_noise.py and the belt's road figure.
Source: Defra, strategic noise mapping Round 4, 'Airport Noise - All Metrics - England Round 4', Defra Data Services Platform,
        https://environment.data.gov.uk/dataset/dac9cba4-abe7-43bd-b8e9-8a83da52edd8 ;
        WMS https://environment.data.gov.uk/spatialdata/airport-noise-all-metrics-england-round-4/wms ,
        layers Airport_Noise_ALL_Lden and Airport_Noise_ALL_Lnight (all airports in one grid). Open Government Licence v3.
        Lineage in the record: 'Provided to Defra by the competent authorities under the Regulations. Modelled by various
        providers' - i.e. the airports' own Round 4 noise maps, gathered by Defra. Analysis undertaken 2022.
Airports in the dataset (one layer each): Birmingham, Bournemouth, Bristol, East Midlands, Gatwick, Heathrow, Leeds Bradford,
        Liverpool, London City, Luton, Manchester, Newcastle, Southampton, Southend, Stansted. Those that reach this map's
        areas are worked out at build time. NOT in it: Biggin Hill, Farnborough, RAF Northolt, heliports, any military field.
Metric: Lden, dB, annual average, 10 m grid, receptor height 4 m. Each airport's grid stops at the lowest level its operator
        supplied ('actual thresholds vary'); below that there is no cell at all.
Threshold and method: as rail_noise.py. Each home postcode takes the 5 dB class of the 10 m cell at its position, read from the
        publisher's WMS map in its default style. [medium, high] = % of an area's home postcodes at aircraft Lden over 55 to
        65 dB / over 65 dB. (This dataset's classes are '55.001 - 60' etc., so a cell at exactly 55.0 falls a class lower than
        it would for road and rail; immaterial.) Night: [% at Lnight over 50 to 60 dB, % over 60 dB].
'Not mapped' is handled differently from rail, and has to be: a postcode outside every airport's grid is below the lowest level
        that airport operators mapped, so it counts as below 55 dB, not as missing. The build checks that every airport grid
        reaching the map's postcodes goes down to a class below 55 dB (Lden) / below 50 dB (Lnight) and stops if one does not.
        `in_grid` gives the % of each area's home postcodes inside any airport grid; where it is 0 the honest wording is
        'outside the mapped airport noise contours', not 'no aircraft noise'. null = fewer than 30 home postcodes.
Caveats: modelled annual average; the airport record states no modelled year (Round 4 road and rail are 2021, and the record
        says only 'analysis undertaken in 2022'), so how far it reflects today's flying is not known; not a measurement at any home; flight paths, runway alternation and single loud events are averaged away;
        aircraft can be clearly audible well below 55 dB Lden.
Usage:  python3 -I aircraft_noise.py fetch <pc_geo.json> <tile dir>
        python3 -I aircraft_noise.py build <pc_geo.json> <pc_adm.json> <tile dir> <index.html> <out aircraft_noise.json>
"""
import json, sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
import belt_noise as B, rail_noise as R
import numpy as np
WMS = "https://environment.data.gov.uk/spatialdata/airport-noise-all-metrics-england-round-4/wms"
LAYERS = {"air": "Airport_Noise_ALL_Lden", "airnight": "Airport_Noise_ALL_Lnight"}
# EPSG:27700 bounding box of each airport's layers, from WMS GetCapabilities read 31 December 2026 (used only to name the airport)
BOXES = {"Birmingham": (412745, 276205, 422535, 290875), "Bournemouth": (401195, 93815, 421155, 103805), "Bristol": (335035, 161905, 369025, 168435),
         "East Midlands": (430335, 320025, 465415, 330345), "Gatwick": (515655, 137365, 538255, 143425), "Heathrow": (489025, 169765, 530125, 180225),
         "Leeds Bradford": (418405, 437295, 425955, 444795), "Liverpool": (333485, 379575, 353485, 384755), "London City": (535675, 177795, 549805, 183175),
         "Luton": (502605, 212605, 524605, 224605), "Manchester": (372595, 378585, 392095, 392395), "Newcastle": (414445, 568665, 425775, 574285),
         "Southampton": (443865, 113905, 446605, 120705), "Southend": (578985, 181375, 594465, 196865), "Stansted": (545295, 213295, 563655, 234275)}
def build(geo_path, adm_path, dl, index, outp):
    # every tile is required: the grids reach a little beyond the boxes above, so the boxes are used only to name the airport
    pcs, E, N, cls = R.classify(geo_path, dl, "air"); night = R.classify(geo_path, dl, "airnight", colours=R.NIGHT_COLOURS)[3]
    names = list(BOXES); bx = np.array([BOXES[k] for k in names], float)
    dx = np.maximum(np.maximum(bx[:, 0][None] - E[:, None], E[:, None] - bx[:, 2][None]), 0); dy = np.maximum(np.maximum(bx[:, 1][None] - N[:, None], N[:, None] - bx[:, 3][None]), 0)
    dist = np.hypot(dx, dy); near = dist.argmin(1); ing = (cls >= 0) | (night >= 0)
    print("postcodes in a grid but outside the airport's capabilities box:", int((ing & (dist.min(1) > 0)).sum()), "furthest, m:", round(float(dist.min(1)[ing].max())))
    reach = {}
    for k, name in enumerate(names):
        m = near == k; lo, lon = cls[m][cls[m] >= 0], night[m][night[m] >= 0]
        if not len(lo) and not len(lon): continue
        reach[name] = {"postcodes_in_lden_grid": int(len(lo)), "lowest_lden_class": B.LABELS[lo.min()] if len(lo) else None, "over_55_lden": int((lo >= 4).sum()),
                       "postcodes_in_lnight_grid": int(len(lon)), "lowest_lnight_class": R.NIGHT_LABELS[lon.min()] if len(lon) else None, "over_50_lnight": int((lon >= 4).sum())}
        print(name, reach[name])
        if len(lo) and lo.min() > 3: sys.exit(f"STOP: {name} Lden grid does not go below 55 dB at any postcode, so 'outside the grid' cannot be read as below 55")
        if len(lon) and lon.min() > 3: sys.exit(f"STOP: {name} Lnight grid does not go below 50 dB at any postcode")
    g = R.groups(pcs, adm_path, index); areas, nareas, ingrid, classes, n = {}, {}, {}, {}, {}
    c0, n0 = np.where(cls < 0, 0, cls), np.where(night < 0, 0, night)   # outside every grid = lowest class (below the mapped levels)
    for key, idx in g.items():
        areas[key], classes[key], n[key], _ = R.shares(c0, idx); nareas[key] = R.shares(n0, idx, R.NIGHT_BANDS, 11)[0]
        ingrid[key] = round(float((cls[np.array(idx, dtype=int)] >= 0).mean() * 100), 1) if areas[key] is not None else None
    labels = ["outside every airport grid, or 40 dB or less"] + B.LABELS[1:]
    json.dump({"source": "Defra, strategic noise mapping Round 4, 'Airport Noise - All Metrics - England Round 4' (Defra Data Services Platform), layers Airport_Noise_ALL_Lden and Airport_Noise_ALL_Lnight; airport noise maps supplied to Defra by the airports' competent authorities",
               "url": "https://environment.data.gov.uk/dataset/dac9cba4-abe7-43bd-b8e9-8a83da52edd8", "wms": WMS,
               "licence": "Open Government Licence v3; (c) Department for Environment, Food & Rural Affairs copyright and/or database right 2024. All rights reserved.",
               "year": "Round 4: analysis undertaken 2022",
               "metric": "[medium, high] = % of the area's home postcodes whose position is in a 10 m cell of aircraft Lden over 55 to 65 dB / over 65 dB; a postcode outside every airport's grid counts as below 55 dB",
               "night_metric": "[medium, high] = % of home postcodes at aircraft Lnight (23:00-07:00) over 50 to 60 dB / over 60 dB",
               "null": f"fewer than {R.MIN_PC} home postcodes", "airports": reach, "airports_in_dataset": sorted(BOXES),
               "areas": areas, "night": nareas, "in_grid": ingrid, "classes_labels": labels, "classes": classes, "n": n}, open(outp, "w"), separators=(",", ":"))
    print("postcodes inside an airport Lden grid:", int((cls >= 0).sum()), "of", len(cls), "| areas with any postcode in a grid:", sum(bool(v) for v in ingrid.values()),
          "| areas with none:", sum(v == 0 for v in ingrid.values()), "| null:", sum(v is None for v in areas.values()))
    some = {k: v for k, v in areas.items() if v and v[0] + v[1] > 0}; print("areas with any postcode over 55 dB Lden:", len(some))
    R.describe("aircraft Lden, all areas", areas, 15); R.describe("aircraft Lden, areas with some over 55 dB", some, 0); R.describe("aircraft Lnight, all areas", nareas, 15)
if __name__ == "__main__":
    if sys.argv[1] == "fetch":
        for kind, layer in LAYERS.items(): R.fetch_layer(sys.argv[2], sys.argv[3], kind, WMS, layer)
    else: build(*sys.argv[2:7])
