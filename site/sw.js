/* Hey Fabs HQ service worker: offline shell + fresh data. Doubles as the OneSignal worker when push is on. */
// Always load OneSignal's worker code: OneSignal re-registers this file under its own query string, so a URL flag can't be relied on.
try { importScripts("https://cdn.onesignal.com/sdks/web/v16/OneSignalSDK.sw.js"); } catch (e) { /* push disabled */ }

const VERSION = "hq-v10";
const SHELL = ["./", "index.html", "css/style.css", "js/app.js", "manifest.webmanifest", "config.json"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;
  // network first for everything (data and shell) so updates show immediately; cached copy only when offline.
  // cache:"reload" bypasses the browser HTTP cache, which Pages keeps for ~10 minutes.
  e.respondWith(fetch(req, { cache: "reload" }).then((r) => { if (r.ok) { const copy = r.clone(); caches.open(VERSION).then((c) => c.put(req, copy)); } return r; }).catch(() => caches.match(req)));
});
