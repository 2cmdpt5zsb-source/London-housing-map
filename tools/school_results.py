"""Published exam results for the state schools on the map, keyed by URN -> data/school_results.json

Source (Department for Education, Explore Education Statistics, Open Government Licence v3.0):
  Key stage 2 attainment, academic year 2025/26, REVISED, published 10 December 2026 (page last updated 18 December 2026)
    https://explore-education-statistics.service.gov.uk/find-statistics/key-stage-2-attainment/2025-26-revised
    "Key stage 2 institution level - Schools (performance)"  data set 90c0ae40-af01-4e9e-b967-a0731bf945af
    "Key stage 2 institution level - Schools (information)"  data set 0a16186a-8efb-4de8-8172-2c837ee315a9
    "Attainment by school characteristics" (national)        data set 161df37b-2a5f-4336-9841-31ab6a494a70
  Key stage 4 performance, academic year 2025/26, PROVISIONAL, published 15 October 2026 (page last updated 17 November 2026;
  the revised figures are due February 2027)
    https://explore-education-statistics.service.gov.uk/find-statistics/key-stage-4-performance/2025-26
    "Key stage 4 institution level - Performance"            data set bf138f04-daa2-4759-b950-937a17a4c675
    "... all state-funded schools by pupil characteristics and geography summary" (national) 7a97ac14-2dad-43d3-9f9a-f0dca8bc2808
  Each CSV is https://explore-education-statistics.service.gov.uk/data-catalogue/data-set/<id>/csv ; save them in one folder as
    ks2_school_performance_2025-26_revised.csv   ks2_school_information_2025-26_revised.csv   ks2_national_by_school_characteristics.csv
    ks4_institution_performance_2025-26_provisional.csv   ks4_national_la_summary.csv

Fields written
  primary   ["P", ks2, pupils]          ks2 = % of pupils meeting the expected standard in reading, writing and maths combined
                                        (expected_standard_pupil_percent, All pupils); pupils = published eligible pupil number
  secondary ["S", a8, em5, p8, pupils]  a8 = average Attainment 8 score per pupil; em5 = % achieving grade 5 or above in both
                                        English and maths GCSE; p8 = Progress 8; pupils = pupils at the end of key stage 4
  england   ks2 = all schools; a8 and em5 = all state-funded schools; p8 as published
  Progress 8 does not exist for 2025/26 (nor 2024/25): there is no key stage 2 baseline for those pupils because primary tests
  were cancelled in 2020 and 2021. The column is "z" for every school, so p8 is null throughout. Nothing is filled in.

Suppression and gaps: any value that is not a plain number becomes null, never 0.
  "c" = suppressed by DfE because the cohort was 5 pupils or fewer (SUPP in the older file layout)
  "z" = not applicable (no pupils at the end of the key stage, no entries, or a measure that was not calculated)
  A school with no row at all is left out of "schools".
  A school is looked up by the phase the map gives it (P -> key stage 2, S -> key stage 4).

Academy conversions: results are published under the URN the school had when the pupils were assessed. The key stage 2
information file carries an official successor field, urn_ac ("Converter academy: URN"). Where a map primary has no result under
its own URN and exactly one school in the file names it in urn_ac, that predecessor's result is used. The key stage 4 files have
no such field, so nothing is linked there.

Usage:  python3 -I tools/school_results.py RAW_DIR [index.html] [data/school_results.json]
"""
import csv, json, os, re, sys

YEAR, PERIOD = "2025/26", "202526"
PUBLISHED = "KS2 revised 10 December 2026; KS4 provisional 15 October 2026"
NUM = re.compile(r"^-?\d+(\.\d+)?$")
def num(v):
    v = (v or "").strip()
    if not NUM.match(v): return None
    f = float(v); return int(f) if f == int(f) and "." not in v else f
def rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f: yield from csv.DictReader(f)
def blob(html, name):
    m = re.search(r"window\." + name + r"\s*=\s*", html)
    return json.JSONDecoder().raw_decode(html, m.end())[0]

