"""How reliably trains actually ran at each of the map's stations over the latest full year, from the Office of Rail and Road
(ORR) "Performance at stations" tables (station-level punctuality and cancellations; first published March 2025, 4-weekly).

Source (ORR data portal, https://dataportal.orr.gov.uk/performance; Open Government Licence v3.0, Crown copyright):
 - Table 3130a "Time to 3 and cancellations by station": one row per station per 4-week rail period from April 2023, with
   Scheduled Stops, Recorded Station Stops, Recorded Stations Stops Percentage, Time To 3 Percentage, Cancellations Percentage.
   https://dataportal.orr.gov.uk/umbraco/api/databricksreport/downloadcsv?contentId=5160
 - Table 3130c, the same by Network Rail region and route (summed here for the Great Britain figure).   ...contentId=5162
 - Table 1410 "Passenger entries and exits and interchanges by station (csv)", used ONLY as ORR's own station list: it gives
   the Three Letter Code (TLC, the same thing as a CRS code) for each ORR station name.
   https://dataportal.orr.gov.uk/media/1909/table-1410-passenger-entries-and-exits-and-interchanges-by-station.csv
 - NaPTAN (DfT, OGL v3.0), national rail area 910: TIPLOC, CRS code and position of every station.
   https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=xml&atcoAreaCodes=910

Definitions (ORR's wording, from the table page):
 - Time to 3 (%): "Percentage of trains that arrived at the station within three minutes of the scheduled time (derived from
   recorded stops)". Early arrivals count as on time. Covers every passenger train calling at the station, in both directions,
   all day, all week: it is NOT a London-bound or peak-hour figure.
 - Cancellations (%): "Percentage of trains that were scheduled but did not call at the station (derived from scheduled stops)".
   This is a plain share of scheduled calls. It is NOT the industry "cancellations score" (which weights a part-cancelled train
   as half); it runs lower than that score (Great Britain, same year: 3.3% of stops against a 4.0% score). ORR's quarterly
   release says trains removed from the timetable before 22:00 the evening before are not "planned"; ORR does not spell out
   whether the station table follows the same rule, but assume pre-planned cuts (strike timetables) are NOT counted.
 - ORR marks a period's Time to 3 as "[u]" (low quality) when it rests on fewer than 56 trains or when under half the
   scheduled stops were recorded. ORR publishes NO station-level "On Time" (to the minute) figure: only Time to 3.
 - ORR calls these tables "management information", not accredited official statistics; the latest periods are provisional.

Period: the latest 13 four-week rail periods in the file (one whole year, so every season counts once), rather than a single
period, which would be seasonal (autumn leaf-fall, summer heat, winter storms). The yearly figures are rebuilt from the periods:
 - time_to_3 = sum(Time To 3 % x Recorded Station Stops) / sum(Recorded Station Stops), over the periods not marked [u];
   null when fewer than 10 of the 13 periods are usable, or fewer than 728 recorded stops in total (56 a period).
 - cancel = sum(Cancellations % x Scheduled Stops) / sum(Scheduled Stops) over all 13 periods.
 ORR publishes the percentages to one decimal place, so a rebuilt yearly figure can be out by up to 0.05 of a point.

Matching (by official code, never by fuzzy name):
 - commuter-belt stations: data/belt_trains.json holds the TfL/NaPTAN id found for each station ("910G" + TIPLOC);
   NaPTAN turns the TIPLOC into a CRS code; ORR Table 1410 turns the CRS/TLC into ORR's station name; Table 3130a is read by
   that name (3130a carries no code of its own, but uses the same ORR station names as 1410).
 - London stations (name, lat, lon in LHM_POINTS.stations): the NaPTAN rail station within 300 m whose name, once
   "Rail Station", "London", brackets, level suffixes and punctuation are dropped, equals the map's; then CRS -> ORR name as
   above. Six stations missing from the NaPTAN rail file take the code ORR lists against the identical name (MISSING below);
   St Pancras low-level (SPL) is read as ORR's single St Pancras (STP); one ORR wording difference is aliased (ORR_ALIAS).
   Map entries with only Tube, DLR or tram service are skipped (ORR's data has no such trains), even where a National Rail
   station of the same name stands beside them. A name that is also a commuter-belt station keeps its belt match.
 - Everything unmatched is listed under "unmatched" in the output, with the reason.

Output: {"period", "periods", "published", "source", "licence", "definitions", "national": {"time_to_3", "cancel", ...},
 "stations": {"<map station name>": {"time_to_3": pct or null, "cancel": pct, "scheduled": scheduled stops in the year,
 "recorded": recorded stops in the year, "periods": periods with a usable Time to 3, "code": CRS, "orr": ORR station name}},
 "unmatched": {...}}

Caveats: all-day, both-direction figures; a station served by several operators blends them (Table 3130b splits by operator);
Underground, DLR and tram services are not in ORR's data, so a station such as Amersham or Rickmansworth shows only its
National Rail trains; a few stations have less than a year of data (newly opened) and say so through "periods".

Usage: python3 -I rail_performance.py <index.html> <belt_trains.json> <raw dir> <out.json>
 <raw dir> holds t3130a.csv, t3130c.csv, t1410.csv and naptan910.xml; any that is missing is downloaded there with curl."""
