"""Sales with a measured floor area, one small file per London postcode district, for the "sales near this postcode" list.
Input: the rows kept by tools/bedrooms.py from the UCL price-per-square-metre dataset (sales in 2023 and 2024).
Each sale: [postcode, F flat or H house, L leasehold or F freehold, price, floor area m2, month sold]. No house numbers or street names.
Same outlier limits as tools/bedrooms.py. Usage: python3 nearby_sales.py <rows.pkl> <out dir>"""
import pickle, json, os, sys, collections
rows, out = pickle.load(open(sys.argv[1], "rb")), sys.argv[2]; os.makedirs(out, exist_ok=True); by = collections.defaultdict(list)
for pc, typ, ten, price, sqm, rooms, la, date in rows:
    if not pc or not sqm or sqm < 15 or not 1000 <= price / sqm <= 40000: continue
    by[pc.split(" ")[0]].append([pc, "F" if typ == "F" else "H", ten, int(price), round(sqm), date[:7]])
for d, v in by.items():
    v.sort(key=lambda r: (r[0], r[5])); json.dump(v, open(f"{out}/{d}.json", "w"), separators=(",", ":"))
print(len(by), "districts,", sum(len(v) for v in by.values()), "sales,", sum(os.path.getsize(f"{out}/{f}") for f in os.listdir(out)) // 1024, "KB")
