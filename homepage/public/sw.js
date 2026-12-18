/* SABAY Analytics service worker.
 *
 * Deliberately cache-free: it exists only so Android Chrome treats the site as
 * an installable app (a fetch listener is part of the install criteria). Every
 * request goes straight to the network, so a new deploy is live immediately and
 * the live desk API is never served stale data. No offline page: this app needs
 * the feed and shows its own explicit error states when the API is down.
 */

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
  // Intentionally empty: letting the request fall through means network only.
  // The listener itself is what makes the page installable.
  if (event.request.method !== "GET") return;
});
