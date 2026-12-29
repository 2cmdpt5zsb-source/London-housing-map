import math
import asyncio, subprocess, time, json, random, statistics, sys
from playwright.async_api import async_playwright
V='/home/claude/vendor/package/dist/'
A=json.load(open('/home/claude/london-housing-map/areas.json'))
BUY=[*range(150000,1000000,25000),*range(1000000,2000000,100000),*range(2000000,5000001,250000)]
RENT=[*range(800,4000,50),*range(4000,10001,250)]
RATED={'pri','sec','nur'}
def py_fits(a,st):
    # independent re-statement of the rules, in Python
    m=st['mode']; h=a['h'].get(st['base']); chg=h[0] if h else None
    if m=='trend': v=chg
    elif m=='buy':
        if st['bbeds'] and st['type']=='A': v=((a.get('sqm') or {}).get('beds',{}).get(st['bbeds']) or [None])[0]
        elif st['bbeds']: v=(((a.get('bt') or {}).get(st['type']) or {}).get(st['bbeds']) or [None])[0]
        else: v=a['now'][st['type']][0]
    elif st['beds']=='any':
        # any whole-home size: passes if some size from studio up has its median inside the range
        vs=[a['rent'][k][0] for k in ('studio','1','2','3','4') if a['rent'].get(k) and a['rent'][k][0] is not None]
        return bool(vs) and any(RENT[st['rentMin']]<=x<=RENT[st['rent']] for x in vs) and py_rest(a,st,chg)
    else: v=(a['rent'].get(st['beds']) or [None])[0]
    if v is None: return False
    if m=='buy' and not (BUY[st['buyMin']]<=v<=BUY[st['buy']]): return False
    if m=='rent' and not (RENT[st['rentMin']]<=v<=RENT[st['rent']]): return False
    return py_rest(a,st,chg)
def py_rest(a,st,chg):
    if st['trend']=='up' and not (chg is not None and chg>0): return False
    if st['trend']=='down' and not (chg is not None and chg<0): return False
    for d,mx in ((st['dest'],st['maxMin']),(st['dest2'],st['maxMin2'])):
        if d and mx:
            t=a['tt'].get(d+('@off' if st['off'] else ''))
            if t is None or t>mx+(math.ceil(mx*.2/5)*5 if st['tol'] else 0): return False
    e=a.get('env') or {}
    if st['avoid']['crime'] and not (e.get('crime') and e['crime'][0]<=1): return False
    if st['avoid']['flood'] and not (e.get('flood') and sum(e['flood'])<=10): return False
    if st['avoid']['noise'] and not (e.get('road') and e['road'][1]<=33): return False
    for k,lim in st['near'].items():
        if lim and a['am'][k+(st['q'].get(k,'') if k in RATED else '')]>lim: return False
    return True
def rnd():
    b=sorted(random.sample(range(len(BUY)),2)); r=sorted(random.sample(range(len(RENT)),2))
    return dict(mode=random.choice(['trend','buy','rent']),base=str(random.randint(2016,2025)),level=random.choice(['borough','district']),buyMin=b[0],buy=b[1],type=random.choice('AFTSD'),trend=random.choice(['any','any','up','down']),rentMin=r[0],rent=r[1],beds=random.choice(['any','any','room','studio','1','2','3','4']),
        dest=random.choice(['','','bank','canary','oxford','kingsx','victoria','waterloo','stratford','paddington']),maxMin=random.choice([0,20,30,40,50,60,75,90,120]),dest2=random.choice(['','','','liverpool','londonbridge','bank']),maxMin2=random.choice([0,30,40,50,60]),off=random.choice([False,False,True]),tol=random.choice([True,True,False]),bbeds=random.choice(['','','','1','2','3','4']),avoid={k:random.random()<.2 for k in ['crime','flood','noise']},
        near={k:random.choice([0,0,0,200,400,800,1200,1600,3200]) for k in ['st','bus','sup','pri','sec','nur','park']},q={k:random.choice(['','G','O']) for k in ['pri','sec','nur']})
async def page(b,vp,target):
    pg=await b.new_page(viewport=vp); errs=[]
    pg.on("pageerror",lambda e:errs.append(str(e)))
    async def route(r):
        u=r.request.url
        if 'leaflet.min.js' in u: await r.fulfill(path=V+'leaflet.js',content_type='text/javascript')
        elif 'leaflet.min.css' in u: await r.fulfill(path=V+'leaflet.css',content_type='text/css')
        elif u.startswith('http://localhost') or u.startswith('file:'): await r.continue_()
        else: await r.abort()
    await pg.route("**/*",route); await pg.goto(target); await pg.wait_for_timeout(1500)
    return pg,errs
