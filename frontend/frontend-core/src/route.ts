export const ROUTE_PARAM_ORDER = [
  "v", "assistant", "assistant_target", "provider_target", "agent_view", "automation_view", "agent", "run", "binding", "job", "capability", "workbench", "session", "project", "task", "task_project", "task_scope", "origin", "lane", "entry",
  "kind", "tag", "obj", "dim", "group", "q", "ptab", "content_view", "work_view", "extension", "task_view", "intent", "doc", "promotion", "root", "path", "today_view", "act", "f", "mode", "msg",
  "lens", "team_area", "division", "team_node", "team_view", "team_item", "team_task", "axis", "bucket", "knowledge", "notebook", "note", "system", "source",
  "desk_path", "health_view", "connection_view", "role_surface", "role_ref", "runtime_view", "runtime_resource", "seed", "sel", "surface",
] as const;

export type RouteParam = (typeof ROUTE_PARAM_ORDER)[number];
export type HistoryPolicy = "push" | "replace" | "client-persist-only";
export type RoutePatch = Partial<Record<RouteParam, string | null>>;

export const ROUTE_HISTORY_POLICY: Readonly<Record<RouteParam, Exclude<HistoryPolicy, "client-persist-only">>> = {
  v: "push", assistant: "replace", assistant_target: "replace", provider_target: "replace", agent_view: "replace", automation_view: "replace", agent: "push", run: "push", binding: "push", job: "push", capability: "push", workbench: "replace", session: "push",
  project: "push", task: "push", task_project: "replace", task_scope: "replace", origin: "replace", lane: "replace", entry: "replace", kind: "replace", tag: "replace", obj: "push",
  dim: "replace", group: "replace", q: "replace", ptab: "replace", content_view: "replace", work_view: "replace", extension: "replace", task_view: "replace", intent: "push", doc: "push", promotion: "push", root: "push", path: "push", today_view: "replace", act: "replace",
  f: "replace", mode: "replace", msg: "push", lens: "replace", team_area: "replace", division: "replace",
  team_node: "replace", team_view: "replace", team_item: "push", team_task: "push", axis: "replace", bucket: "replace", knowledge: "replace", notebook: "replace", note: "push", system: "replace",
  source: "push", desk_path: "push", health_view: "replace", connection_view: "push", role_surface: "replace", role_ref: "push", runtime_view: "replace", runtime_resource: "push",
  seed: "replace", sel: "replace", surface: "replace",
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
  if (v === "chat") return ["v", "provider_target"];
  if (v === "agent") {
    if (params.agent_view === "execution") return ["v", "agent_view", "session", "project", "task", "origin", "lane", "entry"];
    if (params.agent_view === "connections") return ["v", "agent_view", "agent"];
    if (params.agent_view === "knowledge") return ["v", "agent_view", "agent", "session", "run", "binding"];
    if (params.agent_view === "automation") return ["v", "agent_view", "automation_view", "project", "job"];
    return ["v", "agent_view"];
  }
  if (v === "workbench") {
    return params.workbench === "execution"
      ? ["v", "workbench", "session", "project", "task", "origin", "lane", "entry"]
      : ["v", "workbench", "runtime_view", "runtime_resource"];
  }
  if (v === "map") {
    if (params.kind === "tasks") return ["v", "kind", "task_view", "q", "project", "task", "task_project", "task_scope", "sel"];
    if (params.kind === "projects") return ["v", "kind", "tag", "obj", "dim", "group", "q", "ptab", "content_view", "work_view", "extension", "intent", "doc", "promotion", "path", "task", "sel"];
    if (params.kind === "team") return ["v", "kind", "team_area", "q", "division", "team_node", "team_view", "team_item", "team_task", "obj"];
    if (params.kind === "architecture") return ["v", "kind", "role_surface", "role_ref"];
    return ["v", "kind", "tag", "obj"];
  }
  if (v === "notebook") return ["v", "notebook", "note"];
  if (v === "onboarding") return params.system === "infra"
    ? ["v", "system", "axis", "q", "bucket", "obj"]
    : params.system === "health" ? ["v", "system", "source", "health_view"]
    : params.system === "integrations" ? ["v", "system", "capability"]
    : ["v", "system", "connection_view"];
  return ["v"];
}

