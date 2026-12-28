import pickle,csv,collections,statistics as st,sys
W='/tmp/claude-0/s/769155835320/scratchpad/epc/'
R=[r for r in pickle.load(open(W+'rows.pkl','rb')) if r[5]]
T3=collections.defaultdict(lambda: collections.Counter()); B=collections.defaultdict(lambda: collections.Counter())
for r in csv.DictReader(open(W+'rm003.csv')): T3[(r['GEOGRAPHY_NAME'],r['C2021_HHTENURE_5'])][{'1':'D','2':'S','3':'T','4':'F'}[r['C2021_ACCTYPE_6']]]+=int(r['OBS_VALUE'])
for r in csv.DictReader(open(W+'rm136.csv')): B[(r['GEOGRAPHY_NAME'],r['C2021_HHTENURE_5'])][int(r['C2021_BEDROOMS_5'])]+=int(r['OBS_VALUE'])
old=lambda r:min(max(r[5]-1,1),4)
def new(r):
    n,a=r[5],r[4]
    if r[1]=="F": return min(max(n-1,1),4)
    if n<=2: return 1
    if n==3: return 2
    if n==4: return 3 if a>=84 else 2
    if n==5: return 3
    return 4
def test(rule,geo,tenures,rows):
    # reweight the sold homes to the census mix of property types in that tenure, then compare bedroom shares
    mix=collections.Counter(); cen=collections.Counter()
    for t in tenures: mix+=T3[(geo,t)]; cen+=B[(geo,t)]
    by=collections.defaultdict(collections.Counter)
    for r in rows: by[r[1]][rule(r)]+=1
    tot=sum(mix.values()); est=collections.Counter()
    for t,w in mix.items():
        n=sum(by[t].values())
        if n:
            for b,c in by[t].items(): est[b]+=w/tot*c/n
    cs=sum(cen.values()); return [round(est[b]*100,1) for b in (1,2,3,4)],[round(cen[b]/cs*100,1) for b in (1,2,3,4)]
if __name__=="__main__":
    for ten,name in ((["1001"],"owned"),(["1001","4"],"owned + private rented")):
        for rn,rule in (("old",old),("new",new)): e,c=test(rule,"London",ten,R); print(name,rn,"estimate",e,"census",c,"| total gap",round(sum(abs(x-y) for x,y in zip(e,c))/2,1))
    names=sorted({r[6] for r in R}); gaps={"old":[],"new":[]}; miss=[]
    for n in names:
        if ("%s"%n,"1001") not in T3: miss.append(n); continue
        rows=[r for r in R if r[6]==n]
        for rn,rule in (("old",old),("new",new)):
            e,c=test(rule,n,["1001","4"],rows); gaps[rn].append(sum(abs(x-y) for x,y in zip(e,c))/2)
    print("borough names not matched",miss); print({k:(round(st.median(v),1),round(max(v),1),len(v)) for k,v in gaps.items()})
