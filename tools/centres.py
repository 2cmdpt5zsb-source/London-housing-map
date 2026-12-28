"""Centre of where homes sold in each commuter district (median position of up to 200 sold postcodes) and its main council, from Postcodes.io.
Usage: python3 centres.py <work dir>"""
import csv,json,random,subprocess,statistics,collections,sys
from commuter_towns import TOWNS
D={d:t for t,ds in TOWNS.items() for d in ds.split()}
pcs=collections.defaultdict(set)
for y in (2025,2026):
    for r in csv.reader(open(f"{sys.argv[1]}/pp/pp-{y}.csv")):
        oc=r[2].split(" ")[0]
        if oc in D and "2025-10-01"<=r[1]<="2026-09-30": pcs[oc].add(r[2])
random.seed(1); out={}
for oc in D:
    s=sorted(pcs[oc]); s=random.sample(s,min(200,len(s))); pts=[]
    for i in range(0,len(s),100):
        r=subprocess.run(["curl","-sS","-m","60","-H","Content-Type: application/json","-d",json.dumps({"postcodes":s[i:i+100]}),"https://api.postcodes.io/postcodes?filter=postcode,latitude,longitude,admin_district"],capture_output=True,text=True)
        for x in json.loads(r.stdout)["result"]:
            if x["result"] and x["result"]["latitude"]: pts.append((x["result"]["latitude"],x["result"]["longitude"],x["result"]["admin_district"]))
    la=collections.Counter(p[2] for p in pts).most_common(1)[0][0]
    out[oc]={"town":D[oc],"c":[round(statistics.median(p[0] for p in pts),4),round(statistics.median(p[1] for p in pts),4)],"n":len(pts),"la":la}
json.dump(out,open(f"{sys.argv[1]}/work/centres.json","w"))
print(len(out), out["GU32"], out["RG1"], min(v["n"] for v in out.values()))
