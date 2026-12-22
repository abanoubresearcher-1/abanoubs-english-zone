
const CACHE_NAME = "abanoub-zone-v2";
const BASE = "/abanoubs-english-zone/";

const FILES_TO_CACHE = [
  BASE,
  BASE + "index.html",
  BASE + "educational-posts.html",
  BASE + "publications.html",
  BASE + "style.css",
  BASE + "manifest.json",
  BASE + "favicon.svg",
  BASE + "profile.jpg",
  BASE + "launchericon-192x192.png",
  BASE + "launchericon-512x512.png"
];

self.addEventListener("install", event => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then(cache => cache.addAll(FILES_TO_CACHE))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(
        keys
          .filter(key => key !== CACHE_NAME)
          .map(key => caches.delete(key))
      ))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", event => {
  const request = event.request;
  const url = new URL(request.url);

  if (
    request.method !== "GET" ||
    url.origin !== self.location.origin ||
    url.pathname.startsWith(BASE + "onesignal/") ||
    url.pathname === BASE + "service-worker.js"
  ) {
    return;
  }

  if (request.mode === "navigate") {
    event.respondWith(
      fetch(request)
        .then(response => {
          const copy = response.clone();
          caches.open(CACHE_NAME).then(cache => cache.put(request, copy));
          return response;
        })
        .catch(async () => {
          return await caches.match(request) ||
                 await caches.match(BASE + "index.html");
        })
    );
    return;
  }

  event.respondWith(
    caches.match(request).then(cached => {
      if (cached) return cached;

      return fetch(request).then(response => {
        if (response.ok) {
          const copy = response.clone();
          caches.open(CACHE_NAME).then(cache => cache.put(request, copy));
        }
        return response;
      });
    })
  );
});
