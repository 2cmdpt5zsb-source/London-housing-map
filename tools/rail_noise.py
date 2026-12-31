"""Rail noise for every area on the map (London districts and boroughs, commuter-belt districts and towns), one measure for all.
Source: Defra, strategic noise mapping Round 4, 'Rail Noise - All Metrics - England Round 4', Defra Data Services Platform,
        https://environment.data.gov.uk/dataset/3fb3c2d7-292c-4e0a-bd5b-d8e4e1fe2947 ; WMS .../spatialdata/noise-data/wms ,
        layers Rail_Noise_Lden_England_Round_4_All and Rail_Noise_Lnight_England_Round_4_All ('All' = all railways including
        light rail, not only the 'major' ones). Open Government Licence v3.
Round / year: Round 4; modelled year 2021 (temporal extent 2021-01-01 to 2021-12-31); analysis undertaken 2022.
Metric: Lden (day-evening-night level, dB, annual average, 5 dB evening and 10 dB night penalty), 10 m grid, receptor height 4 m,
        lower cut-off 40 dB. Night figure: Lnight (23:00-07:00), lower cut-off 35 dB.
Threshold and method: the SAME as the road figure the commuter belt already shows (tools/belt_noise.py, whose code this reuses):
        each home postcode takes the 5 dB class of the 10 m cell at its position, read from the publisher's WMS map in its
        default style (ten colours = ten classes; nothing interpolated). An area's value is
        [medium, high] = % of its home postcodes at Lden 55 to <65 dB / at Lden 65 dB and over.
        Night value = [% at Lnight 50 to <60 dB, % at Lnight 60 dB and over] (my cut points, 5 dB below the Lden ones).
        London district = postcodes with that outward code; London borough = postcodes whose council (Postcodes.io
        admin_district, tools/postcode_admin.py) is that borough; belt district / town as in tools/commuter_towns.py.
Missing: null when an area has fewer than 30 home postcodes inside the mapped grid (same rule as belt_noise.py). Round 4 models
        all of England, so a cell under the cut-off is 'quiet for rail', not 'not mapped'; only a postcode outside the grid
        altogether (transparent pixel) is 'not mapped', and it is left out of the share.
Caveats: modelled annual average for 2021 traffic, not a measurement at any home; one point per postcode; 5 dB classes;
        London Underground running in tunnel adds nothing; stations, depots, horns and vibration are not in the model.
        NOT the same measure as the London panel's existing GLA rail-noise figure (area share of 350 m cells, other bands).
Usage:  python3 -I rail_noise.py fetch <pc_geo.json> <tile dir>            (skips tiles already there; the service throttles)
        python3 -I rail_noise.py build <pc_geo.json> <pc_adm.json> <tile dir> <index.html> <out rail_noise.json>
        <tile dir> holds rail/rail_<x>_<y>.png (Lden; the tiles belt_noise.py fetched are the same files) and
        railnight/railnight_<x>_<y>.png (Lnight; optional: without them the night figures are left out).
"""
import json, os, sys, time, collections, statistics, urllib.request
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from commuter_towns import TOWNS
import belt_noise as B
import numpy as np
WMS = "https://environment.data.gov.uk/spatialdata/noise-data/wms"
LAYERS = {"rail": (WMS, "Rail_Noise_Lden_England_Round_4_All"), "railnight": (WMS, "Rail_Noise_Lnight_England_Round_4_All")}
# Lnight default style (WMS GetStyles): eleven classes; the Lden colours keep their dB meaning and one colour is added for 35 to <40
NIGHT_COLOURS = ["ffffff", "a0babf"] + B.COLOURS[1:]
NIGHT_LABELS = ["<35", "35-40"] + B.LABELS[1:]
NIGHT_BANDS = {"medium": (4, 5), "high": (6, 7, 8, 9, 10)}   # medium = Lnight 50 to <60 dB; high = Lnight 60 dB and over
MIN_PC = B.MIN_PC
def fetch_layer(geo_path, dl, kind, url, layer, only=None):
    """only: optional list of (minE, minN, maxE, maxN) boxes; tiles touching none of them are not fetched"""
    _, E, N = B.points(geo_path); tx, ty = B.tile_of(E, N); os.makedirs(f"{dl}/{kind}", exist_ok=True); T = B.TILE
    for x, y in sorted(set(zip(tx.tolist(), ty.tolist()))):
        p = B.tile_path(dl, kind, x, y); x0, y0 = x * T + B.OFF, y * T + B.OFF
        if os.path.exists(p) or (only is not None and not any(a < x0 + T and c > x0 and b < y0 + T and d > y0 for a, b, c, d in only)): continue
        q = (f"{url}?service=WMS&version=1.3.0&request=GetMap&layers={layer}&styles=&crs=EPSG:27700"
             f"&bbox={x0},{y0},{x0 + T},{y0 + T}&width={T // B.PX}&height={T // B.PX}&format=image/png&transparent=true")
        for attempt in range(8):
            try:
                with urllib.request.urlopen(q, timeout=300) as r: ct = r.headers.get("Content-Type", ""); body = r.read()
                break
            except Exception as e: print("wait", kind, x, y, repr(e)[:80], flush=True); time.sleep(120)
        else: sys.exit(f"STOP: {kind} tile {x},{y} could not be fetched")
        if not ct.startswith("image/png"): sys.exit(f"STOP: {kind} tile {x},{y} returned {ct}: {body[:300]!r}")
        open(p + ".part", "wb").write(body); os.rename(p + ".part", p); print(kind, x, y, len(body), flush=True); time.sleep(4)
