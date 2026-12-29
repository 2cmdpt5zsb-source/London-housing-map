import csv,json,re,sys,urllib.request,time
RAW='/home/claude/data/raw/'
r=csv.reader(open(RAW+'schools.csv',encoding='utf-8-sig')); h=next(r); ix={n:i for i,n in enumerate(h)}
AREAS=set("E EC N NW SE SW W WC BR CR DA EN HA IG KT RM SM TW UB WD TN CM SS CO CB SG".split())
RC=['Inclusion','Curriculum and teaching','Achievement','Attendance and behaviour','Personal development and wellbeing','Leadership and governance']
RANK={'Exceptional':5,'Strong standard':4,'Expected standard':3,'Needs attention':2,'Urgent improvement':1}
OE={'1':'Outstanding','2':'Good','3':'Requires improvement','4':'Inadequate'}
out=[]
def yr(d): return d[-4:] if d and d!='NULL' else ''
for x in r:
    g=lambda k:x[ix[k]]
    pc=g('Postcode'); m=re.match(r'[A-Z]+',pc)
    if not m or m.group(0) not in AREAS: continue
    ph=g('Ofsted phase')
    if ph not in('Primary','Secondary','Nursery'): continue
    tier=0; label='Not yet inspected'
    if g('Curriculum and teaching') not in('NULL',''):
        gs=[RANK[g(k)] for k in RC if g(k) in RANK]
        cu,ac=g('Curriculum and teaching'),g('Achievement')
        lo=min(gs); safe=g('Safeguarding standards')
        if safe=='Not met' or lo<=1: tier=1
        elif lo==2: tier=2
        elif RANK.get(cu,0)>=4 and RANK.get(ac,3)>=4: tier=4
        else: tier=3
        label='Report card '+yr(g('Inspection start date'))+': curriculum '+cu.lower()+(', achievement '+ac.lower() if ac in RANK else '')+('' if safe!='Not met' else ', safeguarding not met')
    elif g('Latest OEIF overall effectiveness') in OE:
        v=g('Latest OEIF overall effectiveness'); tier=5-int(v) if v in'12' else (2 if v=='3' else 1)
        tier={'1':4,'2':3,'3':2,'4':1}[v]
        label=OE[v]+' ('+yr(g('Inspection start date of latest OEIF graded inspection'))+')'
    elif g('Latest OEIF quality of education') in OE:
        v=g('Latest OEIF quality of education'); tier={'1':4,'2':3,'3':2,'4':1}[v]
        label='Quality of education: '+OE[v].lower()+' ('+yr(g('Inspection start date of latest OEIF graded inspection'))+')'
    elif g('Ungraded inspection overall outcome') not in('NULL',''):
        v=g('Ungraded inspection overall outcome'); y=yr(g('Date of latest ungraded inspection'))
        if 'Outstanding' in v: tier,label=4,'Remains outstanding ('+y+')'
        elif 'not as strong' in v: tier,label=2,'Some aspects not as strong ('+y+')'
        elif 'Good' in v: tier,label=3,'Remains good ('+y+')'
        else: tier,label=3,v+' ('+y+')'
    out.append(dict(n=g('School name'),ph=ph[0],pc=pc,t=tier,l=label,urn=g('URN')))
print(len(out),file=sys.stderr)
json.dump(out,open('/home/claude/data/schools_raw.json','w'))
