"""Back-test of simple price estimates. Train on London sales (matched to energy certificates) before 1 July 2024,
then estimate every sale from July to December 2024 without seeing it, and compare with the price actually paid."""
import pickle, statistics as st, collections, math, sys
R = pickle.load(open(sys.argv[1], "rb"))
rows = []
for pc, typ, ten, price, area, rooms, la, date in R:
    if not (20 <= area <= 400 and 50000 <= price <= 5000000): continue
    ppm = price / area
    if not (1500 <= ppm <= 25000): continue
    oc, sec = pc.split(" ")[0], pc[:-2]
    rows.append(dict(oc=oc, sec=sec, pc=pc, t="F" if typ == "F" else "H", typ=typ, price=price, area=area, ppm=ppm, la=la, d=date[:7]))
train = [r for r in rows if r["d"] < "2024-07"]; test = [r for r in rows if r["d"] >= "2024-07"]
print("sales used", len(rows), "train", len(train), "test", len(test))
def group(key):
    g = collections.defaultdict(list)
    for r in train: g[key(r)].append(r)
    return g
G_oc = group(lambda r: r["oc"]); G_oct = group(lambda r: (r["oc"], r["t"])); G_sect = group(lambda r: (r["sec"], r["t"])); G_lat = group(lambda r: (r["la"], r["t"]))
# time index: London-wide median £/m² by quarter and flat/house, relative to the last training quarter
q = lambda d: d[:4] + "Q" + str((int(d[5:7]) - 1) // 3 + 1)
Q = collections.defaultdict(list)
for r in train: Q[(q(r["d"]), r["t"])].append(r["ppm"])
IDX = {k: st.median(v) for k, v in Q.items()}
adj = lambda r, t: IDX[("2024Q2", t)] / IDX[(q(r["d"]), t)]
def est_A(x): g = G_oc.get(x["oc"]); return (st.median(r["ppm"] for r in g) * x["area"], None, len(g)) if g and len(g) >= 10 else None
def est_B(x): g = G_oct.get((x["oc"], x["t"])); return (st.median(r["ppm"] for r in g) * x["area"], None, len(g)) if g and len(g) >= 10 else None
def comps(x, wide):
    g = G_sect.get((x["sec"], x["t"]), []); c = [r for r in g if abs(r["area"] / x["area"] - 1) <= wide]
    if len(c) < 8: c = [r for r in G_oct.get((x["oc"], x["t"]), []) if abs(r["area"] / x["area"] - 1) <= wide]
    return c
def est_C(x, time=False, wide=.2):
    c = comps(x, wide)
    if len(c) < 8: return None
    v = sorted((r["ppm"] * (adj(r, x["t"]) if time else 1)) for r in c); n = len(v)
    return (st.median(v) * x["area"], (v[n // 4] * x["area"], v[(3 * n) // 4] * x["area"]), n)
def run(name, f, subset=None):
    T = [x for x in test if not subset or subset(x)]; e = []; inside = 0; rng = 0; widths = []
    for x in T:
        o = f(x)
        if not o: continue
        e.append(abs(o[0] / x["price"] - 1) * 100)
        if o[1]: rng += 1; inside += o[1][0] <= x["price"] <= o[1][1]; widths.append((o[1][1] - o[1][0]) / o[0] * 100)
    e.sort(); n = len(e)
    if not n: print(name, "no estimates"); return
    print(f"{name:46s} covered {n/len(T)*100:5.1f}%  typical error {e[n//2]:4.1f}%  within 10%: {sum(v<=10 for v in e)/n*100:4.1f}%  within 20%: {sum(v<=20 for v in e)/n*100:4.1f}%  off by 30%+: {sum(v>30 for v in e)/n*100:4.1f}%" + (f"  | range holds the price {inside/rng*100:4.1f}%, range width ±{st.median(widths)/2:4.1f}%" if rng else ""))
run("A district £/m² x area", est_A)
run("B district + flat/house £/m² x area", est_B)
run("C similar size, same sector + type", est_C)
run("D as C, prices moved to mid-2024", lambda x: est_C(x, True))
run("D flats only", lambda x: est_C(x, True), lambda x: x["t"] == "F")
run("D houses only", lambda x: est_C(x, True), lambda x: x["t"] == "H")
run("D under £500k", lambda x: est_C(x, True), lambda x: x["price"] < 500000)
run("D £500k to £1m", lambda x: est_C(x, True), lambda x: 500000 <= x["price"] < 1000000)
run("D over £1m", lambda x: est_C(x, True), lambda x: x["price"] >= 1000000)
# wider "most homes" range: 10th to 90th percentile of comparables
def est_E(x):
    c = comps(x, .2)
    if len(c) < 8: return None
    v = sorted(r["ppm"] * adj(r, x["t"]) for r in c); n = len(v)
    return (st.median(v) * x["area"], (v[n // 10] * x["area"], v[min(n - 1, (9 * n) // 10)] * x["area"]), n)
run("E as D, with a 10th-90th range", est_E)
# naive baseline: district median price for the type, ignoring size
def est_0(x): g = G_oct.get((x["oc"], x["t"])); return (st.median(r["price"] for r in g), None, len(g)) if g and len(g) >= 10 else None
run("0 district median price, size ignored", est_0)
