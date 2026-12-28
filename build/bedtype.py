import zipfile,csv,io,json,statistics,collections,re
A=json.load(open('/home/claude/london-housing-map/areas.json'))
BN=[b['name'] for b in A['boroughs']]; DID={d['id'] for d in A['districts']}
z=zipfile.ZipFile('/home/claude/data/raw/hpm_2024.zip')
names={n.split('/')[1].replace('_link_26122024.csv','').replace('_',' ').lower():n for n in z.namelist() if n.endswith('.csv')}
acc=collections.defaultdict(list); miss=[]
for b in BN:
    k=b.lower()
    n=names.get(k) or names.get(k.replace(' and ',' & ')) or next((v for kk,v in names.items() if kk.startswith(k)),None)
    if not n: miss.append(b); continue
    for r in csv.DictReader(io.TextIOWrapper(z.open(n),encoding='utf-8',errors='replace')):
        if r['year'] not in ('2023','2024'): continue
        try: rooms=int(float(r['numberrooms'])); price=float(r['price']); ar=float(r['tfarea']); pp=float(r['priceper'])
        except: continue
        if rooms<1 or not(15<=ar<=600) or not(500<=pp<=50000): continue
        beds=str(min(max(rooms-1,1),4)); t=r['propertytype']
        if t not in 'DSTF': continue
        d=r['postcode'].split(' ')[0]
        for key in ('b:'+b,'d:'+d):
            acc[(key,t,beds)].append(price); acc[(key,'A',beds)].append(price)
print('missing',miss)
out=collections.defaultdict(dict); chk={}
for (key,t,beds),v in acc.items():
    if key.startswith('d:') and key[2:] not in DID: continue
    if t=='A': chk[(key,beds)]=[int(round(statistics.median(v),-3)),len(v)]; continue
    if len(v)>=10: out[key].setdefault(t,{})[beds]=[int(round(statistics.median(v),-3)),len(v)]
S=json.load(open('/home/claude/data/sqm.json')); same=diff=0; ex=[]
for (key,beds),v in chk.items():
    o=(S.get(key) or {}).get('beds',{}).get(beds)
    if o:
        if o==v: same+=1
        else:
            diff+=1
            if len(ex)<5: ex.append((key,beds,o,v))
print('reproduces existing bedroom figures: same',same,'diff',diff,ex)
json.dump(out,open('/home/claude/data/bedtype.json','w'))
cells=sum(len(b) for a in out.values() for b in a.values()); print('areas',len(out),'cells',cells, out.get('d:SE15'))
