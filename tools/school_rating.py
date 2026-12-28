"""One rating per state school from Ofsted's monthly "latest inspections" file, on the scale the map already uses for London:
4 top tier, 3 good or expected standard, 2 below that, 1 serious concern, 0 not yet inspected.
The most recent of three events decides: a report-card inspection (from November 2025), a graded inspection under the old
framework, or an ungraded visit. Written to reproduce the ratings already in the map; the agreement is printed by belt_places.py.
"""
import datetime
def date(v):
    try: return datetime.datetime.strptime(v, "%d/%m/%Y")
    except Exception: return None
AREAS = ["Inclusion", "Curriculum and teaching", "Achievement", "Attendance and behaviour", "Personal development and wellbeing", "Early years (where applicable)", "Post-16 provision (where applicable)", "Leadership and governance"]
TOP = ("Strong standard", "Exceptional")
def rate(r):
    ev = []
    d = date(r["Inspection start date"]); ct, ach = r["Curriculum and teaching"], r["Achievement"]
    if d and ct != "NULL":
        g = [r[a] for a in AREAS]
        if "Urgent improvement" in g or r["Safeguarding standards"] == "Not met": n = 1
        elif "Needs attention" in g: n = 2
        elif ct in TOP and ach in TOP: n = 4
        else: n = 3
        ev.append((d, n, f"Report card {d.year}: curriculum {ct.lower()}, achievement {ach.lower()}" + (", safeguarding not met" if r["Safeguarding standards"] == "Not met" else "")))
    d = date(r["Inspection start date of latest OEIF graded inspection"]); oe, qe = r["Latest OEIF overall effectiveness"], r["Latest OEIF quality of education"]
    if d and oe in "1234" and oe != "": ev.append((d, 5 - int(oe), ["Outstanding", "Good", "Requires improvement", "Inadequate"][int(oe) - 1] + f" ({d.year})"))
    elif d and qe in ("1", "2", "3", "4"): ev.append((d, 5 - int(qe), "Quality of education: " + ["outstanding", "good", "requires improvement", "inadequate"][int(qe) - 1] + f" ({d.year})"))
    d = date(r["Date of latest ungraded inspection"]); u = r["Ungraded inspection overall outcome"]
    if d and u != "NULL":
        n, t = (4, "Remains outstanding") if u.startswith("School remains Outstanding") else (3, "Remains good") if u.startswith("School remains Good") or u.startswith("Yes") else (2, u) if u == "Some aspects not as strong" else (3, u)
        keeps = u in ("Standards maintained", "Improved significantly") and any(e[2].split(" (")[0] in ("Outstanding", "Good") for e in ev)
        if not keeps: ev.append((d, n, f"{t} ({d.year})"))      # a visit that confirms an earlier Outstanding or Good leaves that grade showing
    if not ev: return 0, "Not yet inspected"
    _, n, t = max(ev); return n, t
