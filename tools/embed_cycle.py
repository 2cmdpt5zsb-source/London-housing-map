"""Put the cycling times from cycle.py into the page. Usage: python3 embed_cycle.py <cycle.json> <index.html>"""
import json, sys
t = json.load(open(sys.argv[1])); s = open(sys.argv[2], encoding="utf-8").read()
legs = [x for v in t.values() for x in v.values() if x]; speeds = sorted(x[1] / x[0] * 60 for x in legs if x[0])
print("areas", len(t), "| routes", len(legs), "| missing", sum(1 for v in t.values() for x in v.values() if not x), "| speed km/h: slowest", round(speeds[0], 1), "median", round(speeds[len(speeds) // 2], 1), "fastest", round(speeds[-1], 1))
tag = "<script>window.LHM_CYCLE="; blob = tag + json.dumps(t, separators=(",", ":")) + ";</script>\n"
if tag in s: a = s.index(tag); s = s[:a] + blob + s[s.index("</script>\n", a) + 10:]
else: a = s.index("<script>window.LHM_AREAS="); s = s[:a] + blob + s[a:]
open(sys.argv[2], "w", encoding="utf-8").write(s); print("written", len(blob))
