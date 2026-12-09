const CACHE="ntk-wordstream-shell-v5";
const SHELL=["./","./index.html","./style.css?v=4","./app.js?v=5","./core.mjs?v=4","./manifest.webmanifest","./icon.svg?v=4","./icon-192.png?v=4","./icon-512.png?v=4","./sample.wav"];
self.addEventListener("install",e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL))));
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(all=>Promise.all(all.filter(x=>(x.startsWith("wordstream-shell-")||x.startsWith("ntk-wordstream-shell-"))&&x!==CACHE).map(x=>caches.delete(x)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{
  const url=new URL(e.request.url);
  if(e.request.method!=="GET"||url.origin!==self.location.origin)return;
  const allowed=SHELL.some(x=>new URL(x,self.registration.scope).href===url.href);
  if(e.request.mode==="navigate")e.respondWith(fetch(e.request).catch(()=>caches.match("./index.html")));
  else if(allowed)e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)));
});
