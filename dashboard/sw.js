// Step 35: lets the dashboard install as an app, open offline and show Web Push alerts.
// Only the page's own files are cached. Status data from GitHub is never cached here,
// so the app never shows old health as if it were new.
'use strict';

const CACHE = 'dumeu-shell-v1';
const SHELL = [
  './', 'index.html', 'style.css', 'app.js', 'manifest.json', 'push.json',
  'img/logo.png', 'img/dume.png', 'img/u.png',
  'img/icon-192.png', 'img/icon-512.png', 'img/apple-touch-icon.png',
];

self.addEventListener('install', event => {
  event.waitUntil(caches.open(CACHE).then(cache => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

// Network first for the page's own files (so updates show at once), cache only when offline.
self.addEventListener('fetch', event => {
  const req = event.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== self.location.origin) return;
  event.respondWith(
    fetch(req)
      .then(res => {
        if (res.ok) {
          const copy = res.clone();
          caches.open(CACHE).then(cache => cache.put(req, copy));
        }
        return res;
      })
      .catch(() => caches.match(req, { ignoreSearch: true }).then(hit => hit || caches.match('index.html')))
  );
});

// Web Push (P-006): show the alert. Text only; tapping it opens a page inside this app.
self.addEventListener('push', event => {
  let msg = {};
  try { msg = event.data ? event.data.json() : {}; } catch { msg = { body: event.data ? event.data.text() : '' }; }
  const title = String(msg.title || 'DUM-E & U').slice(0, 80);
  const body = String(msg.body || 'Something needs a look.').slice(0, 300);
  const hash = /^#[\w/.-]*$/.test(msg.page || '') ? msg.page : '#home';
  event.waitUntil(self.registration.showNotification(title, {
    body, icon: 'img/icon-192.png', badge: 'img/icon-192.png', tag: msg.tag ? String(msg.tag).slice(0, 40) : undefined,
    data: { page: hash },
  }));
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  const target = new URL('./' + (event.notification.data?.page || '#home'), self.registration.scope).href;
  event.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(list => {
    for (const client of list) if ('focus' in client) { client.navigate(target); return client.focus(); }
    return self.clients.openWindow(target);
  }));
});
