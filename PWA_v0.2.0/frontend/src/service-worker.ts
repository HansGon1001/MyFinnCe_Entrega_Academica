/// <reference lib="webworker" />
import { PrecacheController } from "workbox-precaching";
import { isAppNavigation, mayPrecache, OFFLINE_PAGE, publicType } from "./services/cachePolicy.ts";

declare let self: ServiceWorkerGlobalScope;

const origin = self.location.origin;
const manifest = self.__WB_MANIFEST;
const publicUrls = manifest.map((entry) => new URL(typeof entry === "string" ? entry : entry.url, origin));
if (publicUrls.length !== 4 || new Set(publicUrls.map((url) => url.href)).size !== 4 ||
    publicUrls.some((url) => !publicType(url, origin))) {
  throw new Error("La compilación debe incluir exclusivamente la reserva pública y sus iconos.");
}
const precache = new PrecacheController({
  cacheName: "myfinnce-public",
  plugins: [{ async cacheWillUpdate({ response }) {
    if (!mayPrecache(response, origin)) throw new Error("Respuesta pública no apta para precaché.");
    return response;
  } }],
});
precache.addToCacheList(manifest);

self.addEventListener("install", (event) => { void precache.install(event); });
self.addEventListener("activate", (event) => {
  event.waitUntil(precache.activate(event).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;
  if (isAppNavigation(request, origin)) {
    event.respondWith(fetch(request, { cache: "no-store" }).catch(async () =>
      await precache.matchPrecache(OFFLINE_PAGE) ?? Response.error()));
    return;
  }

  const url = new URL(request.url);
  if (!publicType(url, origin)) return;
  event.respondWith((async () => await precache.matchPrecache(url.href) ?? fetch(request))());
});

self.addEventListener("message", (event) => {
  const source = event.source;
  if (event.data === "ACTIVATE_MyFinnCe" && source && "type" in source && source.type === "window" &&
      "url" in source && typeof source.url === "string" && new URL(source.url).origin === origin) {
    event.waitUntil(self.skipWaiting());
  }
});
