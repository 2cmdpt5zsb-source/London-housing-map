import json,re,collections,sys
d=json.load(open('/home/claude/data/supermarkets_raw.json'))
BR=[(r'tesco','Tesco'),(r'sainsbury','Sainsbury\'s'),(r'\basda\b','Asda'),(r'morrisons?\b','Morrisons'),(r'\baldi\b','Aldi'),(r'\blidl\b','Lidl'),(r'waitrose','Waitrose'),(r'marks (and|&) spencer|\bm ?& ?s\b','M&S'),(r'co-?op(erative)?\b','Co-op'),(r'iceland|food warehouse','Iceland'),(r'whole foods market','Whole Foods'),(r'farmfoods','Farmfoods'),(r'budgens','Budgens'),(r'amazon fresh','Amazon Fresh'),(r'costco','Costco')]
BAD=r'cafe|café|caf\b|petrol|filling|pharmacy|optic|bank|travel|funeral|coffee|staff|canteen|restaurant|kitchen|bakery counter|pizza|sushi|click|distribution|depot|head office|mobile|florist|post office|insurance|childcare|nursery|academy|school'
out=[];seen=set();c=collections.Counter()
for x in d:
    br=next((n for r,n in BR if re.search(r,x['n'],re.I)),None)
    if not br or re.search(BAD,x['n'],re.I): continue
    k=(br,(x['pc'] or '').replace(' ','') or (x['la'],x['lo']))
    if k in seen: continue
    seen.add(k); c[br]+=1
    out.append(dict(n=x['n'].strip(),br=br,pc=x['pc'] or '',la=float(x['la']) if x['la'] else None,lo=float(x['lo']) if x['lo'] else None))
print(len(out),c,sum(1 for x in out if x['la'] is None),file=sys.stderr)
json.dump(out,open('/home/claude/data/sup_raw.json','w'))
