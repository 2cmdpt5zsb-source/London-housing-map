"""Consumer price inflation for the price-change view: the average of the ONS monthly CPI index (series D7BT, 2015 = 100) over
each year to September, the same twelve months the sold-price medians cover. Prints the line to paste into index.html (CPI_YR).
Usage: python3 cpi.py <d7bt.csv>   (from https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/d7bt/mm23)"""
import csv, json, sys
M = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]; v = {}
for r in csv.reader(open(sys.argv[1], encoding="utf-8")):
    if len(r) == 2 and len(r[0]) == 8 and r[0][5:] in M: v[(int(r[0][:4]), M.index(r[0][5:]) + 1)] = float(r[1])
out = {}
for y in range(2016, 2027):
    ms = [(y - 1, m) for m in (10, 11, 12)] + [(y, m) for m in range(1, 10)]; assert all(k in v for k in ms), y
    out[y] = round(sum(v[k] for k in ms) / 12, 2)
print("const CPI_YR = " + json.dumps(out, separators=(",", ":")) + ";")
