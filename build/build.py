import json,csv,glob,re,math,collections,statistics,warnings,sys
warnings.filterwarnings('ignore')
import numpy as np, openpyxl
from shapely.geometry import shape,mapping,Point
from shapely.ops import unary_union
from shapely import prepared
from scipy.spatial import cKDTree
RAW='/home/claude/data/raw/'; D='/home/claude/data/'
KX=111320*math.cos(math.radians(51.5)); KY=111200
def xy(lon,lat): return ((lon+0.1)*KX,(lat-51.5)*KY)

# ---- geometry
bor=[]
for f in json.load(open(RAW+'boroughs.geojson'))['features']:
    bor.append(dict(name=f['properties']['name'],g=shape(f['geometry']).buffer(0)))
london=unary_union([b['g'] for b in bor])
dist=[]
for fn in sorted(glob.glob(RAW+'pc_*.geojson')):
    for f in json.load(open(fn))['features']:
        g=shape(f['geometry']).buffer(0)
        if g.is_empty: continue
        inside=g.intersection(london).area/g.area
        if inside<0.5: continue
        ov=max(bor,key=lambda b:b['g'].intersection(g).area)
        dist.append(dict(id=f['properties']['name'],g=g,b=ov['name'],inside=round(inside,2)))
print('districts',len(dist),file=sys.stderr)

# ---- prices: one window per year, each the 12 months to 30 September
YEARS=list(range(2016,2027)); LATEST=2026
sales=collections.defaultdict(lambda:collections.defaultdict(list))  # area -> (year,type) -> prices
for y in range(2015,2027):
    for r in csv.reader(open(RAW+f'pp_{y}.csv')):
        price,date,pc,typ,new,ten,la,county,cat=r
        if cat!='A' or typ not in 'DSTF' or new!='N': continue
        yr=int(date[:4])+(1 if date[5:7]>='10' else 0)
        if yr<YEARS[0] or yr>LATEST: continue
        d=pc.split(' ')[0]; v=int(price)
        sales[d][(yr,typ)].append(v); sales[d][(yr,'A')].append(v)
        if yr==LATEST:
            grp='F' if typ=='F' else 'H'; sales[d][('ten',grp,ten)].append(v)
            sec=pc[:-2]; sales[d][('sec',sec)].append(v); sales[d][('sec'+grp,sec)].append(v)
        if county=='GREATER LONDON':
            k='B:'+la.replace('CITY OF WESTMINSTER','WESTMINSTER')
            sales[k][(yr,typ)].append(v); sales[k][(yr,'A')].append(v)
            if yr==LATEST: sales[k][('ten','F' if typ=='F' else 'H',ten)].append(v)
def med(v): return int(statistics.median(v)) if len(v)>=10 else None
def price_stats(d):
    s=sales.get(d,{})
    def q(v,i): return int(statistics.quantiles(v,n=4)[i]) if len(v)>=10 else None
    now={t:[med(s.get((LATEST,t),[])),len(s.get((LATEST,t),[])),q(s.get((LATEST,t),[]),0),q(s.get((LATEST,t),[]),2)] for t in 'ADSTF'}
    ten={}
    for g in 'FH':
        L,Fh=s.get(('ten',g,'L'),[]),s.get(('ten',g,'F'),[])
        if len(L)+len(Fh)>=10: ten[g]=[round(100*len(L)/(len(L)+len(Fh))),med(L),len(L),med(Fh),len(Fh)]
    secs={k[1]:[med(v),len(v),q(v,0),q(v,2),med(s.get(('secF',k[1]),[])),med(s.get(('secH',k[1]),[]))] for k,v in s.items() if k[0]=='sec' and len(v)>=10}
    now['ten']=ten; now['sec']=dict(sorted(secs.items()))
    h={}
    for y in YEARS[:-1]:
        num=den=0
        for t in 'DSTF':
            a,b=s.get((y,t),[]),s.get((LATEST,t),[])
            if len(a)>=20 and len(b)>=20:
                w=len(a)+len(b); num+=w*(statistics.median(b)/statistics.median(a)-1); den+=w
        tot=sum(len(s.get((q,t),[])) for q in (y,LATEST) for t in 'DSTF')
        chg=round(100*num/den,1) if den and den/tot>=0.6 else None
        h[str(y)]=[chg]+[med(s.get((y,t),[])) for t in 'AFTSD']
    return now,h
# ---- rents
wb=openpyxl.load_workbook(RAW+'rents.xlsx',read_only=True)
BED={'Room':'room','Studio':'studio','One Bedroom':'1','Two Bedrooms':'2','Three Bedrooms':'3','Four or More Bedrooms':'4','All categories':'all'}
rents=collections.defaultdict(dict); seen=set()
for row in wb['3'].iter_rows(min_row=4,values_only=True):
    if not row[0]: continue
    seen.add(row[1])
    k=BED.get(str(row[1]).strip())
    if k and isinstance(row[5],(int,float)): rents[row[0].strip()][k]=[int(row[5]),row[2] if isinstance(row[2],(int,float)) else None]
