import openpyxl,json,re,collections,sys
AREAS=set("E EC N NW SE SW W WC BR CR DA EN HA IG KT RM SM TW UB WD TN CM SS CO CB SG".split())
wb=openpyxl.load_workbook('/home/claude/data/raw/childcare.xlsx',read_only=True); ws=wb['D1_Childcare_providers']
it=ws.iter_rows(values_only=True)
for row in it:
    if row and row[0]=='Web link': h=list(row); break
ix={n:i for i,n in enumerate(h)}
RANK={'Exceptional':5,'Strong standard':4,'Expected standard':3,'Needs attention':2,'Urgent improvement':1}
RC=['Inclusion','Curriculum and teaching','Achievement','Behaviour, attitudes and establishing routines',"Children's welfare and wellbeing",'Leadership and governance']
OE={1:'Outstanding',2:'Good',3:'Requires improvement',4:'Inadequate'}
out=[]; sub=collections.Counter(); oev=collections.Counter()
for x in it:
    g=lambda k:x[ix[k]]
    if g('Provider type')!='Childcare on non-domestic premises' or g('Provider status')!='Active' or g('Provider Early Years Register flag')!='Y': continue
    pc=g('Postcode') or ''; m=re.match(r'[A-Z]+',pc)
    if not m or m.group(0) not in AREAS: continue
    sub[g('Provider subtype')]+=1
    tier=0; label='Not yet inspected'
    cu=g('EYR REIF: Most recent: Curriculum and teaching'); oe=g('EYR OEIF/CIF: Most recent full: Overall effectiveness'); oev[str(oe)]+=1
    if cu in RANK:
        gs=[RANK[g('EYR REIF: Most recent: '+k)] for k in RC if g('EYR REIF: Most recent: '+k) in RANK]; lo=min(gs)
        safe=g('EYR REIF: Most recent: Safeguarding standards met?')
        ac=g('EYR REIF: Most recent: Achievement')
        if (safe and 'ot met' in str(safe)) or lo<=1: tier=1
        elif lo==2: tier=2
        elif RANK[cu]>=4 and RANK.get(ac,3)>=4: tier=4
        else: tier=3
        d=g('EYR REIF: Most recent: Inspection date')
        label='Report card '+(str(d.year) if d else '')+': curriculum '+cu.lower()+(', achievement '+ac.lower() if ac in RANK else '')
    elif oe in OE or (isinstance(oe,str) and oe.strip() in '1234' and oe.strip()):
        v=int(oe); tier={1:4,2:3,3:2,4:1}[v]; d=g('EYR OEIF/CIF: Most recent full: Inspection date')
        label=OE[v]+(' ('+str(d.year)+')' if d else '')
    elif oe not in(None,''):
        label=str(oe); tier=3 if 'Met' in str(oe) and 'Not' not in str(oe) else (1 if 'Not' in str(oe) else 0)
    out.append(dict(n=str(g('Provider name')),ph='N',pc=pc,t=tier,l=label,urn=str(g('Provider URN')),sub=g('Provider subtype')))
print(len(out),sub,oev,file=sys.stderr)
json.dump(out,open('/home/claude/data/nurs_raw.json','w'))
