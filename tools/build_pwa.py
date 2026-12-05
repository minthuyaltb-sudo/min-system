# Build the offline app (GitHub Pages) index.html from the claude.ai artifact's index.html.
s=open('/home/claude/pub/index.html').read()
head_add='''<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="apple-mobile-web-app-title" content="Min.system">
<meta name="theme-color" content="#f2f4f6">
<link rel="manifest" href="manifest.json">
<link rel="apple-touch-icon" href="icon-180.png">
<link rel="icon" href="favicon.png">
<script>window.MIN_FIREBASE=%s;</script>
<script src="fb.js"></script>
<script>if("serviceWorker" in navigator)addEventListener("load",()=>navigator.serviceWorker.register("sw.js").catch(()=>{}));</script>'''%open('/home/claude/min-system/.fbcfg').read().strip()
a='<meta name="viewport" content="width=device-width, initial-scale=1">'
assert s.count(a)==1
s=s.replace(a,head_add)
g='const getJ=(f,ok)=>fetch(f+"?t="+Date.now(),{cache:"no-store"}).then(r=>r.ok?r.json():null).then(d=>d&&ok(d)?d:null).catch(()=>null);'
assert s.count(g)==1
s=s.replace(g,'const getJ=(f,ok)=>(window.minGetEnc?window.minGetEnc(f.replace(".json","")):Promise.resolve(null)).then(d=>d&&ok(d)?d:null).catch(()=>null);')
m='fetch("mobile.json?v="+Date.now(),{cache:"no-store"}).then(r=>r.ok?r.json():null)'
assert s.count(m)==1
s=s.replace(m,'(window.minGetEnc?window.minGetEnc("mobile"):Promise.resolve(null))')
open('/home/claude/min-system/index.html','w').write(s)
print("built")
