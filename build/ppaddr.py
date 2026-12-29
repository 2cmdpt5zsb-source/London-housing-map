import sys,csv,re
AREAS=set("E EC N NW SE SW W WC BR CR DA EN HA IG KT RM SM TW UB WD TN".split())
w=csv.writer(sys.stdout)
for r in csv.reader(sys.stdin):
    pc=r[3]; m=re.match(r'[A-Z]+',pc)
    if m and m.group(0) in AREAS and r[14]=='A' and r[4] in 'DSTF' and r[2]>='2025-10-01':
        w.writerow([r[1],r[2][:10],pc,r[4],r[5],r[7],r[8],r[9],r[6]])
