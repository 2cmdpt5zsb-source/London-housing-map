import json,urllib.request,time,sys
B=['Barking and Dagenham','Barnet','Bexley','Brent','Bromley','Camden','City of London Corporation','Croydon','Ealing','Enfield','Greenwich','Hackney','Hammersmith and Fulham','Haringey','Harrow','Havering','Hillingdon','Hounslow','Islington','Kensington and Chelsea','Kingston-Upon-Thames','Lambeth','Lewisham','Merton','Newham','Redbridge','Richmond-Upon-Thames','Southwark','Sutton','Tower Hamlets','Waltham Forest','Wandsworth','Westminster']
names={a['Name']:a['LocalAuthorityId'] for a in json.load(open('fsa_auth.json'))['authorities']}
out=[]
for b in B:
    for bt in (7840,4613):
        u=f"https://api.ratings.food.gov.uk/Establishments?businessTypeId={bt}&localAuthorityId={names[b]}&pageSize=5000"
        j={'establishments':[]}
        for t in range(3):
            try:
                j=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={'x-api-version':'2','accept':'application/json'}),timeout=90)); break
            except Exception as e: print('retry',b,e,file=sys.stderr); time.sleep(3)
        es=j['establishments']; print(b,bt,len(es),file=sys.stderr)
        for e in es:
            out.append(dict(n=e['BusinessName'],la=e['geocode']['latitude'],lo=e['geocode']['longitude'],pc=e.get('PostCode'),b=b,bt=bt))
json.dump(out,open('/home/claude/data/supermarkets_raw.json','w'))
print(len(out),file=sys.stderr)
