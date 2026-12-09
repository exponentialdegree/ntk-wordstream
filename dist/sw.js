const CACHE="ntk-wordstream-shell-v3";
const SHELL=["./","./index.html","./style.css","./app.js?v=3","./core.mjs","./manifest.webmanifest","./icon.svg","./icon-192.png","./icon-512.png","./sample.wav"];
self.addEventListener("install",e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL))));
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(all=>Promise.all(all.filter(x=>(x.startsWith("wordstream-shell-")||x.startsWith("ntk-wordstream-shell-"))&&x!==CACHE).map(x=>caches.delete(x)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{
  const url=new URL(e.request.url);
  if(e.request.method!=="GET"||url.origin!==self.location.origin)return;
  const allowed=SHELL.some(x=>new URL(x,self.registration.scope).href===url.href);
  if(e.request.mode==="navigate")e.respondWith(fetch(e.request).catch(()=>caches.match("./index.html")));
  else if(allowed)e.respondWith(fetch(e.request).catch(()=>caches.match(e.request)));
});