def main(raw, index, out):
    html = open(index, encoding="utf-8").read()
    london = blob(html, "LHM_POINTS")["schools"]; belt = blob(html, "LHM_BELTPLACES")["pts"]["schools"]
    phase = {}
    for area, lst in (("London", london), ("belt", belt)):
        for s in lst: phase.setdefault(str(s[6]), (s[1], area, s[0]))

    ks2, raw2 = {}, {}
    for r in rows(os.path.join(raw, "ks2_school_performance_2025-26_revised.csv")):
        if r["time_period"] == PERIOD and r["breakdown_topic"] == "All pupils" and r["breakdown"] == "Total" and r["subject"] == "Reading, writing and maths":
            assert r["school_urn"] not in raw2, "duplicate KS2 row " + r["school_urn"]
            raw2[r["school_urn"]] = r["expected_standard_pupil_percent"]; ks2[r["school_urn"]] = num(r["expected_standard_pupil_percent"])
    cohort, succ, info = {}, {}, {}
    for r in rows(os.path.join(raw, "ks2_school_information_2025-26_revised.csv")):
        if r["time_period"] != PERIOD: continue
        cohort[r["school_urn"]] = num(r["published_eligible_pupil_number"]); info[r["school_urn"]] = r
        if r["urn_ac"] not in ("", "0", "z"): succ.setdefault(r["urn_ac"], []).append(r["school_urn"])
    ks4, raw4 = {}, {}
    for r in rows(os.path.join(raw, "ks4_institution_performance_2025-26_provisional.csv")):
        if r["time_period"] == PERIOD and r["breakdown_topic"] == "Total" and r["breakdown"] == "Total":
            assert r["school_urn"] not in ks4, "duplicate KS4 row " + r["school_urn"]
            raw4[r["school_urn"]] = r["attainment8_average"]
            ks4[r["school_urn"]] = [num(r["attainment8_average"]), num(r["engmath_95_percent"]), num(r["progress8_average"]), num(r["pupil_count"])]

    eng = {}
    for r in rows(os.path.join(raw, "ks2_national_by_school_characteristics.csv")):
        if (r["time_period"] == PERIOD and r["geographic_level"] == "National" and r["subject"] == "Reading, writing and maths" and r["establishment_type_group"] == "State funded mainstream schools"
                and all(r[k] == "Total" for k in ("sex", "school_cohort_size", "education_phase", "school_religious_character"))):
            assert "ks2" not in eng; eng["ks2"] = num(r["expected_standard_pupil_percent"])
    for r in rows(os.path.join(raw, "ks4_national_la_summary.csv")):
        if r["time_period"] == PERIOD and r["geographic_level"] == "National" and r["breakdown"] == "Total" and r["establishment_type_group"] == "All state-funded":
            assert "a8" not in eng; eng.update(a8=num(r["attainment8_average"]), em5=num(r["engmath_95_percent"]), p8=num(r["progress8_average"]))
    assert set(eng) == {"ks2", "a8", "em5", "p8"} and None not in (eng["ks2"], eng["a8"], eng["em5"]), eng

    schools, tally, linked = {}, {}, 0
    def count(area, ph, why): tally[(area, ph, why)] = tally.get((area, ph, why), 0) + 1
    for urn, (ph, area, name) in phase.items():
        if ph == "P":
            src = urn
            if ks2.get(urn) is None and len(succ.get(urn, [])) == 1 and ks2.get(succ[urn][0]) is not None: src = succ[urn][0]; linked += 1
            if src in ks2 or src in cohort:
                schools[urn] = ["P", ks2.get(src), cohort.get(src)]
            if ks2.get(src) is not None: why = "figure" + (" (via urn_ac predecessor)" if src != urn else "")
            elif raw2.get(src) == "c": why = "miss: suppressed, 5 pupils or fewer"
            elif src in info: why = "miss: listed but no key stage 2 pupils, age range " + info[src]["agerange"]
            elif urn in ks4: why = "miss: no key stage 2 row, but has a key stage 4 row"
            else: why = "miss: URN not in the key stage 2 files" + ("; name says infant/first/lower/nursery" if re.search(r"infant|first|lower|nursery|pre-prep", name, re.I) else "")
        else:
            if urn in ks4: schools[urn] = ["S"] + ks4[urn]
            if urn in ks4 and ks4[urn][0] is not None: why = "figure"
            elif raw4.get(urn) == "c": why = "miss: suppressed, 5 pupils or fewer"
            elif urn in ks4: why = "miss: listed but no result (z)"
            elif urn in ks2 or urn in cohort: why = "miss: no key stage 4 row, but has a key stage 2 row"
            else: why = "miss: URN not in the key stage 4 file"
        count(area, ph, why)
    with open(out, "w", encoding="utf-8") as f:
        # A published 0% for a school with pupils is left blank: in both cases seen (URNs 142263, 145772) another subject is high, so it is a recording problem, not a result.
        for u, v in schools.items():
            if v[0] == "P" and v[1] == 0: print("published 0% left blank:", u); v[1] = None
        json.dump({"year": YEAR, "published": PUBLISHED, "england": eng, "schools": dict(sorted(schools.items()))}, f, separators=(",", ":"), ensure_ascii=False)
    for k in sorted(tally): print(*k, tally[k], sep=" | ")
    print("england", eng, "| schools written", len(schools), "| linked through urn_ac", linked, "| bytes", os.path.getsize(out))

if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if len(sys.argv) < 2: sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(root, "index.html"), sys.argv[3] if len(sys.argv) > 3 else os.path.join(root, "data", "school_results.json"))