import csv, json, math, os, re, subprocess, sys, datetime, xml.etree.ElementTree as ET
index, belt_json, raw, out = sys.argv[1:5]
P = "https://dataportal.orr.gov.uk/"
FILES = {"t3130a.csv": P + "umbraco/api/databricksreport/downloadcsv?contentId=5160",
         "t3130c.csv": P + "umbraco/api/databricksreport/downloadcsv?contentId=5162",
         "t1410.csv": P + "media/1909/table-1410-passenger-entries-and-exits-and-interchanges-by-station.csv",
         "naptan910.xml": "https://naptan.api.dft.gov.uk/v1/access-nodes?dataFormat=xml&atcoAreaCodes=910"}
os.makedirs(raw, exist_ok=True)
for f, u in FILES.items():
    p = os.path.join(raw, f)
    if not os.path.exists(p) or os.path.getsize(p) < 1000:
        subprocess.run(["curl", "-sS", "-f", "-L", "-m", "600", "-o", p, u], check=True)
rd = lambda f: list(csv.DictReader(open(os.path.join(raw, f), encoding="utf-8-sig", newline="")))
num = lambda v: float(v) if re.fullmatch(r"-?\d+(\.\d+)?", (v or "").strip()) else None

# ---- the map's stations
s = open(index, encoding="utf-8").read(); dec = json.JSONDecoder()
grab = lambda n: dec.raw_decode(s, s.index("window." + n + "=") + len("window." + n + "="))[0]
belt = sorted(grab("LHM_BELTTRAINS")["st"]); london = grab("LHM_POINTS")["stations"]
belt_id = {k: v.get("id") for k, v in json.load(open(belt_json)).items()}

# ---- NaPTAN: TIPLOC -> CRS, and every rail stop point as (name, lat, lon, CRS)
N = "{http://www.naptan.org.uk/}"; tip2crs = {}; nap = []
for sp in ET.parse(os.path.join(raw, "naptan910.xml")).getroot().iter(N + "StopPoint"):
    if sp.get("Status", "active") != "active": continue
    ref = sp.find(f".//{N}AnnotatedRailRef")
    if ref is None: continue
    tip, crs = ref.findtext(N + "TiplocRef"), ref.findtext(N + "CrsRef"); nm = sp.findtext(f"{N}Descriptor/{N}CommonName") or ""
    la, lo = sp.findtext(f".//{N}Latitude"), sp.findtext(f".//{N}Longitude")
    if not crs: continue
    if tip: tip2crs[tip] = crs
    if la and lo: nap.append((nm, float(la), float(lo), crs))