async def main():
    random.seed(7)
    srv=subprocess.Popen(['python3','-I','-m','http.server','8765','--directory','/home/claude/london-housing-map'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); time.sleep(1)
    ok=True
    try:
        async with async_playwright() as p:
            b=await p.chromium.launch(executable_path="/usr/bin/google-chrome",args=["--no-sandbox"])
            U="http://localhost:8765/index.html"
            # 1 guided search, first visit
            pg,errs=await page(b,{"width":1280,"height":860},U)
            print('1 wizard shown on first visit:',await pg.is_visible('#wizard'))
            await pg.screenshot(path='s_wiz.png')
            await pg.click('#w-mode [data-v="rent"]'); await pg.select_option('#w-max',str(RENT.index(2200))); await pg.select_option('#w-kind','2')
            await pg.select_option('#w-dest','bank'); await pg.select_option('#w-mins','40'); await pg.check('#w-must-0'); await pg.check('#w-must-1'); await pg.check('#w-must-3')
            await pg.click('#wizard .primary'); await pg.wait_for_timeout(1200)
            print('  after submit:',await pg.inner_text('#map-title'),'| tab list visible:',await pg.is_visible('#list'),'| first rows:',(await pg.inner_text('#list-body'))[:160].replace('\n',' / ').replace('\t',' '))
            await pg.screenshot(path='s_results.png')
            await pg.click('#list-body button >> nth=0'); await pg.wait_for_timeout(1200)
            print('  verdict:',(await pg.inner_text('.verdict')).replace('\n',' | ')[:300])
            await pg.wait_for_timeout(600); print('  sold rows:',await pg.locator('.sold li').count(),'| footer:',await pg.get_attribute('#pfoot a >> nth=1','href'))
            await pg.click('#star-btn'); await pg.click('#list-body button >> nth=0',force=True) if False else None
            await pg.click('[data-p="list"]'); await pg.click('#list-body button >> nth=2'); await pg.wait_for_timeout(900); await pg.click('#star-btn'); await pg.click('[data-p="star"]'); await pg.wait_for_timeout(200)
            print('  shortlist:',(await pg.inner_text('#short .cmp')).replace('\n',' | ').replace('\t',' ')[:420])
            await pg.screenshot(path='s_short.png')
            share=await pg.evaluate('shareURL()'); st1=await pg.evaluate('JSON.stringify([state.mode,state.rent,state.beds,state.dest,state.maxMin,state.near,state.star,state.sel])')
            print('  errors:',errs); ok&=not errs
            # 5 share link round trip
            pg2,e2=await page(b,{"width":1280,"height":860},share)
            st2=await pg2.evaluate('JSON.stringify([state.mode,state.rent,state.beds,state.dest,state.maxMin,state.near,state.star,state.sel])')
            print('5 shared link restores the search:',st1==st2,'| wizard hidden:',not await pg2.is_visible('#wizard'),e2); ok&=st1==st2 and not e2; await pg2.close()
            # 2 rules checked against an independent calculation
            bad=0; n=0; times=[]
            for i in range(300):
                st=rnd()
                res=await pg.evaluate('''st=>{Object.assign(state,st,{near:{...st.near},q:{...st.q},avoid:{...st.avoid},wiz:false}); const t=performance.now(); render(); const dt=performance.now()-t; return {dt, rows:view().map(r=>[r.a.key,r.fits,r.bad.length,r.near])}}''',st)
                times.append(res['dt'])
                lst=A['boroughs'] if st['level']=='borough' else A['districts']
                exp={(x.get('id') or x['name']):py_fits(x,st) for x in lst}
                for k,f,nb,nr in res['rows']:
                    n+=1
                    if exp[k]!=f: bad+=1; 
                    if bad==1 and exp[k]!=f: print('   MISMATCH',k,st)
            # 6 constraint pricing: every offered relaxation must deliver exactly the count it promises
            rb=0; rn=0
            for i in range(60):
                st=rnd()
                r=await pg.evaluate('''st=>{Object.assign(state,st,{near:{...st.near},q:{...st.q},avoid:{...st.avoid},wiz:false,tab:"list"}); state.duo.on=false; render(); const keep=JSON.stringify(state), base=view().filter(r=>r.fits).length, out=[];
                  RELAX.forEach((x,j)=>{ document.querySelector('[data-relax="'+j+'"]').click(); out.push([x.n, view().filter(r=>r.fits).length, x.add, base]); state=JSON.parse(keep); render(); }); return out}''',st)
                for pn,an,add,base in r:
                    rn+=1
                    if pn!=an or an-base!=add or add<=0: rb+=1; print('   RELAX MISMATCH',pn,an,add,base,st)
            print(f'6 constraint pricing: {rn} suggested relaxations applied, wrong predictions: {rb}'); ok&=rb==0 and rn>0
            # 7 all-in monthly cost against an independent calculation (flats, every district)
            got=await pg.evaluate('''()=>{Object.assign(state,{mode:"buy",level:"district",type:"F",bbeds:""}); state.cost={stay:7,ftb:false,cards:1}; state.duo.on=false; render(); return {mort:state.mort, rows:AREAS.district.map(a=>[a.id,(allIn(a)||{}).total||null])}}''')
            mo=got['mort']; TC={1:171.7,2:171.7,3:201.6,4:246.6,5:293.4,6:313.4}; BT={x['name']:x['tax'] for x in A['boroughs']}; cb=0; cn=0
            def sd(p):
                t=0
                for lo,hi,rt in ((125e3,250e3,.02),(250e3,925e3,.05),(925e3,1.5e6,.1),(1.5e6,9e12,.12)):
                    if p>lo: t+=(min(p,hi)-lo)*rt
                return t
            D={x['id']:x for x in A['districts']}
            for k,v in got['rows']:
                a=D[k]; f=a['now'].get('F')
                if not f or not f[0]:
                    cb+= v is not None; continue
                P=f[0]; L=P*(1-mo['dep']/100); i=mo['rate']/1200; N=mo['term']*12
                pay=L*i/(1-(1+i)**-N) if i else L/N
                en=a.get('en') or {}; e=(en.get('flat') or en.get('all') or [0])[0]
                tax=(a.get('tax') or BT.get(a['b']) or [0]*8)[3]
                exp=pay+tax/12+TC.get(min(a.get('zone') or 0,6),0)+e/12+sd(P)/84
                cn+=1
                if v is None or abs(exp-v)>1: cb+=1; print('   COST MISMATCH',k,v,round(exp)) if cb<4 else None
            print(f'7 all-in monthly cost: {cn} districts recomputed, mismatches: {cb}'); ok&=cb==0 and cn>100
            # 8 two-person ranking: scores in range, list sorted by the lower score, weights of zero ignored
            du=await pg.evaluate('''()=>{Object.assign(state,{mode:"buy",level:"district",type:"A",bbeds:"",buyMin:0,buy:BUY_STOPS.length-1,dest:"bank",maxMin:0,dest2:"canary",maxMin2:0,trend:"any"}); for(const k in state.near) state.near[k]=0; for(const k in state.avoid) state.avoid[k]=false;
              state.duo.on=true; FACTORS.forEach(([k])=>{state.duo.w[0][k]=0;state.duo.w[1][k]=0}); state.duo.w[0].commute=3; state.duo.w[1].commute=3; render();
              const v=[...DUO.entries()].map(([a,d])=>[a.id,d.a,d.b,d.joint,a.tt.bank,a.tt.canary]); state.duo.on=false; render(); return v}''')
            okr=all(0<=x[1]<=100 and 0<=x[2]<=100 and x[3]==min(x[1],x[2]) for x in du)
            byA=sorted([x for x in du if x[4] is not None],key=lambda x:x[4]); mono=all(byA[i][1]>=byA[i+1][1] for i in range(len(byA)-1))
            byB=sorted([x for x in du if x[5] is not None],key=lambda x:x[5]); mono&=all(byB[i][2]>=byB[i+1][2] for i in range(len(byB)-1))
            print(f'8 two-person mode: {len(du)} areas scored, scores valid: {okr}, shorter journey always scores higher for that person: {mono}'); ok&=okr and mono and len(du)>100
            print(f'2 filter rules: {n} area checks over 300 random searches, mismatches: {bad}'); ok&=bad==0
            print(f'4 redraw time: median {statistics.median(times):.0f} ms, worst {max(times):.0f} ms')
            print('  errors:',errs); ok&=not errs
            # 3 random use, desktop and phone
            for vp in ({"width":1280,"height":860},{"width":390,"height":800}):
                pgm,em=await page(b,vp,U); acts=0
                if await pgm.is_visible('#wiz-skip'): await pgm.click('#wiz-skip')
                await pgm.screenshot(path=f"s_first_{vp['width']}.png") if False else None
                sels=['.tabs button','.level button','#filter-btn','#wiz-btn','.ptabs button','#list-body button','.split button','#star-btn','.crumb button','#layer-chips button','.filters .chips button','#list-more','[data-unstar]','[data-open]','#wiz-skip','#wizard .primary','.seg button','#avoid-checks input','#commute-off','#duo-on','[data-relax]','#rankby button','#m-ftb','[data-clear]','[data-clearall]','#copy-search','#w-avoid input','#w-musts input']
                for i in range(350):
                    r=random.random()
                    try:
                        if r<.25:
                            box=await pgm.locator('#map').bounding_box(); await pgm.mouse.click(box['x']+random.random()*box['width'],box['y']+random.random()*box['height'])
                        elif r<.4:
                            sid=random.choice(['#base-sel','#near-st','#near-pri','#q-pri','#near-park','#commute-dest','#commute-max','#near-sup','#w-dest','#w-max','#w-min','#commute-dest2','#commute-max2','#w-bbeds','#w-dest2','#m-cards','#duo-grid select'])
                            loc=pgm.locator(sid)
                            if await loc.is_visible():
                                vals=await loc.evaluate('e=>[...e.options].map(o=>o.value)'); await loc.select_option(random.choice(vals))
                        elif r<.5:
                            sid=random.choice(['#buy-min','#buy-budget','#rent-min','#rent-budget'])
                            if await pgm.locator(sid).is_visible(): await pgm.evaluate('([s,v])=>{const e=document.querySelector(s);e.value=Math.floor(v*(+e.max+1));e.dispatchEvent(new Event("input",{bubbles:true}))}',[sid,random.random()])
                        elif r<.55: await pgm.mouse.wheel(0,random.choice([-400,400]))
                        else:
                            loc=pgm.locator(random.choice(sels)); c=await loc.count()
                            if c:
                                el=loc.nth(random.randrange(c))
                                if await el.is_visible(): await el.click(timeout=1500)
                        acts+=1
                    except Exception as ex: pass
                    if i%40==0: await pgm.wait_for_timeout(150)
                await pgm.wait_for_timeout(500)
                over=await pgm.evaluate('document.documentElement.scrollWidth>document.documentElement.clientWidth')
                print(f"3 random use at {vp['width']}px: {acts} actions, script errors: {len(em)}, page scrolls sideways: {over}",em[:2]); ok&=not em and not over
                await pgm.screenshot(path=f"s_monkey_{vp['width']}.png"); await pgm.close()
            pgs,es=await page(b,{"width":390,"height":800},"file:///home/claude/github/index.html")
            await pgs.screenshot(path='s_phone_first.png')
            await pgs.select_option('#w-max',str(BUY.index(500000))); await pgs.select_option('#w-dest','canary'); await pgs.select_option('#w-mins','40'); await pgs.check('#w-must-0')
            await pgs.click('#wizard .primary'); await pgs.wait_for_timeout(1200)
            t=await pgs.inner_text('#mhead'); await pgs.click('#list-body button >> nth=0'); await pgs.wait_for_timeout(1500)
            print('7 single-file copy, phone, guided search:',t,'| opened:',await pgs.inner_text('#detail h2'),'| sold rows:',await pgs.locator('.sold li').count(),'| errors:',es); ok&=not es and await pgs.locator('.sold li').count()>0
            await pgs.screenshot(path='s_phone_area.png'); await pgs.close()
            # 6 old saved settings still load
            pg3=await b.new_page(); e3=[]; pg3.on("pageerror",lambda e:e3.append(str(e)))
            await pg3.route("**/*",lambda r: r.continue_() if r.request.url.startswith('http://localhost') else (r.fulfill(path=V+'leaflet.js',content_type='text/javascript') if 'leaflet.min.js' in r.request.url else r.abort()))
            await pg3.goto(U); await pg3.evaluate('''()=>{localStorage.setItem("lhm-state-v2",JSON.stringify({mode:"buy",level:"district",buy:18,type:"typ",trend:"up",rent:34,beds:"all",sel:"E09000028",near:{st:800},q:{},layers:{st:true},all:false}))}''')
            await pg3.reload(); await pg3.wait_for_timeout(1500)
            print('6 older saved settings load:',await pg3.inner_text('#map-title'),'|',e3); ok&=not e3
            await b.close()
    finally: srv.terminate()
    print('ALL PASSED' if ok else 'FAILURES')
asyncio.run(main())
