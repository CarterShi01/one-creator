export const ROUTE_PARAM_ORDER = [
  "v", "assistant", "assistant_session", "assistant_target", "job", "capability", "workbench", "session", "project", "task", "task_project", "task_scope", "origin", "lane", "entry",
  "kind", "area", "obj", "dim", "group", "q", "ptab", "task_view", "intent", "doc", "promotion", "memory_view", "root", "genre", "path", "today_view", "act", "f", "mode", "msg",
  "lens", "division", "team_node", "team_task", "axis", "bucket", "knowledge", "notebook", "notebook_session", "note", "system", "source",
  "desk_path", "health_view", "connection_view", "role_surface", "role_ref", "runtime_view", "runtime_resource", "seed", "sel",
] as const;

export type RouteParam = (typeof ROUTE_PARAM_ORDER)[number];
export type HistoryPolicy = "push" | "replace" | "client-persist-only";
export type RoutePatch = Partial<Record<RouteParam, string | null>>;

export const ROUTE_HISTORY_POLICY: Readonly<Record<RouteParam, Exclude<HistoryPolicy, "client-persist-only">>> = {
  v: "push", assistant: "replace", assistant_session: "push", assistant_target: "replace", job: "push", capability: "push", workbench: "replace", session: "push",
  project: "push", task: "push", task_project: "replace", task_scope: "replace", origin: "replace", lane: "replace", entry: "replace", kind: "replace", area: "replace", obj: "push",
  dim: "replace", group: "replace", q: "replace", ptab: "replace", task_view: "replace", intent: "push", doc: "push", promotion: "push", memory_view: "replace", root: "push", genre: "replace", path: "push", today_view: "replace", act: "replace",
  f: "replace", mode: "replace", msg: "push", lens: "replace", division: "replace",
  team_node: "replace", team_task: "push", axis: "replace", bucket: "replace", knowledge: "replace", notebook: "replace", notebook_session: "push", note: "push", system: "replace",
  source: "push", desk_path: "push", health_view: "replace", connection_view: "push", role_surface: "replace", role_ref: "push", runtime_view: "replace", runtime_resource: "push",
  seed: "replace", sel: "replace",
};

export interface RouteSnapshot {
  readonly pathname: string;
  readonly params: Readonly<Partial<Record<RouteParam, string>>>;
  readonly hash: string;
}

export interface CanonicalRoute {
  readonly snapshot: RouteSnapshot;
  readonly href: string;
  readonly changed: boolean;
  readonly history: "none" | "replace";
}

const knownParams = new Set<string>(ROUTE_PARAM_ORDER);

function asUrl(input: string | URL): URL {
  return input instanceof URL ? new URL(input.href) : new URL(input, "https://cockpit.invalid");
}

export function parseRoute(input: string | URL): RouteSnapshot {
  const url = asUrl(input);
  const params: Partial<Record<RouteParam, string>> = {};
  for (const [key, value] of url.searchParams) {
    if (knownParams.has(key)) params[key as RouteParam] = value;
  }
  return { pathname: url.pathname || "/", params, hash: url.hash };
}

function surfaceParamKeys(params: Partial<Record<RouteParam, string>>): readonly RouteParam[] {
  const v = params.v ?? "home";
  if (v === "home") return ["v", "today_view", "act", "f", "mode", "msg"];
  if (v === "chat") return ["v", "assistant_session", "assistant_target"];
  if (v === "automation") return ["v", "job"];
  if (v === "workbench") {
    return params.workbench === "execution"
      ? ["v", "workbench", "session", "project", "task", "origin", "lane", "entry"]
      : ["v", "workbench", "runtime_view", "runtime_resource"];
  }
  if (v === "map") {
    if (params.kind === "goals") return ["v", "kind", "area", "q", "f", "obj"];
    if (params.kind === "tasks") return ["v", "kind", "task_view", "q", "project", "task", "task_project", "task_scope", "sel"];
    if (params.kind === "projects") return ["v", "kind", "area", "obj", "dim", "group", "q", "ptab", "intent", "doc", "promotion", "genre", "path", "task"];
    if (params.kind === "team") return ["v", "kind", "lens", "q", "division", "team_node", "team_task", "obj"];
    if (params.kind === "architecture") return ["v", "kind", "role_surface", "role_ref"];
    return ["v", "kind", "area", "obj"];
  }
  if (v === "memory") {
    if (params.knowledge === "notebook") return params.notebook === "agent"
      ? ["v", "knowledge", "notebook", "notebook_session"]
      : ["v", "knowledge", "notebook", "note"];
    return ["v", "knowledge", "memory_view", "desk_path", "project", "root", "task", "doc", "q"];
  }
  if (v === "onboarding") return params.system === "infra"
    ? ["v", "system", "axis", "q", "bucket", "obj"]
    : params.system === "health" ? ["v", "system", "source", "health_view"]
    : params.system === "integrations" ? ["v", "system", "capability"]
    : ["v", "system", "connection_view"];
  return ["v"];
}

