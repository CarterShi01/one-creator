const CACHE = "oc-mobile-shell-v2";
const SHELL = ["/offline.html", "/manifest.webmanifest", "/favicon.svg", "/app-icon-192.png", "/app-icon-512.png"];
const APP_ROOT_QUERY_KEYS = new Set([
  "v", "assistant", "assistant_session", "assistant_target", "provider_target", "job", "capability", "workbench", "session",
  "project", "task", "task_project", "task_scope", "origin", "lane", "entry", "kind", "tag", "obj", "dim",
  "group", "q", "ptab", "content_view", "work_view", "extension", "task_view", "intent", "doc", "promotion",
  "root", "path", "today_view", "act", "f", "mode", "msg", "lens", "team_area", "division", "team_node",
  "team_view", "team_item", "team_task", "axis", "bucket", "knowledge", "notebook", "notebook_session", "note",
  "system", "source", "desk_path", "health_view", "connection_view", "role_surface", "role_ref", "runtime_view",
  "runtime_resource", "seed", "sel", "omnigent_auth", "oidc_resume", "setup",
]);

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((key) => key.startsWith("oc-mobile-shell-") && key !== CACHE).map((key) => caches.delete(key)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const request = event.request; const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  // OC App API, MCP and the public setup contract are always network-only.
  if (url.pathname.startsWith("/v1/") || url.pathname === "/mcp" || url.pathname.startsWith("/mcp/")
      || url.pathname.startsWith("/health/") || url.pathname === "/api/setup") return;
  const publicRoot = request.mode === "navigate" && url.pathname === "/"
    && ![...url.searchParams.keys()].some((key) => APP_ROOT_QUERY_KEYS.has(key));
  if (publicRoot || url.pathname === "/privacy.html" || url.pathname.startsWith("/contextoctopus/")) return;
  if (request.mode === "navigate") {
    event.respondWith(fetch(request).catch(() => caches.match("/offline.html")));
    return;
  }
  if (["script", "style", "font", "image", "manifest"].includes(request.destination)) {
    event.respondWith(caches.match(request).then((cached) => cached || fetch(request).then((response) => {
      if (response.ok) void caches.open(CACHE).then((cache) => cache.put(request, response.clone()));
      return response;
    })));
  }
});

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
