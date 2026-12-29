import json,sys,urllib.request,time
src,dst=sys.argv[1],sys.argv[2]
d=json.load(open(src)); pcs=sorted(set(x['pc'] for x in d)); res={}
for i in range(0,len(pcs),100):
    body=json.dumps({'postcodes':pcs[i:i+100]}).encode()
    for attempt in range(3):
        try:
            req=urllib.request.Request('https://api.postcodes.io/postcodes?filter=postcode,latitude,longitude',data=body,headers={'Content-Type':'application/json'})
            j=json.load(urllib.request.urlopen(req,timeout=40)); break
        except Exception as e: print('retry',e,file=sys.stderr); time.sleep(3)
    for q in j['result']:
        if q['result'] and q['result']['latitude']: res[q['query']]=(q['result']['latitude'],q['result']['longitude'])
out=[]
for x in d:
    if x['pc'] in res: x['la'],x['lo']=res[x['pc']]; out.append(x)
print(len(d),len(out),file=sys.stderr); json.dump(out,open(dst,'w'))
