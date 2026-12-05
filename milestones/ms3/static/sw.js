/* ==========================================================================
   Mishwar — the service worker (served at /sw.js by pwa.py, so it covers the
   whole site). It makes the site installable as an app and gives it a friendly
   offline page:

   * Pages always come from the network, so nobody ever sees an old or someone
     else's page. Only when there is no connection does the offline page show.
   * Files in /static/ come from the network too, and a copy is kept for when
     the connection drops. Nothing personal is cached: only /static/ and the
     offline page itself.
   ========================================================================== */
var CACHE = 'mishwar-v1';
var OFFLINE = '/offline';

self.addEventListener('install', function (event) {
    event.waitUntil(
        caches.open(CACHE)
            .then(function (c) { return c.addAll([OFFLINE, '/static/icons/icon-192.png']); })
            .then(function () { return self.skipWaiting(); })
    );
});

self.addEventListener('activate', function (event) {
    event.waitUntil(
        caches.keys()
            .then(function (keys) {
                return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
            })
            .then(function () { return self.clients.claim(); })
    );
});

self.addEventListener('fetch', function (event) {
    var req = event.request;
    if (req.method !== 'GET') return;
    var url = new URL(req.url);

    if (req.mode === 'navigate') {
        event.respondWith(fetch(req).catch(function () { return caches.match(OFFLINE); }));
        return;
    }
    if (url.origin === self.location.origin && url.pathname.indexOf('/static/') === 0) {
        event.respondWith(
            fetch(req)
                .then(function (res) {
                    if (res.ok) {
                        var copy = res.clone();
                        caches.open(CACHE).then(function (c) { c.put(req, copy); });
                    }
                    return res;
                })
                .catch(function () { return caches.match(req); })
        );
    }
});
