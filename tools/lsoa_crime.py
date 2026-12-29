"""Neighbourhood (LSOA) crime rates for London, for the postcode report: Met Police recorded crime over the latest 12 months
per 1,000 residents, same files and method as tools/crime.py. City of London neighbourhoods are left out (own police force).
Output {"months":[first,last],"r":{lsoa code: rate}} is embedded in the page as window.LHM_LSOA.
Usage: python3 lsoa_crime.py <work dir> <out.json>"""
import csv, json, collections, sys
work, out = sys.argv[1:3]
rows = list(csv.reader(open(f"{work}/crime/lsoa_latest.csv", encoding="utf-8-sig"))); head = rows[0]
months = [c for c in head if c.isdigit()][-12:]; cols = [head.index(m) for m in months]; crime = collections.Counter()
for r in rows[1:]: crime[r[0]] += sum(int(r[i]) for i in cols)
pop = {r["GEOGRAPHY_CODE"]: (int(r["OBS_VALUE"]), r["GEOGRAPHY_NAME"]) for r in csv.DictReader(open(f"{work}/crime/pop.csv"))}
rate = {k: round(v / pop[k][0] * 1000) for k, v in crime.items() if pop[k][0] >= 300 and not pop[k][1].startswith("City of London")}
json.dump({"months": [months[0], months[-1]], "r": rate}, open(out, "w"), separators=(",", ":")); print(len(rate), "neighbourhoods")
# Commuter belt neighbourhoods are added to the same blob under "b" from the police.uk counts tools/belt_crime.py caches
# (police/lsoa_counts.json) divided by ONS mid-2025 residents, for every neighbourhood holding a commuter-district postcode.
