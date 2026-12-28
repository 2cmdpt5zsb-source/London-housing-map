import json,urllib.request,urllib.error,time,sys,concurrent.futures,os,threading
HUBS={'stratford':(51.5416,-0.0034),'paddington':(51.5154,-0.1755),'liverpool':(51.5178,-0.0823),'londonbridge':(51.5052,-0.0864),'bank':(51.5133,-0.0886),'canary':(51.5036,-0.0196),'oxford':(51.5152,-0.1419),'kingsx':(51.5308,-0.1238),'victoria':(51.4965,-0.1447),'waterloo':(51.5033,-0.1145)}
a=json.load(open('/home/claude/london-housing-map/areas.json'))
OUT='/home/claude/data/commute.json'
res=json.load(open(OUT)) if os.path.exists(OUT) else {}
jobs=[(d['id'],h+sfx,d['c'],HUBS[h]) for sfx in ('','@off') for d in a['districts'] for h in HUBS if f"{d['id']}|{h}{sfx}" not in res]
lock=threading.Lock(); pause=[0]
def go(j):
    k,h,(la,lo),(hla,hlo)=j
    tm='1300' if h.endswith('@off') else '0845'
    u=f"https://api.tfl.gov.uk/Journey/JourneyResults/{la},{lo}/to/{hla},{hlo}?date=20270112&time={tm}&timeIs=Arriving&mode=tube,dlr,overground,elizabeth-line,national-rail,bus,tram,walking"
    v=None
    for t in range(6):
        while time.time()<pause[0]: time.sleep(1)
        try:
            d=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'curl/8.5.0','Accept':'application/json'}),timeout=40)); v=min(x['duration'] for x in d['journeys']); break
        except urllib.error.HTTPError as e:
            if e.code==429: pause[0]=time.time()+20; continue
            v=None; 
            if e.code in(300,404): break
            time.sleep(2)
        except Exception as e: v=None; time.sleep(2)
    with lock:
        res[f"{k}|{h}"]=v
        if len(res)%50==0: json.dump(res,open(OUT,'w')); print(len(res),time.strftime('%H:%M:%S'),flush=True)
with concurrent.futures.ThreadPoolExecutor(6) as ex: list(ex.map(go,jobs))
json.dump(res,open(OUT,'w')); print('DONE',len(res),sum(v is None for v in res.values()),flush=True)
