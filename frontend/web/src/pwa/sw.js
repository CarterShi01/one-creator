import { clientsClaim } from "workbox-core";
import { cleanupOutdatedCaches, createHandlerBoundToURL, precacheAndRoute } from "workbox-precaching";
import { registerRoute } from "workbox-routing";
import { CacheFirst } from "workbox-strategies";
import { ExpirationPlugin } from "workbox-expiration";
import { appShellNavigation, staticAsset } from "./policy.js";

precacheAndRoute(self.__WB_MANIFEST);
cleanupOutdatedCaches();
clientsClaim();
registerRoute(({ request, url }) => url.origin === self.location.origin && request.mode === "navigate" && appShellNavigation(url),
  createHandlerBoundToURL("/index.html"));
registerRoute(({ request, url }) => url.origin === self.location.origin && staticAsset(request, url),
  new CacheFirst({ cacheName: "oc-static-assets", plugins: [new ExpirationPlugin({ maxEntries: 256, maxAgeSeconds: 7 * 24 * 60 * 60 })] }));

function notificationPayload(event) {
  try {
    const value = event.data?.json();
    return value && typeof value === "object" ? value : {};
  } catch {
    return {};
  }
}

function internalPath(value) {
  try {
    const url = new URL(typeof value === "string" ? value : "/", self.location.origin);
    return url.origin === self.location.origin ? `${url.pathname}${url.search}${url.hash}` : "/";
  } catch {
    return "/";
  }
}

self.addEventListener("push", (event) => {
  const payload = notificationPayload(event);
  const data = payload.data && typeof payload.data === "object" ? payload.data : {};
  const url = internalPath(data.url);
  event.waitUntil(Promise.all([
    self.registration.showNotification(
      typeof payload.title === "string" ? payload.title : "One Creator 有事项待处理",
      {
        body: typeof payload.body === "string" ? payload.body : "打开 Workspace 查看详情。",
        icon: "/app-icon-192.png",
        badge: "/app-icon-192.png",
        tag: typeof payload.tag === "string" ? payload.tag : "one-creator-attention",
        renotify: true,
        data: { url },
      },
    ),
    typeof self.navigator?.setAppBadge === "function" ? self.navigator.setAppBadge(1) : Promise.resolve(),
  ]));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = internalPath(event.notification.data?.url);
  event.waitUntil((async () => {
    if (typeof self.navigator?.clearAppBadge === "function") await self.navigator.clearAppBadge();
    const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    const absolute = new URL(url, self.location.origin).href;
    for (const client of windows) {
      if ("navigate" in client) await client.navigate(absolute);
      if ("focus" in client) return client.focus();
    }
    return self.clients.openWindow(absolute);
  })());
});

self.addEventListener("notificationclose", (event) => {
  if (typeof self.navigator?.clearAppBadge === "function") {
    event.waitUntil(self.navigator.clearAppBadge());
  }
});
