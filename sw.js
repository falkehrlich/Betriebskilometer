// Betriebskilometer – Service Worker
// App-Datei zuerst aus dem Netz (bei schwachem Netz nach 4 s aus dem Zwischenspeicher), offline aus dem Zwischenspeicher.
// Leaflet (Karte) liegt im Zwischenspeicher, damit die App auch offline startet, wenn der Browser seinen eigenen Cache geleert hat.
const CACHE='betriebskilometer-v58';
const APP=['/','/manifest.webmanifest','/icon-192.png','/icon-512.png','/apple-touch-icon.png'];
const EXT=['https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css','https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js'];
self.addEventListener('install',e=>{
  e.waitUntil((async()=>{
    const c=await caches.open(CACHE);
    await c.addAll(APP);
    await Promise.all(EXT.map(u=>fetch(u,{mode:'no-cors'}).then(r=>c.put(u,r)).catch(()=>{})));
    await self.skipWaiting();
  })());
});
self.addEventListener('activate',e=>{ e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(n=>n!==CACHE).map(n=>caches.delete(n)))).then(()=>self.clients.claim())); });
self.addEventListener('fetch',e=>{
  const req=e.request; if(req.method!=='GET') return;
  const u=new URL(req.url);
  if(EXT.includes(u.href)){   // Leaflet: zuerst aus dem Zwischenspeicher
    e.respondWith(caches.match(u.href).then(r=>r||fetch(req).then(res=>{ const c=res.clone(); caches.open(CACHE).then(ca=>ca.put(u.href,c)); return res; })));
    return;
  }
  if(u.origin!==location.origin) return;   // Hintergrundkarten usw. direkt aus dem Netz
  e.respondWith(new Promise(resolve=>{
    let fertig=false; const gib=r=>{ if(!fertig&&r){ fertig=true; resolve(r); } };
    const netz=fetch(req).then(r=>{ if(r.ok){ const c=r.clone(); caches.open(CACHE).then(ca=>ca.put(req,c)); } return r; });
    const t=setTimeout(()=>caches.match(req).then(gib),4000);   // Funkloch: nicht ewig warten
    netz.then(r=>{ clearTimeout(t); gib(r); })
        .catch(()=>{ clearTimeout(t); caches.match(req).then(r=>r||caches.match('/')).then(r=>{ if(!fertig){ fertig=true; resolve(r||Response.error()); } }); });
  }));
});
