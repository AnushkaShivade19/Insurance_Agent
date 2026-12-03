/* BimaSakhi on slow networks (2G, 3G, patchy 4G).

   - The app itself opens from the phone at once and updates in the background.
   - Pictures, fonts and built files are kept: their names never change in place.
   - Public answers (settings, interface text, real policies, plans) show at once from the phone, then refresh.
   - Policy audio already heard plays again without the network.
   - Anything personal (account, policies you own, claims, chat) is NEVER stored: on a shared phone,
     the next person must not see it. */
const VERSION = 'v8';
const SHELL = `shell-${VERSION}`;
const STATIC = `static-${VERSION}`;
const PUBLIC = `public-${VERSION}`;
const AUDIO = `audio-${VERSION}`;
const OFFLINE = '/offline.html';
const SLOW_MS = 3500; // after this long, the saved app is shown instead of waiting for the network

const PUBLIC_API = [/^\/api\/config\/$/, /^\/api\/messages\/[a-z]+\/$/, /^\/api\/real-policies\/(?:[\w-]+\/)?$/, /^\/api\/products\/(?:\d+\/)?$/];
const AUDIO_API = /^\/api\/real-policies\/[\w-]+\/audio\/$/;

self.addEventListener('install', (event) => {
  event.waitUntil(caches.open(SHELL).then((cache) => cache.addAll(['/', OFFLINE, '/img/logo.webp', '/img/sakhi.webp', '/icon-192.png'])).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  const keep = [SHELL, STATIC, PUBLIC, AUDIO];
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((name) => !keep.includes(name)).map((name) => caches.delete(name))))
      .then(() => self.clients.claim()),
  );
});

/** The saved copy, refreshed in the background. A network that never answers falls back to the copy. */
async function staleWhileRevalidate(request, cacheName, event) {
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);
  const fresh = fetch(request).then((response) => {
    if (response.ok) cache.put(request, response.clone());
    return response;
  });
  if (cached) { event.waitUntil(fresh.catch(() => {})); return cached; }
  return fresh;
}

async function cacheFirst(request, cacheName, limit) {
  const cache = await caches.open(cacheName);
  const cached = await cache.match(request);
  if (cached) return cached;
  const response = await fetch(request);
  if (response.ok) {
    await cache.put(request, response.clone());
    if (limit) {
      const keys = await cache.keys();
      await Promise.all(keys.slice(0, Math.max(0, keys.length - limit)).map((key) => cache.delete(key)));
    }
  }
  return response;
}

/** Pages: the network if it answers quickly, otherwise the saved app (it loads its data itself). */
async function page(request) {
  const cache = await caches.open(SHELL);
  const network = fetch(request).then((response) => {
    if (response.ok) cache.put('/', response.clone());
    return response;
  });
  const slow = new Promise((resolve) => setTimeout(() => resolve(null), SLOW_MS));
  const first = await Promise.race([network.catch(() => null), slow]);
  if (first) return first;
  return (await cache.match('/')) ?? network.catch(async () => (await cache.match(OFFLINE)) ?? Response.error());
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== location.origin) return;
  const path = url.pathname;

  if (request.mode === 'navigate') {
    // Server pages (admin, sign-in, the OAuth consent page, MCP): always the server, never the saved app.
    if (/^\/(admin|accounts|o\/|mcp|\.well-known\/)/.test(path)) return;
    event.respondWith(page(request));
  } else if (path.startsWith('/assets/') || path.startsWith('/img/') || /\.(?:woff2?|png|webp|svg)$/.test(path)) {
    event.respondWith(cacheFirst(request, STATIC, 200));
  } else if (AUDIO_API.test(path)) {
    event.respondWith(cacheFirst(request, AUDIO, 40));
  } else if (PUBLIC_API.some((pattern) => pattern.test(path))) {
    event.respondWith(staleWhileRevalidate(request, PUBLIC, event));
  }
  // Everything else, including every personal answer, goes to the network and is never stored.
});

self.addEventListener('message', (event) => {
  if (event.data === 'skip-waiting') self.skipWaiting();
});
