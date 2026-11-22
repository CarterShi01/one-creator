const ROOT_VIEWS = new Set([
  "v", "assistant", "assistant_target", "provider_target", "agent_view", "job", "capability", "session",
  "project", "task", "task_project", "task_scope", "origin", "lane", "entry", "kind", "tag", "obj", "dim",
  "group", "q", "ptab", "content_view", "work_view", "extension", "task_view", "intent", "doc", "promotion",
  "root", "path", "today_view", "act", "f", "mode", "msg", "lens", "team_area", "division", "team_node",
  "team_view", "team_item", "team_task", "axis", "bucket", "knowledge",
  "system", "source", "desk_path", "health_view", "connection_view", "settings_view", "role_surface", "role_ref", "runtime_view",
  "runtime_resource", "seed", "sel", "setup",
]);
export function networkOnlyPath(path) {
  return path.startsWith("/v1/") || path === "/v1" || path === "/mcp" || path.startsWith("/mcp/")
    || path.startsWith("/health/") || path === "/api/setup" || path.startsWith("/v1/auth/");
}
export function appShellNavigation(url) {
  if (networkOnlyPath(url.pathname)) return false;
  return /^\/m(?:\/|$)/.test(url.pathname) || /^\/cockpit(?:\/|$)/.test(url.pathname)
    || url.pathname === "/" && [...url.searchParams.keys()].some((key) => ROOT_VIEWS.has(key));
}
export function staticAsset(request, url) {
  const known = url.pathname.startsWith("/assets/") || ["/manifest.webmanifest", "/favicon.svg", "/app-icon-192.png", "/app-icon-512.png"].includes(url.pathname);
  return known && !networkOnlyPath(url.pathname) && ["script", "style", "font", "image", "manifest"].includes(request.destination);
}
