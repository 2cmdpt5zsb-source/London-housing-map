import re
L='/home/claude/london-housing-map/'; s=open(L+'index.html').read()
V='/home/claude/vendor/package/dist/'
def rep(x,y):
    global s
    assert x in s,x[:50]; s=s.replace(x,y)
css=re.sub(r'url\([^)]*\)','none',open(V+'leaflet.css').read()); js=open(V+'leaflet.js').read().replace('</script>','<\\/script>')
ar,pt,sl=[open(L+f).read().replace('</','<\\/') for f in ('areas.json','points.json','sales.json')]
rep('<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">','<style>'+css+'</style>')
rep('<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>','<script>'+js+'</script>\n<script>window.LHM_AREAS='+ar+';window.LHM_POINTS='+pt+';window.LHM_SALES='+sl+';</script>')
rep('''  fetch("areas.json").then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(build)
    .then(() => fetch("points.json")).then(r => r.json()).then(p => { PTS = p; render(); })''','''  Promise.resolve(window.LHM_AREAS).then(build).then(() => { PTS = window.LHM_POINTS; render(); })''')
open('/home/claude/github/index.html','w').write(s); print('standalone',len(s))