# ---- ORR station list: TLC -> ORR station name (footnote markers such as "[note 1]" dropped)
tlc_col = None; tlc2orr = {}
for r in rd("t1410.csv"):
    tlc_col = tlc_col or next(k for k in r if "Three Letter Code" in k)
    tlc2orr[r[tlc_col].strip()] = re.sub(r"\s*\[note \d+\]", "", r["Station name"]).strip()

# ---- Table 3130a: latest 13 periods
rows = rd("t3130a.csv")
def pkey(t):
    m = re.fullmatch(r"Apr (\d{4}) to Mar \d{4} \(Period (\d\d)\)", t.strip()); return (int(m.group(1)), int(m.group(2)))
periods = sorted({r["Time Period"] for r in rows}, key=pkey); last = periods[-13:]
assert len(last) == 13 and [pkey(p) for p in last] == sorted(pkey(p) for p in last)
def plabel(p):   # a rail year runs 1 April to 31 March in 13 periods; period 1 and 13 vary in length, 2 to 12 are 28 days
    y, n = pkey(p); return f"{y}-{str(y + 1)[2:]} P{n:02d}"
def yearly(rs):
    sch = rec = t3w = t3n = cw = cn = 0.0; used = 0
    for r in rs:
        a, b, t, c = num(r["Scheduled Stops"]), num(r["Recorded Station Stops"]), num(r["Time To 3 Percentage"]), num(r["Cancellations Percentage"])
        sch += a or 0; rec += b or 0
        if t is not None and b: t3w += t * b; t3n += b; used += 1
        if c is not None and a: cw += c * a; cn += a
    return {"time_to_3": round(t3w / t3n, 1) if used >= 10 and t3n >= 728 else None, "cancel": round(cw / cn, 1) if cn else None,
            "scheduled": int(sch), "recorded": int(rec), "periods": used}
by = {}
for r in rows:
    if r["Time Period"] in last: by.setdefault(r["Station Name"].strip(), []).append(r)
orr = {k: yearly(v) for k, v in by.items()}
nat = yearly([{"Scheduled Stops": str(sum(num(r["Scheduled Stops"]) or 0 for r in g)), "Recorded Station Stops": str(sum(num(r["Recorded Station Stops"]) or 0 for r in g)),
               "Time To 3 Percentage": str(sum((num(r["Time To 3 Percentage"]) or 0) * (num(r["Recorded Station Stops"]) or 0) for r in g) / sum(num(r["Recorded Station Stops"]) or 0 for r in g)),
               "Cancellations Percentage": str(sum((num(r["Cancellations Percentage"]) or 0) * (num(r["Scheduled Stops"]) or 0) for r in g) / sum(num(r["Scheduled Stops"]) or 0 for r in g))}
              for g in [[r for r in rd("t3130c.csv") if r["Time Period"] == p] for p in last]])

# ---- match
def norm(t):   # station name without "Rail Station", "London", brackets, level/line suffixes (LL, Low Level, ELL, NLL) and punctuation
    t = re.sub(r"\(.*?\)", "", t.lower().replace("&", "and")); t = re.sub(r"\b(rail station|underground station|station|london|low level|high level|ll|ell|nll)\b", "", t)
    return re.sub(r"[^a-z0-9]", "", t)
# Stations that the NaPTAN rail file lacks (the Elizabeth line's central section and Barking Riverside), given the code that
# ORR Table 1410 lists against the identical station name; used only if the map name still equals the ORR name for that code.
MISSING = {"Bond Street": "BDS", "Tottenham Court Road": "TCR", "Canary Wharf": "CWX", "Custom House": "CUS", "Woolwich": "WWC", "Barking Riverside": "BGV"}
CODE_ALIAS = {"SPL": "STP"}   # NaPTAN codes St Pancras low-level (Thameslink) platforms SPL; ORR reports one St Pancras, STP
ORR_ALIAS = {"Northumberland Park London": "Northumberland Park"}   # Table 1410 wording v Table 3130a wording, same station (NUM)
def dist(a, b, c, d):
    x = math.radians(d - b) * math.cos(math.radians((a + c) / 2)); y = math.radians(c - a); return 6371000 * math.hypot(x, y)
