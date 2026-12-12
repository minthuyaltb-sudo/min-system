// Offline cache: the app opens from this cache with no internet, and refreshes itself in the background when online.
const C="min-system-v15";
const SHELL=["./","index.html","fb.js","manifest.json","icon-180.png","icon-192.png","icon-512.png","favicon.png"];
self.addEventListener("install",e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(SHELL.map(u=>new Request(u,{cache:"reload"})))).then(()=>self.skipWaiting()))});
self.addEventListener("activate",e=>{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==C).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
const put=(req,res)=>{if(res&&res.ok){const cp=res.clone();caches.open(C).then(c=>c.put(req,cp))}return res};
self.addEventListener("fetch",e=>{
  const r=e.request;if(r.method!=="GET")return;
  const u=new URL(r.url);
  // Firebase traffic is handled by Firebase's own offline cache.
  if(/googleapis\.com$|firebaseio|identitytoolkit|securetoken/.test(u.hostname)&&!/fonts\.googleapis\.com/.test(u.hostname))return;
  if(u.origin===location.origin){
    const path=u.pathname,isShell=r.mode==="navigate"||/\/(index\.html)?$/.test(path);
    // version check: always network, and keep the fresh page for the next open
    if(u.searchParams.has("v")){e.respondWith(fetch(r,{cache:"no-cache"}).then(res=>{if(isShell&&res.ok){const cp=res.clone();caches.open(C).then(c=>c.put("index.html",cp))}return res}).catch(()=>caches.match("index.html")));return}
    // data files: network first, cached copy when offline
    if(/\.(json|enc)$/.test(path)&&!/manifest\.json$/.test(path)){e.respondWith(fetch(r).then(res=>put(path,res)).catch(()=>caches.match(path,{ignoreSearch:true}).then(m=>m||new Response("null",{status:503}))));return}
    // app files: cache first (instant, offline), refresh in background
    const key=isShell?"index.html":r;
    e.respondWith(caches.match(key,{ignoreSearch:true}).then(m=>{const net=fetch(r,{cache:"no-cache"}).then(res=>put(key,res)).catch(()=>m);return m||net}));return}
  // fonts
  if(/fonts\.(googleapis|gstatic)\.com$/.test(u.hostname)){e.respondWith(caches.match(r).then(m=>m||fetch(r).then(res=>{if(res.ok||res.type==="opaque"){const cp=res.clone();caches.open(C).then(c=>c.put(r,cp))}return res})));}
});
