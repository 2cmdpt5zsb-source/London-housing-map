"""Sold-price figures for a set of areas, from HM Land Registry Price Paid Data.

The method reproduces the figures already in the London map: standard-price sales (category A) of
existing homes only, years running October to September, medians with the middle-half range, and
nothing shown for fewer than 10 sales. validate() checks this against the London figures in index.html.
"""
import collections, statistics

LATEST = 2026           # the latest year is the year to 30 September 2026
YEARS = range(2016, LATEST)
MIN = 10
# Like-for-like change: each property type's change in median, weighted by its sales in both years. A type counts only
# with 20 or more sales in each year, and no figure is given unless those types cover 60% of sales.
LFL_MIN, LFL_COVER = 20, 0.6

def year_of(date):      # "2025-10-03" belongs to the year to September 2026
    y, m = int(date[:4]), int(date[5:7])
    return y + 1 if m >= 10 else y

def rnd(x): return int(x)
def med(v): return rnd(statistics.median(v)) if len(v) >= MIN else None
def quart(v):
    if len(v) < MIN: return [None, None]
    q = statistics.quantiles(v, n=4, method="exclusive"); return [rnd(q[0]), rnd(q[2])]
def four(v): return [med(v), len(v), *quart(v)]

def area_stats(rows):
    """rows: (price, date, postcode, type, tenure) for one area, already limited to category A resales."""
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for p, d, pc, t, ten in rows:
        y = year_of(d)
        by[y]["A"].append(p); by[y][t].append(p)
    now = by[LATEST]
    out = {k: four(now[k]) for k in "ADSTF"}
    # Leasehold and freehold, for flats and for houses: [% leasehold, leasehold median, n, freehold median, n]
    ten = {}
    for g, types in (("F", "F"), ("H", "DST")):
        l = [p for p, d, pc, t, tn in rows if year_of(d) == LATEST and t in types and tn == "L"]
        f = [p for p, d, pc, t, tn in rows if year_of(d) == LATEST and t in types and tn == "F"]
        if len(l) + len(f) >= MIN: ten[g] = [round(100 * len(l) / (len(l) + len(f))), med(l), len(l), med(f), len(f)]
    out["ten"] = ten
    # Postcode sectors: [median, n, q1, q3, flat median, house median]
    sec = collections.defaultdict(list)
    for p, d, pc, t, tn in rows:
        if year_of(d) == LATEST: sec[pc[:-2]].append((p, t))
    out["sec"] = {k: [*four([p for p, t in v]), med([p for p, t in v if t == "F"]), med([p for p, t in v if t in "DST"])]
                  for k, v in sorted(sec.items()) if len(v) >= MIN}
    # History: [like-for-like change to the latest year, then medians for all, flats, terraced, semis, detached]
    h = {}
    for y in YEARS:
        then = by[y]; num = den = total = 0
        for t in "FTSD":
            w = len(now[t]) + len(then[t]); total += w
            if len(now[t]) >= LFL_MIN and len(then[t]) >= LFL_MIN:
                num += (statistics.median(now[t]) / statistics.median(then[t]) - 1) * 100 * w; den += w
        lfl = round(num / den, 1) if den and den / total >= LFL_COVER else None
        h[str(y)] = [lfl, med(then["A"]), med(then["F"]), med(then["T"]), med(then["S"]), med(then["D"])]
    return out, h