def classify(geo_path, dl, kind, missing_tile=None, colours=B.COLOURS):
    """class index (0-9) of the cell under each home postcode; -1 = transparent (outside the layer's grid).
    missing_tile: None = stop if a tile file is absent; -1 = treat an absent tile as outside the grid"""
    from PIL import Image
    pcs, E, N = B.points(geo_path); tx, ty = B.tile_of(E, N); n = B.TILE // B.PX
    lut = {tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)): k for k, c in enumerate(colours)}
    cls = np.full(len(pcs), -9, dtype=int)
    for x, y in sorted(set(zip(tx.tolist(), ty.tolist()))):
        m = (tx == x) & (ty == y); p = B.tile_path(dl, kind, x, y)
        if not os.path.exists(p):
            if missing_tile is None: sys.exit(f"STOP: no tile {p}")
            cls[m] = missing_tile; continue
        a = np.array(Image.open(p).convert("RGBA")); assert a.shape[:2] == (n, n), a.shape
        code = np.full(a.shape[:2], -9, dtype=int); code[a[..., 3] == 0] = -1
        for rgb, k in lut.items(): code[(a[..., 0] == rgb[0]) & (a[..., 1] == rgb[1]) & (a[..., 2] == rgb[2]) & (a[..., 3] > 0)] = k
        if (code == -9).any(): sys.exit(f"STOP: {kind} tile {x},{y} has {(code == -9).sum()} pixels in a colour that is not in the publisher's style")
        col = np.floor((E[m] - (x * B.TILE + B.OFF)) / B.PX).astype(int); row = n - 1 - np.floor((N[m] - (y * B.TILE + B.OFF)) / B.PX).astype(int)
        cls[m] = code[row, col]
    assert (cls != -9).all(); return pcs, E, N, cls
def groups(pcs, adm_path, index):
    """area key -> list of postcode indexes, for the four kinds of area the page has"""
    txt = open(index, encoding="utf-8").read(); A = json.JSONDecoder().raw_decode(txt, txt.index("window.LHM_AREAS=") + 17)[0]
    by = collections.defaultdict(list)
    for i, pc in enumerate(pcs): by[pc.split(" ")[0]].append(i)
    g = {"d:" + a["id"]: by.get(a["id"], []) for a in A["districts"]}; nl = len(g)
    adm = json.load(open(adm_path)); names = {b["name"] for b in A["boroughs"]}; bb = collections.defaultdict(list)
    for i, pc in enumerate(pcs):
        c = (adm.get(pc) or [None])[0]
        if c in names: bb[c].append(i)
    for b in sorted(names): g["b:" + b] = bb.get(b, [])
    for t, ds in TOWNS.items():
        for d in ds.split():
            assert "d:" + d not in g, d
            g["d:" + d] = by.get(d, [])
        assert "b:" + t not in g, t
        g["b:" + t] = [i for d in ds.split() for i in by.get(d, [])]
    print("areas:", nl, "London districts,", len(names), "boroughs,", sum(len(ds.split()) for ds in TOWNS.values()), "belt districts,", len(TOWNS), "towns =", len(g))
    return g