brents=collections.defaultdict(dict)
for row in wb['2'].iter_rows(min_row=4,values_only=True):
    if not row[0]: continue
    k=BED.get(str(row[1]).strip())
    if k and isinstance(row[5],(int,float)): brents[row[0].strip()][k]=[int(row[5]),row[2] if isinstance(row[2],(int,float)) else None]
print('rent cats',seen,len(rents),file=sys.stderr)

# ---- points
minx,miny,maxx,maxy=london.buffer(0.03).bounds
def inbox(lo,la): return minx<=lo<=maxx and miny<=la<=maxy
stations={}
for s in json.load(open(RAW+'tfl_stations.json'))['stopPoints']:
    if s['stopType'] in('NaptanMetroStation','NaptanRailStation') and inbox(s['lon'],s['lat']):
        nm=re.sub(r'\s+(Underground Station|Rail Station|DLR Station|Station)$','',s['commonName']).strip()
        modes=[m for m in s['modes'] if m!='bus']
        key=None
        for k,v in stations.items():   # merge co-located entries of the same name
            if v['n']==nm and abs(v['la']-s['lat'])<0.004 and abs(v['lo']-s['lon'])<0.006: key=k;break
        if key: stations[key]['m']=sorted(set(stations[key]['m'])|set(modes))
        else: stations[s['naptanId']]=dict(n=nm,la=s['lat'],lo=s['lon'],m=sorted(modes))
stations=[s for s in stations.values() if s['m']]
bus=[]
for r in csv.DictReader(open(RAW+'naptan490.csv',encoding='utf-8-sig')):
    if r['StopType']=='BCT' and r['Status']=='active' and r['Longitude']:
        lo,la=float(r['Longitude']),float(r['Latitude'])
        if inbox(lo,la): bus.append((la,lo))
sch=[x for x in json.load(open(D+'schools_geo.json')) if inbox(x['lo'],x['la'])]
nur=[x for x in json.load(open(D+'nurs_geo.json')) if inbox(x['lo'],x['la']) and x['sub']!='Out-of-school day care']
nur+= [x for x in sch if x['ph']=='N']
sup=[x for x in json.load(open(D+'sup_geo.json')) if inbox(x['lo'],x['la'])]
pri=[x for x in sch if x['ph']=='P']; sec=[x for x in sch if x['ph']=='S']
print('stations',len(stations),'bus',len(bus),'pri',len(pri),'sec',len(sec),'nur',len(nur),file=sys.stderr)
def tree(pts): return cKDTree(np.array([xy(lo,la) for la,lo in pts])) if pts else None
sets={'st':[(s['la'],s['lo']) for s in stations],'bus':bus,'sup':[(x['la'],x['lo']) for x in sup],
 'pri':[(x['la'],x['lo']) for x in pri],'priG':[(x['la'],x['lo']) for x in pri if x['t']>=3],'priO':[(x['la'],x['lo']) for x in pri if x['t']>=4],
 'sec':[(x['la'],x['lo']) for x in sec],'secG':[(x['la'],x['lo']) for x in sec if x['t']>=3],'secO':[(x['la'],x['lo']) for x in sec if x['t']>=4],
 'nur':[(x['la'],x['lo']) for x in nur],'nurG':[(x['la'],x['lo']) for x in nur if x['t']>=3],'nurO':[(x['la'],x['lo']) for x in nur if x['t']>=4]}
trees={k:tree(v) for k,v in sets.items()}
# ---- parks: ONS average distance to nearest park, public garden or playing field, by 2011 LSOA
import shapefile
from pyproj import Transformer
tr=Transformer.from_crs(27700,4326,always_xy=True)
gs={}
ws=openpyxl.load_workbook(RAW+'greenspace.xlsx',read_only=True)['LSOA Parks and Playing Fields']
for row in ws.iter_rows(min_row=2,values_only=True):
    if row[2]=='E12000007':
        try: gs[row[8]]=(float(row[12]),float(row[14]))
        except (TypeError,ValueError): pass
sf=shapefile.Reader(RAW+'statistical-gis-boundaries-london/ESRI/LSOA_2011_London_gen_MHW')
fi=[f[0] for f in sf.fields[1:]].index('LSOA11CD'); parks=[]
for sr in sf.iterShapeRecords():
    code=sr.record[fi]
    if code in gs:
        c=shape(sr.shape.__geo_interface__).representative_point(); lo,la=tr.transform(c.x,c.y)
        parks.append((la,lo,gs[code][0],gs[code][1]))
