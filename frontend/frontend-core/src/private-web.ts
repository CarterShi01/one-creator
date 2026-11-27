import { canonicalizeRoute } from "./route";
import { resolveSurface } from "./surface";

/** Private browser links never cross to the official website or proxy an instance. */
export function privateWebHref(input: string): string {
  const current = new URL(input, "https://private.invalid");
  if (["/m", "/m/work", "/m/library", "/m/user", "/m/desktop", "/m/review"].includes(current.pathname)) {
    return `${current.pathname}${current.search}${current.hash}`;
  }
  const canonical = canonicalizeRoute(input);
  const route = canonical.snapshot.params;
  if (!route.v) return "/m";
  const surface = resolveSurface(canonical.href).surfaceId;
  if (surface.startsWith("user.")) {
    const query = new URLSearchParams({ view: route.user_view || "inbox" });
    if (route.draft) query.set("draft", route.draft);
    if (route.draft_path) query.set("draft_path", route.draft_path);
    if (route.share) query.set("share", route.share);
    if (route.share && route.share_intent === "import") query.set("share_intent", "import");
    if (route.share && route.share_intent === "import" && route.share_instance) query.set("share_instance", route.share_instance);
    return `/m/user?${query}`;
  }
  if (surface === "projects.index" || surface === "projects.overview") {
    const project = route.obj?.startsWith("project:") ? route.obj.slice("project:".length) : "";
    const query = new URLSearchParams();
    if (project) query.set("project", project);
    if (project && route.path) query.set("path", route.path);
    if (project && route.doc) query.set("doc", route.doc);
    return `/m/library${query.size ? `?${query}` : ""}`;
  }
  if (surface.startsWith("work.")) return `/m/work${route.task ? `?task=${encodeURIComponent(route.task)}` : ""}`;
  if (surface === "automation.running") return "/m/work";
  if (surface === "automation.messages") return `/m${route.msg ? `?msg=${encodeURIComponent(route.msg)}` : ""}`;
  return `/m/desktop?${new URLSearchParams({ surface, from: canonical.href })}`;
}