function migrateAliases(params: Partial<Record<RouteParam, string>>): void {
  if (!params.v && params.today_view === "connections") {
    params.v = "onboarding";
    params.system = "integrations";
    delete params.today_view;
  }
  if (params.v === "assistant") {
    if (params.assistant === "automation") params.v = "automation";
    else if (params.assistant === "capabilities") {
      params.v = "onboarding";
      params.system = "integrations";
    } else params.v = "chat";
    delete params.assistant;
  }
  switch (params.v) {
    case "act":
      params.v = "chat";
      break;
    case "cron":
      params.v = "automation";
      break;
    case "runtime-center":
      params.v = "workbench";
      params.workbench = "center";
      break;
    case "runtime":
      params.v = "workbench";
      params.workbench = "execution";
      break;
    case "goals":
    case "projects":
    case "team":
    case "infra":
      params.kind = params.v;
      params.v = "map";
      break;
    case "notebook":
      params.v = "memory";
      params.knowledge = "notebook";
      break;
    case "desk":
      params.v = "memory";
      params.knowledge = "memory";
      params.memory_view = "library";
      break;
    case "storage":
      params.v = "onboarding";
      params.system = "health";
      break;
  }
  if (params.v === "map" && params.kind === "team" && ["health", "governance", "drafts"].includes(params.lens ?? "")) {
    params.lens = "review";
  }
  if (params.v === "map" && params.kind === "memory") {
    params.v = "memory";
    params.knowledge = "memory";
    params.memory_view = params.memory_view === "tasks" ? "tasks" : "long-term";
    delete params.kind;
  }
  if (params.v === "memory" && params.knowledge === "files") {
    params.knowledge = "memory";
    params.memory_view = "library";
  } else if (params.v === "memory" && params.knowledge === "memory" && !params.memory_view) {
    // The former explicit knowledge=memory route opened long-term Memory.
    // The new library default intentionally uses /?v=memory without this marker.
    params.memory_view = "long-term";
  }
  if (params.v === "onboarding" && params.system === "files") {
    params.v = "memory";
    params.knowledge = "memory";
    params.memory_view = "library";
    delete params.system;
  }
  if (params.v === "map" && params.kind === "infra") {
    params.v = "onboarding";
    params.system = "infra";
    delete params.kind;
  }
  if (params.v === "onboarding" && params.system === "map") {
    params.v = "map";
    params.kind = "architecture";
    delete params.system;
  }
}

