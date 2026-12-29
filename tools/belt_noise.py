"""Road and rail noise for commuter-belt districts and towns, and the same measure for London districts.
Source: Defra strategic noise mapping Round 4 (modelled 2021 traffic, analysis undertaken 2022), 10 m grid, receptor height 4 m:
'Road Noise - All Metrics - England Round 4' and 'Rail Noise - All Metrics - England Round 4' on the Defra Data Services
Platform (environment.data.gov.uk), layers Road_Noise_Lden_England_Round_4_All and Rail_Noise_Lden_England_Round_4_All
(all road / all railway sources, not only the 'major' ones). Open Government Licence v3.
The raw-value service (WCS GetCoverage) refused every request with HTTP 429 on 29 Dec 2026, so this reads the publisher's WMS
maps instead, at the grid's own 10 m resolution and aligned to its cells, drawn in the publisher's default style, whose ten
colours are its ten 5 dB classes (<40, 40-45 ... 75-80, >=80). Each colour is turned back into its class; nothing is interpolated.
Each home postcode takes the class of the 10 m cell it falls in. A district or town figure is the share of its home postcodes
in each class; 'medium' and 'high' bands are sums of classes (see BANDS).
Steps:  python3 -I belt_noise.py fetch <pc_geo.json> <download dir>
        python3 -I belt_noise.py build <pc_geo.json> <download dir> <index.html> <out noise.json>
"""
import json, os, sys, time, collections, statistics, urllib.request
sys.path.insert(0, __file__.rsplit("/", 1)[0]); from commuter_towns import TOWNS
import numpy as np
from pyproj import Transformer
LAYERS = {"road": ("https://environment.data.gov.uk/spatialdata/road-noise-all-metrics-england-round-4/wms", "Road_Noise_Lden_England_Round_4_All"),
          "rail": ("https://environment.data.gov.uk/spatialdata/noise-data/wms", "Rail_Noise_Lden_England_Round_4_All")}
# publisher's default style (WMS GetStyles), both layers: colour -> class index; class i covers LOW[i] <= Lden < LOW[i+1]
COLOURS = ["ffffff", "b8d6d1", "cee4cc", "e2f2bf", "f3c683", "e87e4d", "cd463e", "a11a4d", "75085c", "430a4a"]
LABELS = ["<40", "40-45", "45-50", "50-55", "55-60", "60-65", "65-70", "70-75", "75-80", ">=80"]
BANDS = {"medium": (4, 5), "high": (6, 7, 8, 9)}        # medium = Lden 55 to <65 dB; high = Lden 65 dB and over
TILE, PX, OFF = 20000, 10, -5                           # 20 km tiles; grid cell edges sit at ...5 m (cell centres at ...0)
MIN_PC = 30
def points(geo_path):
    geo = json.load(open(geo_path)); pcs = [(k, v) for k, v in geo.items() if v and v[1] is not None]
    tr = Transformer.from_crs(4326, 27700, always_xy=True)
    E, N = tr.transform([v[2] for _, v in pcs], [v[1] for _, v in pcs])
    return [k for k, _ in pcs], np.array(E), np.array(N)
