/* Libellule Academy : service worker du hub (scope = dossier du script, /libellule-eco/) */
'use strict';

var VERSION = 'v1';
var CACHE = 'libellule-academy-' + VERSION;

/* Pages du hub mises en cache a l'installation. Chemins relatifs au script (dossier /libellule-eco/). */
var PRECACHE = [
  './academy.html',
  './academy-icon.svg',
  './academy-manifest.webmanifest',
  './academie/',
  './payer.html',
  './tcf-canada/',
  './ia-enseignants/',
  './loi25-pme/',
  './bookkeeping-ai/',
  './accessibilite-numerique/'
];

self.addEventListener('install', function(event){
  event.waitUntil(
    caches.open(CACHE).then(function(cache){
      /* addAll echoue si une seule URL manque : on ajoute une par une, sans bloquer l'installation. */
      return Promise.all(PRECACHE.map(function(url){
        return cache.add(new Request(url, { cache: 'reload' })).catch(function(){ return null; });
      }));
    }).then(function(){ return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function(event){
  event.waitUntil(
    caches.keys().then(function(keys){
      return Promise.all(keys.map(function(k){
        if(k.indexOf('libellule-academy-') === 0 && k !== CACHE) return caches.delete(k);
        return null;
      }));
    }).then(function(){ return self.clients.claim(); })
  );
});

function offlineResponse(){
  var html = '<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1"><title>Hors ligne</title>' +
    '<style>body{margin:0;font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;background:#0b0a10;color:#f5f2fb;' +
    'display:flex;min-height:100vh;align-items:center;justify-content:center;text-align:center;padding:24px}' +
    'a{color:#ffd58a}</style></head><body><main><h1>Libellule Academy</h1>' +
    '<p>Connexion absente et page non en cache.</p>' +
    '<p><a href="./academy.html">Revenir au hub</a></p></main></body></html>';
  return new Response(html, { status: 200, headers: { 'Content-Type': 'text/html; charset=utf-8' } });
}

function networkFirst(request){
  return fetch(request).then(function(resp){
    if(resp && resp.status === 200 && resp.type === 'basic'){
      var copy = resp.clone();
      caches.open(CACHE).then(function(cache){ cache.put(request, copy); }).catch(function(){});
    }
    return resp;
  }).catch(function(){
    return caches.match(request, { ignoreSearch: true }).then(function(hit){
      if(hit) return hit;
      return caches.match('./academy.html').then(function(home){
        return home || offlineResponse();
      });
    });
  });
}

function cacheFirst(request){
  return caches.match(request, { ignoreSearch: true }).then(function(hit){
    if(hit) return hit;
    return fetch(request).then(function(resp){
      if(resp && resp.status === 200 && resp.type === 'basic'){
        var copy = resp.clone();
        caches.open(CACHE).then(function(cache){ cache.put(request, copy); }).catch(function(){});
      }
      return resp;
    }).catch(function(){ return offlineResponse(); });
  });
}

self.addEventListener('fetch', function(event){
  var request = event.request;
  if(request.method !== 'GET') return;
  var url;
  try{ url = new URL(request.url); }catch(e){ return; }
  if(url.origin !== self.location.origin) return;
  if(request.mode === 'navigate'){ event.respondWith(networkFirst(request)); return; }
  event.respondWith(cacheFirst(request));
});

/* Message facultatif : forcer la mise a jour du cache. */
self.addEventListener('message', function(event){
  if(event.data && event.data.type === 'SKIP_WAITING') self.skipWaiting();
});
