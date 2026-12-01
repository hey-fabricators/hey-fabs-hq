/* Hey Fabs HQ service worker: offline shell + fresh data. Doubles as the OneSignal worker when push is on. */
if (new URL(self.location.href).searchParams.get("onesignal") === "1") {
  try { importScripts("https://cdn.onesignal.com/sdks/web/v16/OneSignalSDK.sw.js"); } catch (e) { /* push disabled */ }
}

const VERSION = "hq-v2";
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
  const isData = req.url.includes("/data/");
  if (isData) {
    // network first so new drops show up immediately; fall back to the last copy offline
    e.respondWith(fetch(req).then((r) => { const copy = r.clone(); caches.open(VERSION).then((c) => c.put(req, copy)); return r; }).catch(() => caches.match(req)));
  } else {
    // shell: cache first, refresh in the background
    e.respondWith(caches.match(req).then((hit) => {
      const net = fetch(req).then((r) => { const copy = r.clone(); caches.open(VERSION).then((c) => c.put(req, copy)); return r; }).catch(() => hit);
      return hit || net;
    }));
  }
});