function applyDefaults(params: Partial<Record<RouteParam, string>>): void {
  const acceptedViews = new Set(["home", "chat", "automation", "workbench", "map", "memory", "onboarding"]);
  if (!acceptedViews.has(params.v ?? "home")) params.v = "home";
  if (params.v === "home") delete params.v;
  if (!params.v) {
    if (!new Set(["attention", "external", "updates", "direction"]).has(params.today_view ?? "attention")) params.today_view = "attention";
    if ((params.today_view ?? "attention") === "attention") delete params.today_view;
  }
  if (params.v === "workbench") {
    if (!new Set(["center", "execution"]).has(params.workbench ?? "center")) params.workbench = "center";
    if ((params.workbench ?? "center") === "center") delete params.workbench;
    if ((params.workbench ?? "center") === "execution" && !new Set(["runtime.live", "runtime.automation", "project.task", "system.connections", "today"]).has(params.entry ?? "")) delete params.entry;
    if ((params.workbench ?? "center") === "center") {
      if (!params.runtime_view && params.runtime_resource) params.runtime_view = "resources";
      if (!new Set(["live", "schedules", "resources"]).has(params.runtime_view ?? "live")) params.runtime_view = "live";
      if ((params.runtime_view ?? "live") === "live") delete params.runtime_view;
    }
  }
  if (params.v === "map") {
    if (!new Set(["goals", "projects", "tasks", "team", "architecture"]).has(params.kind ?? "goals")) params.kind = "goals";
    params.kind ??= "goals";
    if (params.kind === "projects" && params.dim === "category") delete params.dim;
    if (params.kind === "team" && (params.lens ?? "panorama") === "panorama") delete params.lens;
    if (params.kind === "projects" && (params.ptab ?? "overview") === "overview") delete params.ptab;
  }
  if (params.v === "memory" && !new Set(["memory", "notebook"]).has(params.knowledge ?? "memory")) params.knowledge = "memory";
  if (params.v === "memory" && (params.knowledge ?? "memory") === "memory") {
    params.knowledge = "memory";
    if (!new Set(["library", "long-term", "tasks"]).has(params.memory_view ?? "library")) params.memory_view = "library";
    if ((params.memory_view ?? "library") === "library") delete params.memory_view;
    delete params.knowledge;
  }
  if (params.v === "memory" && params.knowledge === "notebook") {
    if (!params.notebook && params.notebook_session) params.notebook = "agent";
    if (!new Set(["agent", "source"]).has(params.notebook ?? "source")) params.notebook = "source";
    params.notebook ??= "source";
  }
  if (params.v === "onboarding") {
    if ((params.system ?? "connections") === "connections") delete params.system;
    if (!new Set(["connections", "integrations", "health", "infra"]).has(params.system ?? "connections")) delete params.system;
    if (!new Set(["add", "programs", "external-tools", "members"]).has(params.connection_view ?? "machines")) delete params.connection_view;
    if (params.system === "health") {
      if (!new Set(["sources", "storage", "connections"]).has(params.health_view ?? "sources")) params.health_view = "sources";
      if ((params.health_view ?? "sources") === "sources") delete params.health_view;
    }
    if (params.system === "infra" && (params.axis ?? "bucket") === "bucket") delete params.axis;
  }
  if (params.v === "map" && params.kind === "architecture") {
    if (!new Set(["architecture", "runtime"]).has(params.role_surface ?? "architecture")) params.role_surface = "architecture";
    if ((params.role_surface ?? "architecture") === "architecture") delete params.role_surface;
  }
}

export function formatRoute(snapshot: RouteSnapshot): string {
  const search = new URLSearchParams();
  const surfaceOrder = surfaceParamKeys({ ...snapshot.params });
  const orderedKeys = [...surfaceOrder, ...ROUTE_PARAM_ORDER.filter((key) => !surfaceOrder.includes(key))];
  for (const key of orderedKeys) {
    const value = snapshot.params[key];
    if (value) search.set(key, value);
  }
  const query = search.toString();
  return `${snapshot.pathname}${query ? `?${query}` : ""}${snapshot.hash}`;
}

export function canonicalizeRoute(input: string | URL): CanonicalRoute {
  const original = parseRoute(input);
  const params = { ...original.params };
  migrateAliases(params);
  applyDefaults(params);
  const allowed = new Set<RouteParam>(surfaceParamKeys(params));
  for (const key of ROUTE_PARAM_ORDER) if (!allowed.has(key)) delete params[key];
  const snapshot: RouteSnapshot = { ...original, params };
  const href = formatRoute(snapshot);
  const originalHref = `${original.pathname}${asUrl(input).search}${original.hash}`;
  const changed = href !== originalHref;
  return { snapshot, href, changed, history: changed ? "replace" : "none" };
}

export function patchRoute(input: string | URL, patch: RoutePatch): { href: string; history: "push" | "replace" } {
  const current = canonicalizeRoute(input).snapshot;
  const params = { ...current.params };
  let history: "push" | "replace" = "replace";
  for (const key of ROUTE_PARAM_ORDER) {
    const value = patch[key];
    if (value === undefined) continue;
    if (value === null || value === "") delete params[key];
    else params[key] = value;
    if (ROUTE_HISTORY_POLICY[key] === "push") history = "push";
  }
  return { href: canonicalizeRoute(formatRoute({ ...current, params })).href, history };
}