stations = {}; unmatched = {}
def put(name, crs, why_none):
    if not crs: unmatched[name] = why_none; return
    crs = CODE_ALIAS.get(crs, crs); o = tlc2orr.get(crs)
    if not o: unmatched[name] = f"code {crs} is not in ORR Table 1410"; return
    o = ORR_ALIAS.get(o, o)
    if o not in orr: unmatched[name] = f"ORR name '{o}' ({crs}) is not in Table 3130a"; return
    stations[name] = dict(orr[o], code=crs, orr=o)
for k in belt:
    i = belt_id.get(k) or ""
    tip = i[4:] if i.startswith("910G") else None
    put(k, tip2crs.get(tip), f"no National Rail station id (id {i or 'none'})" if not tip else f"TIPLOC {tip} has no CRS in NaPTAN")
skipped = 0; RAIL = {"national-rail", "overground", "elizabeth-line"}
for nm, la, lo, modes in london:
    if nm in stations or nm in unmatched: continue
    if not set(modes) & RAIL: skipped += 1; continue   # Tube, DLR or tram only: not in ORR's data
    near = sorted((dist(la, lo, v[1], v[2]), v[0], v[3]) for v in nap if abs(v[1] - la) < 0.01)
    hit = [c for d, n, c in near if d <= 300 and norm(n) == norm(nm)]
    if not hit and nm in MISSING and norm(tlc2orr.get(MISSING[nm], "")) == norm(nm): hit = [MISSING[nm]]
    if not hit:
        put(nm, None, "no NaPTAN rail station of the same name within 300 m" + (f" (nearest: {near[0][1]}, {near[0][0]:.0f} m)" if near else ""))
    else: put(nm, hit[0], "")

res = {"period": f"{plabel(last[0])} to {plabel(last[-1])} (the latest 13 four-week rail periods, one year)", "periods": last,
       "published": "ORR data portal, Performance at stations, Table 3130a; file downloaded " + datetime.date.fromtimestamp(os.path.getmtime(os.path.join(raw, "t3130a.csv"))).isoformat(),
       "source": "Office of Rail and Road, Performance at stations, Tables 3130a and 3130c, https://dataportal.orr.gov.uk/performance ; station codes from ORR Table 1410 and DfT NaPTAN",
       "licence": "Contains public sector information licensed under the Open Government Licence v3.0. Source: Office of Rail and Road.",
       "definitions": {"time_to_3": "% of recorded station stops where the train arrived early or less than three minutes late; all trains calling, both directions, all day",
                       "cancel": "% of scheduled station stops where the train did not call (plain share, not the half-weighted cancellations score)",
                       "scheduled": "scheduled station stops in the year", "recorded": "recorded station stops in the year",
                       "periods": "how many of the 13 periods have a Time to 3 that ORR did not mark low quality [u]; time_to_3 is null below 10"},
       "national": dict(nat, note="Great Britain, all routes in Table 3130c summed over the same 13 periods"),
       "stations": dict(sorted(stations.items())), "unmatched": dict(sorted(unmatched.items()))}
json.dump(res, open(out, "w"), ensure_ascii=False, separators=(",", ":"))
b = sum(1 for k in belt if k in stations); l = len(stations) - b
print(f"{res['period']}\nGB: {nat}\ncommuter belt {b}/{len(belt)}; London {l} matched, {len([k for k in unmatched if k not in belt])} unmatched, {skipped} Tube/DLR/tram-only skipped")
for k, v in unmatched.items(): print("  unmatched:", k, "-", v)