def tile_of(E, N): return np.floor((E - OFF) / TILE).astype(int), np.floor((N - OFF) / TILE).astype(int)
def tile_path(dl, kind, tx, ty): return f"{dl}/{kind}/{kind}_{tx}_{ty}.png"
def fetch(geo_path, dl):
    _, E, N = points(geo_path); tx, ty = tile_of(E, N); tiles = sorted(set(zip(tx.tolist(), ty.tolist())))
    print(len(tiles), "tiles of", TILE // 1000, "km per layer")
    for kind, (url, layer) in LAYERS.items():
        os.makedirs(f"{dl}/{kind}", exist_ok=True)
        for x, y in tiles:
            p = tile_path(dl, kind, x, y)
            if os.path.exists(p): continue
            x0, y0 = x * TILE + OFF, y * TILE + OFF; n = TILE // PX
            q = (f"{url}?service=WMS&version=1.3.0&request=GetMap&layers={layer}&styles=&crs=EPSG:27700"
                 f"&bbox={x0},{y0},{x0 + TILE},{y0 + TILE}&width={n}&height={n}&format=image/png&transparent=true")
            with urllib.request.urlopen(q, timeout=300) as r:
                ct = r.headers.get("Content-Type", ""); body = r.read()
            if not ct.startswith("image/png"): sys.exit(f"STOP: {kind} tile {x},{y} returned {ct}: {body[:300]!r}")
            open(p, "wb").write(body); print(kind, x, y, len(body), flush=True); time.sleep(4)
def classes(geo_path, dl):
    """class index per postcode for each layer; -1 = outside the mapped grid (transparent)"""
    from PIL import Image
    pcs, E, N = points(geo_path); tx, ty = tile_of(E, N); out = {}
    lut = {tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)): k for k, c in enumerate(COLOURS)}
    for kind in LAYERS:
        cls = np.full(len(pcs), -9, dtype=int)
        for x, y in sorted(set(zip(tx.tolist(), ty.tolist()))):
            a = np.array(Image.open(tile_path(dl, kind, x, y)).convert("RGBA")); n = TILE // PX; assert a.shape[:2] == (n, n), a.shape
            code = np.full(a.shape[:2], -9, dtype=int); code[a[..., 3] == 0] = -1
            for rgb, k in lut.items(): code[(a[..., 0] == rgb[0]) & (a[..., 1] == rgb[1]) & (a[..., 2] == rgb[2]) & (a[..., 3] > 0)] = k
            if (code == -9).any(): sys.exit(f"STOP: {kind} tile {x},{y} has {(code == -9).sum()} pixels in a colour that is not in the publisher's style")
            m = (tx == x) & (ty == y); col = np.floor((E[m] - (x * TILE + OFF)) / PX).astype(int); row = n - 1 - np.floor((N[m] - (y * TILE + OFF)) / PX).astype(int)
            cls[m] = code[row, col]
        assert (cls != -9).all(); out[kind] = cls
    return pcs, E, N, out
def build(geo_path, dl, index, outp):
    pcs, E, N, cls = classes(geo_path, dl)
    by = collections.defaultdict(list)
    for i, pc in enumerate(pcs): by[pc.split(" ")[0]].append(i)
    def fig(ds):
        idx = np.array([i for d in ds for i in by.get(d, [])], dtype=int); r = {"n": int(len(idx))}
        for kind in LAYERS:
            c = cls[kind][idx] if len(idx) else np.array([], dtype=int); ok = c[c >= 0]
            r[kind + "_unmapped"] = int((c < 0).sum())
            if len(ok) < MIN_PC: r[kind] = None; r[kind + "_classes"] = None; continue
            h = np.bincount(ok, minlength=10) / len(ok) * 100
            r[kind] = [round(float(sum(h[k] for k in BANDS["medium"])), 1), round(float(sum(h[k] for k in BANDS["high"])), 1)]
            r[kind + "_classes"] = [round(float(v), 1) for v in h]
        return r
    areas = {}
    for t, ds in TOWNS.items():
        for d in ds.split(): areas["d:" + d] = fig([d])
        areas["b:" + t] = fig(ds.split())
    txt = open(index, encoding="utf-8").read(); i = txt.index("window.LHM_AREAS=") + 17
    london = {}
    for a in json.JSONDecoder().raw_decode(txt, i)[0]["districts"]:
        f = fig([a["id"]]); e = a.get("env") or {}; f["gla_road"], f["gla_rail"], f["inside"] = e.get("road"), e.get("rail"), a.get("inside"); london[a["id"]] = f
    meta = {"source": "Defra, strategic noise mapping Round 4: 'Road Noise - All Metrics - England Round 4' and 'Rail Noise - All Metrics - England Round 4' (Defra Data Services Platform)",
            "urls": {"road": "https://environment.data.gov.uk/dataset/562c9d56-7c2d-4d42-83bb-578d6e97a517", "rail": "https://environment.data.gov.uk/dataset/3fb3c2d7-292c-4e0a-bd5b-d8e4e1fe2947",
                     "road_wms": LAYERS["road"][0], "rail_wms": LAYERS["rail"][0]},
            "layers": [v[1] for v in LAYERS.values()], "version": "Round 4; modelled year 2021 (temporal extent 2021-01-01 to 2021-12-31); analysis undertaken 2022; published December 2023",
            "licence": "Open Government Licence v3 (as stated in the dataset record); attribution: (c) Department for Environment, Food & Rural Affairs copyright and/or database right 2023. All rights reserved.",
            "downloaded": "2026-12-29", "metric": "Lden (day-evening-night level), dB, 10 m grid, receptor height 4 m, lower cut-off 40 dB",
            "definitions": {"road / rail": "[medium, high] = % of home postcodes whose position falls in a cell of Lden 55 to <65 dB / Lden 65 dB and over",
                            "road_classes / rail_classes": "% of home postcodes in each of the publisher's classes: " + ", ".join(LABELS) + " dB Lden",
                            "n": "home postcodes", "*_unmapped": "home postcodes outside the mapped grid (left out)", "null": f"fewer than {MIN_PC} home postcodes inside the mapped grid",
                            "note": "cells below the 40 dB cut-off are counted as '<40', i.e. quiet for that source; the 'All' layers model all road / all railway sources, so this is not only major roads"}}
    json.dump({"meta": meta, "areas": areas, "london": london}, open(outp, "w"), separators=(",", ":"))
    report(areas, london)