print('park lsoas',len(parks),file=sys.stderr)
ptree=cKDTree(np.array([xy(lo,la) for la,lo,_,_ in parks])); pval=np.array([p[2] for p in parks])
def amen(g):
    pg=prepared.prep(g); x0,y0,x1,y1=g.bounds; step=0.0018 if g.area<0.004 else 0.0036
    pts=[]
    la=y0
    while la<=y1:
        lo=x0
        while lo<=x1:
            if pg.contains(Point(lo,la)): pts.append(xy(lo,la))
            lo+=step*1.6
        la+=step
    if len(pts)<5: c=g.representative_point(); pts=[xy(c.x,c.y)]
    A=np.array(pts); out={}
    for k,t in trees.items():
        d,_=t.query(A); out[k]=int(round(float(np.median(d))/10)*10)
    ins=[p[2] for p in parks if pg.contains(Point(p[1],p[0]))]
    if not ins: _,i=ptree.query(A); ins=list(pval[np.atleast_1d(i)])
    out['park']=int(round(float(np.median(ins))/10)*10)
    cnt={k:sum(1 for la,lo in sets[k] if pg.contains(Point(lo,la))) for k in ('st','bus','sup','pri','sec','nur')}
    return out,cnt

def geom(g,tol):
    s=g.simplify(tol,preserve_topology=True)
    polys=[s] if s.geom_type=='Polygon' else list(s.geoms)
    out=[]
    for p in polys:
        if p.area<2e-7: continue
        out.append([[ [round(x,4),round(y,4)] for x,y in p.exterior.coords]]+[[[round(x,4),round(y,4)] for x,y in r.coords] for r in p.interiors if abs(shape({'type':'Polygon','coordinates':[list(r.coords)]}).area)>1e-6])
    return out

import os
TT=json.load(open(D+'commute.json')) if os.path.exists(D+'commute.json') else {}
ENV=json.load(open(D+'env.json')); SQM=json.load(open(D+'sqm.json')); EN=json.load(open(D+'energy.json')); BT=json.load(open(D+'bedtype.json')); ZN=json.load(open(D+'zones.json'))
CT=json.load(open(D+'ctax.json'))
HUBK=[h+x for x in ('','@off') for h in ['bank','canary','oxford','kingsx','victoria','waterloo','stratford','paddington','liverpool','londonbridge']]
def tt_of(i): return {h:TT.get(f"{i}|{h}") for h in HUBK}
areas={'boroughs':[],'districts':[]}
for b in bor:
    a,c=amen(b['g']); cp=b['g'].representative_point(); now,h=price_stats('B:'+b['name'].upper())
    areas['boroughs'].append(dict(name=b['name'],geom=geom(b['g'],0.0006),am=a,ct=c,c=[round(cp.y,4),round(cp.x,4)],km2=round(b['g'].area*KX*KY/1e6,1),now=now,h=h,rent=brents.get(b['name'],{}),tax=CT.get(b['name']),env=ENV.get('b:'+b['name'],{}),sqm=SQM.get('b:'+b['name']),en=EN.get('b:'+b['name']),bt=BT.get('b:'+b['name'])))
for d in sorted(dist,key=lambda d:(re.match(r'[A-Z]+',d['id']).group(0),int(re.search(r'\d+',d['id']).group(0)))):
    a,c=amen(d['g']); now,h=price_stats(d['id']); cp=d['g'].representative_point()
    areas['districts'].append(dict(id=d['id'],b=d['b'],inside=d['inside'],geom=geom(d['g'],0.0003),now=now,h=h,tt=tt_of(d['id']),env=ENV.get('d:'+d['id'],{}),sqm=SQM.get('d:'+d['id']),en=EN.get('d:'+d['id']),bt=BT.get('d:'+d['id']),zone=ZN.get(d['id']),rent=rents.get(d['id'],{}),am=a,ct=c,c=[round(cp.y,4),round(cp.x,4)],km2=round(d['g'].area*KX*KY/1e6,1)))
for b in areas['boroughs']:   # a borough's journey time is the middle value of its districts'
    ds=[d for d in areas['districts'] if d['b']==b['name']]
    b['zone']=int(statistics.median(d['zone'] for d in ds)) if ds else None
    b['tt']={h:(int(statistics.median(v)) if (v:=[d['tt'][h] for d in ds if d['tt'][h] is not None]) else None) for h in HUBK}
areas['meta']=dict(built='2026-12-28',crime=ENV['_meta'],london_crime=ENV['_meta']['london_rate'])
json.dump(areas,open('/home/claude/london-housing-map/areas.json','w'),separators=(',',':'))
r5=lambda v:round(v,5)
pts=dict(
 stations=[[s['n'],r5(s['la']),r5(s['lo']),s['m']] for s in stations],
 schools=[[x['n'],x['ph'],x['t'],x['l'],r5(x['la']),r5(x['lo']),x['urn']] for x in pri+sec],
 nurseries=[[x['n'],x['t'],x['l'],r5(x['la']),r5(x['lo']),x['urn'],0 if 'sub' in x else 1] for x in nur],
 bus=[v for la,lo in bus for v in (r5(la),r5(lo))],
 supermarkets=[[x['n'].title() if x['n'].isupper() or x['n'].islower() else x['n'],r5(x['la']),r5(x['lo']),x['br']] for x in sup],
 hex=json.load(open(D+'env_hex.json')),
 parks=[[round(la,4),round(lo,4),int(round(d)),round(n,1)] for la,lo,d,n in parks])
json.dump(pts,open('/home/claude/london-housing-map/points.json','w'),separators=(',',':'),ensure_ascii=False)