function migrateAliases(params: Partial<Record<RouteParam, string>>): void {
  if (params.assistant_target) {
    if (!params.provider_target) params.provider_target = params.assistant_target;
    delete params.assistant_target;
  }
  if (!params.v && params.today_view === "connections") {
    params.v = "onboarding";
    params.system = "integrations";
    delete params.today_view;
  }
  if (params.v === "assistant") {
    if (params.assistant === "automation") {
      params.v = "agent";
      params.agent_view = "automation";
      params.automation_view = "schedules";
    }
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
      params.v = "agent";
      params.agent_view = "automation";
      params.automation_view = "schedules";
      break;
    case "runtime-center":
      params.v = "agent";
      if (params.runtime_resource) {
        params.agent_view = "connections";
        params.agent = params.runtime_resource;
        delete params.runtime_resource;
      }
      break;
    case "runtime":
      params.v = "agent";
      params.agent_view = "execution";
      break;
    case "goals":
    case "projects":
    case "team":
    case "infra":
      params.kind = params.v;
      params.v = "map";
      break;
    case "notebook":
      params.v = "notebook";
      break;
    case "desk":
      params.v = "map";
      params.kind = "projects";
      params.tag = "memory";
      break;
    case "storage":
      params.v = "onboarding";
      params.system = "health";
      break;
  }
  if (params.v === "automation") {
    params.v = "agent";
    params.agent_view = "automation";
    params.automation_view = "schedules";
  }
  if (params.v === "workbench") {
    params.v = "agent";
    if (params.workbench === "execution") params.agent_view = "execution";
    else if (params.runtime_view === "schedules") params.agent_view = "automation";
    else if (params.runtime_view === "resources" || params.runtime_resource) {
      params.agent_view = "connections";
      if (params.runtime_resource) params.agent = params.runtime_resource;
    }
    delete params.workbench;
    delete params.runtime_view;
    delete params.runtime_resource;
  }
  if (params.v === "onboarding" && params.system === "connections") {
    delete params.system;
    params.connection_view ??= "programs";
  }
  if (params.v === "onboarding" && !params.system && (!params.connection_view || ["machines", "add"].includes(params.connection_view))) {
    params.v = "agent";
    params.agent_view = "connections";
    delete params.connection_view;
  }
  if (params.v === "map" && params.kind === "team" && ["health", "governance", "drafts"].includes(params.lens ?? "")) {
    params.lens = "review";
  }
  if (params.v === "map" && params.kind === "team") {
    const legacyArea = { panorama: "roles", build: "build", review: "governance", run: "learning" }[params.lens ?? ""];
    if (legacyArea) params.team_area = legacyArea;
    delete params.lens;
    if (params.obj?.startsWith("skill:") || params.obj?.startsWith("tool:")) {
      params.team_item = params.obj;
      params.team_view = params.obj.startsWith("skill:") ? "skills" : "tools";
      delete params.obj;
    }
  }
  if (params.v === "map" && params.kind === "goals") {
    params.kind = "projects";
    params.tag = "goal";
    if (params.obj?.startsWith("goal:")) params.obj = `project:${params.obj.slice(5)}`;
  }
  if (params.v === "map" && params.kind === "memory") {
    params.kind = "projects";
    if (params.project && params.doc) {
      params.obj = `project:${params.project}`;
      params.ptab = "content";
      params.doc = params.doc.replace(
        `memory://project/${params.project}/tasks/`,
        `project://${params.project}/work/tasks/`,
      );
      delete params.task;
      delete params.root;
    } else {
      params.tag = "memory";
      delete params.doc;
    }
  }
  if (params.v === "map" && params.kind === "tasks") {
    const project = params.project ?? params.task_project;
    params.kind = "projects";
    params.ptab = "work";
    if (project) params.obj = `project:${project}`;
    else {
      delete params.q;
      delete params.task;
      delete params.sel;
    }
    if (params.task_view === "dag") params.work_view = "dag";
    delete params.project;
    delete params.task_project;
    delete params.task_scope;
    delete params.task_view;
  }
  if (params.v === "map" && params.kind === "projects") {
    if (["memory", "documents", "resources"].includes(params.ptab ?? "")) params.ptab = "content";
    if (params.ptab === "knowledge") {
      params.ptab = "content";
      params.content_view = "review";
    }
    if (params.ptab === "intent") {
      delete params.ptab;
      params.extension = "intent";
    }
  }
  if (params.v === "memory") {
    if (params.knowledge === "notebook") params.v = "notebook";
    else {
      params.v = "map";
      params.kind = "projects";
      params.tag = "memory";
      delete params.doc;
    }
    delete params.knowledge;
  }
  if (params.v === "notebook" && params.notebook === "agent") {
    params.v = "chat";
    delete params.notebook;
    delete params.note;
  }
  if (params.v === "onboarding" && params.system === "files") {
    params.v = "map";
    params.kind = "projects";
    params.tag = "memory";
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
  const acceptedViews = new Set(["home", "chat", "agent", "map", "notebook", "onboarding"]);
  if (!acceptedViews.has(params.v ?? "home")) params.v = "home";
  if (params.v === "home") delete params.v;
  if (!params.v) {
    if (!new Set(["attention", "external", "updates", "direction"]).has(params.today_view ?? "attention")) params.today_view = "attention";
    if ((params.today_view ?? "attention") === "attention") delete params.today_view;
  }
  if (params.v === "agent") {
    if (!new Set(["runtime", "connections", "knowledge", "automation", "execution"]).has(params.agent_view ?? "runtime")) params.agent_view = "runtime";
    if ((params.agent_view ?? "runtime") === "runtime") delete params.agent_view;
    if (params.agent_view === "automation") {
      if (!new Set(["projects", "schedules"]).has(params.automation_view ?? "projects")) params.automation_view = "projects";
      if ((params.automation_view ?? "projects") === "projects") delete params.automation_view;
    } else delete params.automation_view;
    if (params.agent_view === "execution") {
      const entryAliases: Readonly<Record<string, string>> = {
        "runtime.live": "agent.runtime",
        "runtime.automation": "agent.automation",
        "system.connections": "agent.connections",
      };
      const migratedEntry = params.entry ? entryAliases[params.entry] : undefined;
      if (migratedEntry) params.entry = migratedEntry;
      if (!new Set(["agent.runtime", "agent.automation", "project.task", "agent.connections", "today"]).has(params.entry ?? "")) delete params.entry;
    }
  }
  if (params.v === "map") {
    if (!new Set(["projects", "team", "architecture"]).has(params.kind ?? "projects")) params.kind = "projects";
    params.kind ??= "projects";
    if (params.kind === "projects" && params.dim === "category") delete params.dim;
    if (params.kind === "team") {
      if (!new Set(["roles", "build", "governance", "learning"]).has(params.team_area ?? "roles")) delete params.team_area;
      if ((params.team_area ?? "roles") === "roles") delete params.team_area;
      if ((params.team_area ?? "roles") !== "roles") {
        delete params.team_node;
        delete params.team_view;
        delete params.team_item;
        delete params.q;
      } else {
        if (!new Set(["overview", "skills", "mcp", "tools"]).has(params.team_view ?? "overview")) delete params.team_view;
        if ((params.team_view ?? "overview") === "overview") delete params.team_view;
        if ((params.team_view ?? "overview") === "overview") delete params.team_item;
      }
      if ((params.team_area ?? "roles") !== "build") delete params.team_task;
      delete params.lens;
    }
    if (params.kind === "projects") {
      if (!new Set(["overview", "content", "work"]).has(params.ptab ?? "overview")) delete params.ptab;
      if ((params.ptab ?? "overview") === "overview") delete params.ptab;
      if (params.ptab !== "content") delete params.content_view;
      else if (!new Set(["library", "documents", "review"]).has(params.content_view ?? "library")) delete params.content_view;
      if ((params.content_view ?? "library") === "library") delete params.content_view;
      if (params.ptab !== "work") delete params.work_view;
      else if (!new Set(["board", "dag", "automation"]).has(params.work_view ?? "board")) delete params.work_view;
      if ((params.work_view ?? "board") === "board") delete params.work_view;
      if (!new Set(["intent"]).has(params.extension ?? "")) delete params.extension;
      if (params.extension !== "intent") delete params.intent;
      else {
        delete params.ptab;
        delete params.content_view;
        delete params.work_view;
        delete params.doc;
        delete params.promotion;
        delete params.path;
        delete params.task;
        delete params.sel;
      }
      if (params.ptab !== "content") {
        delete params.doc;
        delete params.promotion;
        delete params.path;
      }
      if (params.ptab !== "work") {
        delete params.task;
        delete params.sel;
      }
      if (!params.obj) {
        delete params.content_view;
        delete params.work_view;
        delete params.extension;
        delete params.intent;
        delete params.doc;
        delete params.promotion;
        delete params.path;
        delete params.task;
        delete params.sel;
      }
    }
  }
  if (params.v === "notebook") {
    params.notebook = "source";
  }
  if (params.v === "onboarding") {
    if (!new Set(["connections", "integrations", "health", "infra"]).has(params.system ?? "connections")) delete params.system;
    if (!params.system && !new Set(["programs", "external-tools", "members", "address"]).has(params.connection_view ?? "")) params.connection_view = "programs";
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
  // Presentation is orthogonal to domain routes and never changes authority.
  if (params.surface === "desktop") allowed.add("surface");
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