def shares(cls, idx, bands=B.BANDS, ncls=10):
    """([medium, high], ten class shares, n used, n outside the grid) or (None, None, n, unmapped) under MIN_PC"""
    c = cls[np.array(idx, dtype=int)] if len(idx) else np.array([], dtype=int); ok = c[c >= 0]; un = int((c < 0).sum())
    if len(ok) < MIN_PC: return None, None, int(len(ok)), un
    h = np.bincount(ok, minlength=ncls) / len(ok) * 100
    return [round(float(sum(h[k] for k in bands[b])), 1) for b in ("medium", "high")], [round(float(v), 1) for v in h], int(len(ok)), un
def describe(name, vals, k=10):
    v = sorted((x[1], x[0], key) for key, x in vals.items() if x); hi = [a for a, _, _ in v]; q = statistics.quantiles(hi, n=4, method="inclusive")
    print(f"{name}: {len(v)} areas with a value, {sum(x is None for x in vals.values())} null | high: min {hi[0]} q1 {q[0]:.1f} median {q[1]:.1f} q3 {q[2]:.1f} max {hi[-1]}"
          f" | medium: median {statistics.median(a for _, a, _ in v)} max {max(a for _, a, _ in v)}")
    print("   highest by medium+high:", [(key, m, h) for h, m, key in sorted(v, key=lambda t: -(t[0] + t[1]))[:k]])
def build(geo_path, adm_path, dl, index, outp):
    pcs, E, N, cls = classify(geo_path, dl, "rail"); g = groups(pcs, adm_path, index)
    night = classify(geo_path, dl, "railnight", colours=NIGHT_COLOURS)[3] if os.path.isdir(f"{dl}/railnight") else None
    areas, classes, n, unm, nareas = {}, {}, {}, {}, {}
    for key, idx in g.items():
        areas[key], classes[key], n[key], unm[key] = shares(cls, idx)
        if night is not None: nareas[key] = shares(night, idx, NIGHT_BANDS, 11)[0]
    out = {"source": "Defra, strategic noise mapping Round 4, 'Rail Noise - All Metrics - England Round 4' (Defra Data Services Platform), layer Rail_Noise_Lden_England_Round_4_All",
           "url": "https://environment.data.gov.uk/dataset/3fb3c2d7-292c-4e0a-bd5b-d8e4e1fe2947", "wms": WMS,
           "licence": "Open Government Licence v3; (c) Department for Environment, Food & Rural Affairs copyright and/or database right 2023. All rights reserved.",
           "year": "Round 4: modelled year 2021, analysis undertaken 2022",
           "metric": "[medium, high] = % of the area's home postcodes whose position is in a 10 m cell of rail Lden 55 to <65 dB / 65 dB and over (same bands and method as LHM_BELTENV road and rail)",
           "null": f"fewer than {MIN_PC} home postcodes inside the mapped grid", "areas": areas,
           "classes_labels": B.LABELS, "classes": classes, "n": n, "unmapped": {k: v for k, v in unm.items() if v}}
    if night is not None:
        out["night_metric"] = "[medium, high] = % of home postcodes at rail Lnight (23:00-07:00) 50 to <60 dB / 60 dB and over; layer Rail_Noise_Lnight_England_Round_4_All"
        out["night"] = nareas
    json.dump(out, open(outp, "w"), separators=(",", ":"))
    print("postcodes outside the grid:", int((cls < 0).sum()), "of", len(cls), "| null areas:", sorted(k for k, v in areas.items() if v is None))
    describe("rail Lden, all areas", areas)
    for nm, f in (("London districts", lambda k: k[0] == "d" and k in list(g)[:266]), ("belt districts", lambda k: k[0] == "d" and k not in list(g)[:266])):
        describe("rail Lden, " + nm, {k: v for k, v in areas.items() if f(k)}, 5)
    if night is not None: describe("rail Lnight, all areas", nareas)
if __name__ == "__main__":
    if sys.argv[1] == "fetch":
        for kind in sys.argv[4:] or ["rail", "railnight"]: fetch_layer(sys.argv[2], sys.argv[3], kind, LAYERS[kind][0], LAYERS[kind][1])
    else: build(*sys.argv[2:7])
