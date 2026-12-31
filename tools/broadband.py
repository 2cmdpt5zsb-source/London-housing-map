"""Broadband availability by council, for the area panel. Writes data/broadband.json; the page is not touched.

Source: Office for National Statistics, Explore local statistics, "Connectivity" indicators, which republish the
regulator Ofcom's Connected Nations local authority figures. Open Government Licence v3.0 (footer of every ONS page).
  https://www.ons.gov.uk/explore-local-statistics/indicators/premises-full-fibre        (and the CSV behind it:)
  https://www.ons.gov.uk/explore-local-statistics/api/v1/data/<indicator>.csv?time=all
Month: January 2026 (Ofcom Connected Nations update, Spring 2026; ONS says "Data source: Ofcom, published 13 May 2026").
Ofcom's own downloads (search results list postcode and output area files, and a later July 2026 edition) sit on
www.ofcom.org.uk, which refuses automated requests, so council level is the finest official figure reached here.

Measures, in ONS's words (each "in the UK, as of January 2026"):
  full fibre      premises-full-fibre         "the percentage of premises that have coverage from a full-fibre service"
  gigabit         gigabit-capable-broadband   "the percentage of premises that have coverage from a gigabit-capable service
                                               (download speeds of 1,000 Mbps or more)"
  superfast       superfast-broadband         "the percentage of premises with access to a superfast broadband service
                                               (download speed of at least 30 Mbit/s)"
  ultrafast       ultrafast-broadband         "... ultrafast broadband service (download speed of at least 300 Mbit/s)"
  4G, 5G outdoor  4g-coverage, 5g-coverage    "the percentage of geographic areas with 4G [5G] signal outdoors from at least
                                               1 operator (signal strength threshold is -105dBm [-110dBm])"
  below 10 Mbit/s not published by ONS (Ofcom's "unable to get decent broadband" measure): always null here.
  Indoor mobile coverage is not published by ONS either; the 4G/5G figures are share of LAND AREA, outdoors, not homes.

Method: no aggregation. One row per lower-tier or unitary council, copied as published and keyed by the council
name used in window.LHM_COUNCIL["la"] (names match ONS exactly; the run stops if one does not). A district or town
takes its council's figure, so the page must label these as council-wide. A blank in the source becomes null, never 0.

Caveats: availability, not take-up and not the speed people get: it counts premises that could order the service.
"Premises" is as published by ONS. Ofcom's own headline for the same month (82% full fibre, 89% gigabit, of UK
homes) was seen only in a search-result summary, not opened; ONS gives UK 81.0% and 87.8% of premises. Gigabit includes full fibre and upgraded cable, so gigabit >= full fibre. Council averages hide streets
with nothing better than old copper lines. Snapshot is January 2026; networks are still being built.

Output: {"source","asat","level":"council","england":[ff,gig,superfast,None],"uk":[...],
         "areas":{council:[full fibre %, gigabit %, superfast %, below 10 Mbit/s % (null)]},
         "extra":{council:[ultrafast %, 4G outdoor area %, 5G outdoor area %]}, "extra_england":[...]}

Usage: python3 -I broadband.py <empty download dir> <index.html> <out.json> [--fetch]
  --fetch downloads the six CSVs (a few KB each) into the download dir; without it the saved copies are read."""
import csv, json, sys, urllib.request
raw, index, out = sys.argv[1:4]
IND = ["premises-full-fibre", "gigabit-capable-broadband", "superfast-broadband", "ultrafast-broadband", "4g-coverage", "5g-coverage"]
API = "https://www.ons.gov.uk/explore-local-statistics/api/v1/data/%s.csv?time=all"
PERIOD = "2026-01-01"
if "--fetch" in sys.argv:
    for i in IND:
        rq = urllib.request.Request(API % i, headers={"User-Agent": "Mozilla/5.0"})
        open(f"{raw}/ons_{i}.csv", "wb").write(urllib.request.urlopen(rq, timeout=60).read())
val = {}
for i in IND:
    rows = list(csv.DictReader(open(f"{raw}/ons_{i}.csv", encoding="utf-8-sig")))
    periods = {r["period"] for r in rows}
    assert periods == {PERIOD}, f"{i}: periods {periods}; update PERIOD and the docstring month"
    val[i] = {}
    for r in rows:
        v = r["value"].strip()
        val[i][r["areanm"] if r["areacd"][0] != "K" and r["areacd"][:3] not in ("E92",) else r["areacd"]] = float(v) if v else None
def row(key, inds):
    return [val[i].get(key) for i in inds]
s = open(index, encoding="utf-8").read(); j = s.index("window.LHM_COUNCIL=")
names = sorted(json.JSONDecoder().raw_decode(s[s.index("{", j):])[0]["la"])
missing = [n for n in names if n not in val[IND[0]]]
assert not missing, f"council names not in ONS file: {missing}"
areas = {n: row(n, IND[:3]) + [None] for n in names}
extra = {n: row(n, IND[3:]) for n in names}
for n, a in areas.items():
    assert all(x is None or 0 < x <= 100 for x in a), (n, a)
    assert a[0] is None or a[1] is None or a[1] >= a[0] - 0.05, f"gigabit below full fibre: {n} {a}"
res = {"source": "Office for National Statistics, Explore local statistics (Connectivity indicators), from Ofcom Connected Nations; Open Government Licence v3.0",
       "url": "https://www.ons.gov.uk/explore-local-statistics/indicators/premises-full-fibre",
       "asat": "January 2026", "level": "council",
       "measures": ["full fibre % of premises", "gigabit-capable % of premises", "superfast (30 Mbit/s+) % of premises", "below 10 Mbit/s % (not published at this level: null)"],
       "extra_measures": ["ultrafast (300 Mbit/s+) % of premises", "4G outdoor signal, % of land area, any operator", "5G outdoor signal, % of land area, any operator"],
       "england": row("E92000001", IND[:3]) + [None], "uk": row("K02000001", IND[:3]) + [None],
       "extra_england": row("E92000001", IND[3:]), "areas": areas, "extra": extra}
json.dump(res, open(out, "w"), separators=(",", ":"), ensure_ascii=False)
print("councils", len(areas), "| England", res["england"], res["extra_england"], "| UK", res["uk"])
for k, lab in enumerate(res["measures"][:3]):
    v = sorted(a[k] for a in areas.values() if a[k] is not None); n = len(v)
    print(f"{lab}: n={n} min {v[0]} q1 {v[n // 4]} median {v[n // 2]} q3 {v[3 * n // 4]} max {v[-1]}")
