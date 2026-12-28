# Environment and crime per area -> /home/claude/data/env.json ; hex points for the pin -> env_hex (in points)
import csv,json,math,re,collections,warnings,sys
warnings.filterwarnings('ignore')
import numpy as np, openpyxl, shapefile
from shapely.geometry import shape,Point
from shapely import prepared
from pyproj import Transformer
RAW='/home/claude/data/raw/'
csv.field_size_limit(10**9)
A=json.load(open('/home/claude/london-housing-map/areas.json'))
def poly(a):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    return unary_union([Polygon(p[0],p[1:]) for p in a['geom']]).buffer(0)
areas=[('b:'+b['name'],poly(b)) for b in A['boroughs']]+[('d:'+d['id'],poly(d)) for d in A['districts']]
prep=[(k,g,prepared.prep(g),g.bounds) for k,g in areas]
def inside(lo,la):
    p=Point(lo,la); return [k for k,g,pg,(x0,y0,x1,y1) in prep if x0<=lo<=x1 and y0<=la<=y1 and pg.contains(p)]
# ---- LGIF hexes
COLS=[('flood','so4_n_floodzones_txt'),('surf','so4_n_lsws_txt'),('pm','so7_pm25_txt'),('road','so8_n_road_resi_txt'),('rail','so8_n_rail_resi_txt')]
LV={'Low need':0,'Medium need':1,'High need':2}
R=6378137.0
hexes=[]; agg=collections.defaultdict(lambda:{k:[0,0,0] for k,_ in COLS})
for x in csv.DictReader(open(RAW+'lgif_hex.csv',encoding='utf-8-sig')):
    pts=re.findall(r'(-?[\d.]+) (-?[\d.]+)',x['geom_3857']); 
    mx=sum(float(p[0]) for p in pts)/len(pts); my=sum(float(p[1]) for p in pts)/len(pts)
    lo=math.degrees(mx/R); la=math.degrees(2*math.atan(math.exp(my/R))-math.pi/2)
    v=[LV.get(x[c],0) for _,c in COLS]
    hexes.append([round(la,4),round(lo,4)]+v)
    for k in inside(lo,la):
        for (n,_),val in zip(COLS,v): agg[k][n][val]+=1
env={}
for k,_ in areas:
    a=agg.get(k); 
    if not a: env[k]={}; continue
    tot=sum(a['flood'])
    env[k]={n:[round(100*a[n][1]/tot),round(100*a[n][2]/tot)] for n,_ in COLS}   # % of area medium, % high
# ---- crime: last 12 months in file, LSOA centroid -> area, per 1,000 residents (mid-2014 pop), relative to London
pop={}
ws=openpyxl.load_workbook(RAW+'lsoa_pop.xlsx',read_only=True)['LSOA11']
for row in ws.iter_rows(min_row=2,values_only=True):
    if row[0]: pop[row[0]]=row[6]
tr=Transformer.from_crs(27700,4326,always_xy=True)
sf=shapefile.Reader(RAW+'statistical-gis-boundaries-london/ESRI/LSOA_2011_London_gen_MHW')
fi=[f[0] for f in sf.fields[1:]].index('LSOA11CD'); where={}
for sr in sf.iterShapeRecords():
    c=shape(sr.shape.__geo_interface__).representative_point(); lo,la=tr.transform(c.x,c.y); where[sr.record[fi]]=inside(lo,la)
rd=csv.reader(open(RAW+'crime_lsoa.csv',encoding='utf-8-sig')); h=next(rd); months=h[5:]; last=months[-12:]; i0=len(h)-12
tot=collections.Counter(); burg=collections.Counter(); seen=set()
for r in rd:
    n=sum(int(v or 0) for v in r[i0:]); tot[r[0]]+=n; seen.add(r[0])
    if r[4].upper().startswith('RES BURGLARY OF A HOME') or 'BURGLARY - RESIDENTIAL' in r[4].upper() or r[4].upper()=='BURGLARY IN A DWELLING': burg[r[0]]+=n
matched=[l for l in seen if l in pop and l in where]
print('crime lsoas',len(seen),'matched',len(matched),'months',last[0],last[-1],file=sys.stderr)
LP=sum(pop[l] for l in matched); LT=sum(tot[l] for l in matched); LB=sum(burg[l] for l in matched)
ac=collections.defaultdict(lambda:[0,0,0])
for l in matched:
    for k in where[l]: ac[k][0]+=pop[l]; ac[k][1]+=tot[l]; ac[k][2]+=burg[l]
for k,_ in areas:
    p,t,b=ac.get(k,[0,0,0])
    if p>=3000: env[k]['crime']=[round((t/p)/(LT/LP),2),round((b/p)/(LB/LP),2),round(1000*t/p)]
env['_meta']={'crime_months':[last[0],last[-1]],'london_rate':round(1000*LT/LP),'burg_total':LB}
json.dump(env,open('/home/claude/data/env.json','w')); json.dump(hexes,open('/home/claude/data/env_hex.json','w'),separators=(',',':'))
print(env['d:SE15'],env['b:Westminster'],env['b:Bromley'],env['_meta'],len(hexes),file=sys.stderr)