def rank(x):
    o = sorted(range(len(x)), key=lambda i: x[i]); r = [0.0] * len(x); i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and x[o[j + 1]] == x[o[i]]: j += 1
        for k in range(i, j + 1): r[o[k]] = (i + j) / 2
        i = j + 1
    return r
def report(areas, london):
    dk = [k for k in areas if k[0] == "d"]; bk = [k for k in areas if k[0] == "b"]
    for kind in LAYERS:
        print(f"== {kind}: belt districts with figure {sum(areas[k][kind] is not None for k in dk)}/{len(dk)}, towns {sum(areas[k][kind] is not None for k in bk)}/{len(bk)}, unmapped postcodes {sum(areas[k][kind + '_unmapped'] for k in dk)}")
        hi = sorted((areas[k][kind][1], k) for k in dk if areas[k][kind]); med = [areas[k][kind][0] for k in dk if areas[k][kind]]
        print("   belt high: min", hi[0], "median", statistics.median(v for v, _ in hi), "max", hi[-1], "| medium median", statistics.median(med), "| districts with high > 33.3:", [k for v, k in hi if v > 100 / 3])
        print("   belt districts where every postcode is <40 dB:", [k for k in dk if areas[k][kind] and areas[k][kind + "_classes"][0] == 100])
        L = [(k, v) for k, v in london.items() if v[kind] and v["gla_" + kind]]
        print(f"   London districts compared: {len(L)} of {len(london)}")
        for bi, name in ((1, "high"), (0, "medium")):
            g = [float(v["gla_" + kind][bi]) for _, v in L]; print(f"   GLA {name}: median {statistics.median(g)}")
            best = []
            for lo in range(1, 9):
                for hi_ in ([10] if bi == 1 else range(lo + 1, 10)):
                    m = [sum(v[kind + "_classes"][lo:hi_]) for _, v in L]
                    if len(set(m)) < 2: continue
                    best.append((round(statistics.median(abs(a - b) for a, b in zip(m, g)), 1), LABELS[lo].split("-")[0].strip(">=") + ("+" if hi_ == 10 else " to <" + LABELS[hi_].split("-")[0].strip(">=")),
                                 round(statistics.correlation(m, g), 3), round(statistics.correlation(rank(m), rank(g)), 3), round(statistics.median(m), 1)))
            mine = [v[kind][bi] for _, v in L]
            print(f"     chosen band: Pearson {statistics.correlation(mine, g):.3f} Spearman {statistics.correlation(rank(mine), rank(g)):.3f} median abs diff {statistics.median(abs(a - b) for a, b in zip(mine, g)):.1f} (median mine {statistics.median(mine)})")
            print("     alternative class sums (median abs diff, band, Pearson, Spearman, median):", sorted(best)[:4])
        t = 100 / 3; a = sum(v[kind][1] > t for _, v in L); b = sum(v["gla_" + kind][1] > t for _, v in L); flip = [k for k, v in L if (v[kind][1] > t) != (v["gla_" + kind][1] > t)]
        print(f"   'more than a third in the highest band': Defra-based {a}, GLA {b}, districts that flip {len(flip)}: {flip}")
if __name__ == "__main__":
    if sys.argv[1] == "fetch": fetch(sys.argv[2], sys.argv[3])
    else: build(*sys.argv[2:6])
